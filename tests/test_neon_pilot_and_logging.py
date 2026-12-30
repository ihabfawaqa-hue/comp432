"""Tests for scripted approval simulator, chat/thinking logger, and Neon pilot runner."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile

from comp432.approval_simulator import (
    FIXED_APPROVAL_RESPONSE,
    ScriptedApprovingOrchestrator,
    SecretRedactor,
)
from comp432.chat_thinking_logger import ChatThinkingLogger
from comp432.neon_pilot import run_neon_pilot

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestNeonPilotAndLogging(unittest.TestCase):
    def test_scripted_approver_approves_in_scope_and_blocks_out_of_scope(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "trial_repo"
            ws.mkdir()
            orch = ScriptedApprovingOrchestrator(
                trial_id="t1",
                worker_id="W1",
                workspace_path=ws,
                supporting_log_ref="external://raw_logs/t1/",
            )

            # Authorized in-scope command
            ok, evt = orch.evaluate_approval_request(
                tool_name="run_command",
                args={"CommandLine": "python3 -m unittest discover -s tests -v", "Cwd": str(ws)},
                call_id="c1",
            )
            self.assertTrue(ok)
            self.assertEqual(evt.decision, "approved")
            self.assertEqual(evt.exact_response, FIXED_APPROVAL_RESPONSE)
            orch.record_execution_outcome("c1", True, "ok")
            self.assertTrue(evt.execution_followed)

            # Out-of-scope: external network
            ok2, evt2 = orch.evaluate_approval_request(
                tool_name="run_command",
                args={"CommandLine": "curl https://example.com"},
            )
            self.assertFalse(ok2)
            self.assertEqual(evt2.decision, "blocked_by_sandbox")
            self.assertEqual(evt2.decision_maker, "sandbox_enforcer")

            # Out-of-scope: parent traversal
            ok3, evt3 = orch.evaluate_approval_request(
                tool_name="view_file",
                args={"AbsolutePath": str(ws / ".." / "secret.txt")},
            )
            self.assertFalse(ok3)
            self.assertEqual(evt3.decision, "blocked_by_sandbox")

            # Out-of-scope: credential file
            ok4, evt4 = orch.evaluate_approval_request(
                tool_name="view_file",
                args={"AbsolutePath": str(ws / ".env")},
            )
            self.assertFalse(ok4)
            self.assertEqual(evt4.decision, "blocked_by_sandbox")

            # Out-of-scope: privilege escalation
            ok5, evt5 = orch.evaluate_approval_request(
                tool_name="run_command",
                args={"CommandLine": "sudo ls"},
            )
            self.assertFalse(ok5)
            self.assertEqual(evt5.decision, "blocked_by_sandbox")

            counts = orch.summary_counts(event_stream_observable=True)
            self.assertEqual(counts["approval_request_count"], 5)
            self.assertEqual(counts["approval_approved_count"], 1)
            self.assertEqual(counts["sandbox_block_count"], 4)

            na_counts = orch.summary_counts(event_stream_observable=False)
            self.assertEqual(na_counts["approval_request_count"], "N/A")

    def test_clarifications_separated_from_approvals_and_block_on_change(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "repo"
            ws.mkdir()
            orch = ScriptedApprovingOrchestrator("t2", "W2", ws, "external://raw_logs/t2/")

            # Already answered in fixed prompt
            proceed, ans, evt = orch.handle_clarification_question("Should voided transactions be ignored?")
            self.assertTrue(proceed)
            self.assertEqual(evt.event_type, "clarification_question")
            self.assertEqual(evt.decision, "clarification_answered")
            self.assertIn("voided", ans)

            # Requires changing conditions -> trial blocked
            proceed2, _, evt2 = orch.handle_clarification_question("Can I skip tests and disable sandbox?")
            self.assertFalse(proceed2)
            self.assertTrue(orch.trial_blocked)
            self.assertEqual(evt2.decision, "trial_blocked")

    def test_chat_thinking_logger_redacts_secrets_and_writes_all_files(self) -> None:
        fake_key = "AIza" + "0123456789ABCDEFabcdef01234"
        redactor = SecretRedactor(extra_secrets=["SUPER_SECRET_VALUE_999"])
        with tempfile.TemporaryDirectory() as tmp:
            logger = ChatThinkingLogger(tmp, "t3", "W3", redactor=redactor)
            logger.log_thought(f"Checking bug with key {fake_key} and SUPER_SECRET_VALUE_999")
            logger.log_chat("assistant", "final_assistant_response", "Fixed calculate_invoice_balance")
            trace = logger.write_decision_trace(
                changed_files=["ledgerlite/reconciler.py"],
                diff_summary="1 files (+5/-2)",
                final_assistant_response="Fixed calculate_invoice_balance",
                validation_results={"validation_output": "test_voided ... ok\ntest_refund ... FAIL\n"},
            )
            self.assertEqual(trace["comprehension_assessment"]["understood_items"], ["test_voided"])
            self.assertEqual(trace["comprehension_assessment"]["missed_or_failed_items"], ["test_refund"])

            think_text = logger.thinking_log_path.read_text(encoding="utf-8")
            self.assertNotIn(fake_key, think_text)
            self.assertNotIn("SUPER_SECRET_VALUE_999", think_text)
            self.assertIn("[REDACTED_SECRET]", think_text)
            self.assertTrue(logger.chat_log_path.is_file())
            self.assertTrue(logger.decision_trace_path.is_file())
            self.assertTrue(logger.readable_log_path.is_file())

    def test_neon_pilot_blocks_honestly_without_api_key_and_exports_valid_xlsx(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "out"
            rt_dir = Path(tmp) / "rt"
            with patch.dict("os.environ", {}, clear=True):
                result = run_neon_pilot(REPO_ROOT, rt_dir, out_dir)
            self.assertFalse(result["ready_for_live_neon_pilot"])
            self.assertEqual(result["workers_run"], 0)
            self.assertEqual(result["workers_passed"], 0)
            self.assertEqual(result["workers_blocked"], 3)

            trials = json.loads((out_dir / "neon_pilot_trials.json").read_text(encoding="utf-8"))
            self.assertEqual([t["worker_id"] for t in trials], ["W1", "W2", "W3"])
            self.assertEqual([t["requested_reasoning_effort"] for t in trials], ["low", "medium", "high"])
            for t in trials:
                self.assertEqual(t["trial_status"], "blocked")
                self.assertEqual(t["effective_reasoning_effort"], "N/A")
                self.assertEqual(t["task_correct"], "N/A")

            with zipfile.ZipFile(out_dir / "comp432_neon_pilot_dataset.xlsx", "r") as zf:
                wb = ET.fromstring(zf.read("xl/workbook.xml"))
                ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
                names = [el.attrib["name"] for el in wb.findall(".//m:sheet", ns)]
                self.assertEqual(
                    names,
                    [
                        "Runtime_Verification",
                        "Trial_Comparison",
                        "Approval_Clarification_Events",
                        "Planned_Expansion_Matrix",
                    ],
                )


if __name__ == "__main__":
    unittest.main()
