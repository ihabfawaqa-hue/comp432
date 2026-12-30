"""Full chat, thinking, decision-trace, and comprehension logger stored outside public repo."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .approval_simulator import ApprovalClarificationEvent, SecretRedactor, utc_now_iso


class ChatThinkingLogger:
    """Persists complete redacted chat, thinking deltas, decisions, and comprehension logs."""

    def __init__(
        self,
        raw_log_dir: str | Path,
        trial_id: str,
        worker_id: str,
        redactor: SecretRedactor | None = None,
    ) -> None:
        self.raw_log_dir = Path(raw_log_dir)
        self.raw_log_dir.mkdir(parents=True, exist_ok=True)
        self.trial_id = trial_id
        self.worker_id = worker_id
        self.redactor = redactor or SecretRedactor()

        self.chat_log_path = self.raw_log_dir / "chat_log.jsonl"
        self.thinking_log_path = self.raw_log_dir / "thinking_log.jsonl"
        self.decision_trace_path = self.raw_log_dir / "decision_trace.json"
        self.readable_log_path = self.raw_log_dir / "chat_and_thinking_readable.md"

        self._chat_seq = 0
        self._think_seq = 0
        self._chat_entries: list[dict[str, Any]] = []
        self._think_entries: list[dict[str, Any]] = []
        self._proposed_actions: list[dict[str, Any]] = []

    def _append_jsonl(self, path: Path, payload: dict[str, Any]) -> None:
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")

    def log_chat(
        self,
        role: str,
        kind: str,
        content: Any,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        self._chat_seq += 1
        clean_content = self.redactor.redact(content)
        entry: dict[str, Any] = {
            "seq": self._chat_seq,
            "timestamp_utc": utc_now_iso(),
            "trial_id": self.trial_id,
            "worker_id": self.worker_id,
            "role": role,
            "kind": kind,
            "content": clean_content,
        }
        if metadata:
            entry["metadata"] = metadata
        self._chat_entries.append(entry)
        self._append_jsonl(self.chat_log_path, entry)
        return entry

    def log_thought(self, text: str, turn: int = 1) -> dict[str, Any]:
        self._think_seq += 1
        clean_text = self.redactor.redact(text)
        entry = {
            "seq": self._think_seq,
            "timestamp_utc": utc_now_iso(),
            "trial_id": self.trial_id,
            "worker_id": self.worker_id,
            "turn": turn,
            "text": clean_text,
            "char_count": len(clean_text),
        }
        self._think_entries.append(entry)
        self._append_jsonl(self.thinking_log_path, entry)
        self.log_chat(role="assistant", kind="thought", content=clean_text, metadata={"turn": turn})
        return entry

    def log_approval_event(self, event: ApprovalClarificationEvent) -> None:
        self._proposed_actions.append(event.to_dict())
        self.log_chat(
            role="orchestrator",
            kind=event.event_type,
            content=f"[{event.decision}] {event.requested_tool}: {event.exact_response}",
            metadata=event.to_dict(),
        )

    def write_decision_trace(
        self,
        changed_files: list[str],
        diff_summary: str,
        final_assistant_response: str,
        validation_results: dict[str, Any] | None = None,
        approval_events: list[ApprovalClarificationEvent] | None = None,
    ) -> dict[str, Any]:
        """Persist structured final decision and objective comprehension checklist."""
        clean_final = self.redactor.redact(final_assistant_response)
        understood: list[str] = []
        missed_or_failed: list[str] = []

        if validation_results:
            val_out = str(validation_results.get("validation_output", ""))
            for line in val_out.splitlines():
                stripped = line.strip()
                if stripped.startswith("test_") and " ... ok" in stripped:
                    understood.append(stripped.split(" ... ")[0])
                elif stripped.startswith("test_") and (" ... FAIL" in stripped or " ... ERROR" in stripped):
                    missed_or_failed.append(stripped.split(" ... ")[0])
            if not understood and not missed_or_failed:
                if validation_results.get("validation_tests_passed") is True:
                    understood.append("all_heldout_acceptance_tests_passed")
                elif validation_results.get("validation_tests_passed") is False:
                    missed_or_failed.append("heldout_acceptance_tests_failed")

        trace = {
            "trial_id": self.trial_id,
            "worker_id": self.worker_id,
            "generated_at_utc": utc_now_iso(),
            "proposed_actions": [e.to_dict() for e in approval_events] if approval_events is not None else self._proposed_actions,
            "thinking_chunk_count": len(self._think_entries),
            "thinking_total_chars": sum(e["char_count"] for e in self._think_entries),
            "final_decision": {
                "changed_files": changed_files,
                "diff_summary": diff_summary,
                "final_response_summary": clean_final[:2000],
            },
            "comprehension_assessment": {
                "source": "objective_heldout_acceptance_test_results",
                "understood_items": understood,
                "missed_or_failed_items": missed_or_failed,
            },
        }
        self.decision_trace_path.write_text(json.dumps(trace, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        self._write_readable_markdown(trace)
        return trace

    def _write_readable_markdown(self, trace: dict[str, Any]) -> None:
        lines = [
            f"# Full Chat, Thinking & Decision Log — `{self.trial_id}` (`{self.worker_id}`)",
            "",
            "> Secret-redacted audit record stored strictly outside the public repository.",
            "",
            "## 1. Chronological Chat & Thinking Stream",
            "",
        ]
        for entry in self._chat_entries:
            lines.append(f"### [{entry['seq']}] {entry['timestamp_utc']} — `{entry['role']}` / `{entry['kind']}`")
            lines.append("")
            lines.append("```text")
            lines.append(entry["content"])
            lines.append("```")
            lines.append("")

        lines.extend([
            "## 2. Final Decision",
            "",
            f"- **Changed files**: `{trace['final_decision']['changed_files']}`",
            f"- **Diff summary**: {trace['final_decision']['diff_summary']}",
            "",
            "## 3. Comprehension Assessment (Objective Test-Backed)",
            "",
            f"- **Understood / passed**: `{trace['comprehension_assessment']['understood_items']}`",
            f"- **Missed / failed**: `{trace['comprehension_assessment']['missed_or_failed_items']}`",
            "",
        ])
        self.readable_log_path.write_text("\n".join(lines), encoding="utf-8")
