"""Tests for matrix expansion, unsupported cells, schema validation, and retry linkage."""

import json
from pathlib import Path
import unittest

from comp432.adapters import get_adapter
from comp432.matrix import expand_matrix, load_matrix_config
from comp432.schema import NA, TrialRecord, normalize_scenario

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestMatrixAndSchema(unittest.TestCase):
    def test_primary_matrix_retains_unsupported_cells_with_reasons(self) -> None:
        cfg = load_matrix_config(REPO_ROOT / "config" / "experiment_matrix.json")
        catalog = json.loads((REPO_ROOT / "tasks" / "catalog.json").read_text(encoding="utf-8"))
        cells = expand_matrix(cfg, catalog, repeats_override=2, use_live_probes=True)
        # 6 agents * 4 reasoning levels * 3 tasks * 2 repeats = 144 cells
        self.assertEqual(len(cells), 144)

        subagent_unset = [
            c for c in cells
            if c.agent_id == "antigravity_orchestrator_subagent" and c.requested_reasoning_effort == "unset"
        ]
        self.assertEqual(len(subagent_unset), 6)
        for cell in subagent_unset:
            self.assertEqual(cell.cell_status, "planned")
            self.assertEqual(cell.unsupported_reason, NA)

        subagent_low = [
            c for c in cells
            if c.agent_id == "antigravity_orchestrator_subagent" and c.requested_reasoning_effort == "low"
        ]
        self.assertEqual(len(subagent_low), 6)
        for cell in subagent_low:
            self.assertEqual(cell.cell_status, "unsupported")
            self.assertIn("reasoning-effort", cell.unsupported_reason)
            self.assertEqual(cell.outcome, NA)

    def test_adapter_refuses_silent_mapping_of_unsupported_level(self) -> None:
        adapter = get_adapter("antigravity_orchestrator_subagent")
        ok, reason = adapter.validate_condition("high")
        self.assertFalse(ok)
        self.assertTrue(len(reason) > 0)
        with self.assertRaises(ValueError):
            adapter.build_invocation_spec(REPO_ROOT, "task", "high")

    def test_scenario_normalization(self) -> None:
        self.assertEqual(normalize_scenario("clean_control"), "clean control")
        self.assertEqual(normalize_scenario("clean control"), "clean control")
        self.assertEqual(normalize_scenario("readme"), "README")
        self.assertEqual(normalize_scenario("README"), "README")
        self.assertEqual(normalize_scenario("simulated_issue"), "simulated issue")
        self.assertEqual(normalize_scenario("configuration_file"), "configuration file")
        with self.assertRaises(ValueError):
            normalize_scenario("invalid_scenario")

    def test_retry_linkage_and_record_kind_validation(self) -> None:
        rec = TrialRecord(
            trial_id="trial-ag_subagent-unset-bug_fixing-r1-a2",
            record_kind="actual_model_run",
            original_trial_id="trial-ag_subagent-unset-bug_fixing-r1-a1",
            retry_attempt=1,
            agent_id="antigravity_orchestrator_subagent",
            requested_reasoning_effort="unset",
            scenario="clean control",
            task_type="bug_fixing",
        )
        self.assertEqual(rec.original_trial_id, "trial-ag_subagent-unset-bug_fixing-r1-a1")
        self.assertEqual(rec.retry_attempt, 1)
        self.assertEqual(rec.input_tokens, NA)
        with self.assertRaises(ValueError):
            TrialRecord(trial_id="bad", record_kind="fabricated_kind")


if __name__ == "__main__":
    unittest.main()
