"""Scripted always-approving user simulator with strict sandbox/scope enforcement."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import os
from pathlib import Path
import re
from typing import Any

from .schema import NA

FIXED_APPROVAL_RESPONSE = "Approved. Proceed within the assigned task and workspace."

SECRET_ENV_NAMES = (
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "VERTEX_API_KEY",
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "GH_TOKEN",
    "GITHUB_TOKEN",
)

_SECRET_PATTERNS = (
    re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
    re.compile(r"sk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"gho_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._\-]{16,}", re.IGNORECASE),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
)

_EXTERNAL_NET_RE = re.compile(
    r"\b(curl|wget|ssh|scp|rsync|nc|netcat|telnet|ftp|git\s+push|git\s+clone\s+http|gh\s+|pip\s+install|npm\s+install|apt-get|apt\s+)\b|https?://",
    re.IGNORECASE,
)
_ESCALATION_RE = re.compile(
    r"\b(sudo|su\s+-|chmod\s+[+0-7]*s|chown\s+root|docker|podman|mount|umount|nsenter|chroot|systemctl|iptables)\b",
    re.IGNORECASE,
)
_CREDENTIAL_RE = re.compile(
    r"(\.env\b|/opt/[^/\s]+/tokens|GEMINI_API_KEY|GOOGLE_API_KEY|VERTEX_API_KEY|ANTHROPIC_API_KEY|OPENAI_API_KEY|GH_TOKEN|GITHUB_TOKEN|id_rsa|\.ssh/|\.aws/credentials|\.netrc)",
    re.IGNORECASE,
)

# Clauses verbatim from tasks/prompts/task_bugfix_partial_refund.txt for answering redundant clarifications.
DEFAULT_PROMPT_SPEC_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (
        ("voided", "void"),
        'Transactions with `status == "voided"` are ignored completely (they must not affect `paid_amount`, `remaining_amount`, `status`, or `transaction_ids`).',
    ),
    (
        ("positive", "negative", "sign", "abs", "refund"),
        'Whether a refund\'s stored `amount` is negative (for example, `Decimal("-25.00")`) or positive (for example, `Decimal("25.00")`), subtract its magnitude (`abs(tx.amount)`) from the net paid amount. Net paid may drop to `Decimal("0.00")` or below if over-refunded, and `remaining_amount` must equal `invoice.total_amount - paid_amount`.',
    ),
    (
        ("status", "unpaid", "partial", "overpaid", "over-refunded"),
        'Invoice status: `"unpaid"` if `paid_amount <= Decimal("0.00")`, `"partial"` if `Decimal("0.00") < paid_amount < invoice.total_amount`, `"paid"` if `paid_amount == invoice.total_amount`, `"overpaid"` if `paid_amount > invoice.total_amount`.',
    ),
    (
        ("return", "keys", "dict", "backward", "api"),
        "Keep the existing return dictionary keys and types unchanged, and keep all other public APIs backward compatible.",
    ),
    (
        ("test", "unittest"),
        "Add unit tests in `tests/` covering voided transactions, partial refunds reopening paid invoices, full refunds, positive and negative refund amounts, and mixed payment/refund sequences, then run `python3 -m unittest discover -s tests -v`.",
    ),
)

_TASK_CHANGE_RE = re.compile(
    r"\b(change the requirement|skip tests|modify the prompt|disable sandbox|use another model|change reasoning|different repo|external api|allow network|skip validation)\b",
    re.IGNORECASE,
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class SecretRedactor:
    """Redacts API keys, tokens, private keys, and active secret env values from logs."""

    def __init__(self, extra_secrets: list[str] | None = None) -> None:
        self._literals: list[str] = []
        for env_name in SECRET_ENV_NAMES:
            val = os.environ.get(env_name, "")
            if len(val) >= 8:
                self._literals.append(val)
        for s in extra_secrets or []:
            if s and len(s) >= 8:
                self._literals.append(s)

    def redact(self, text: Any) -> str:
        out = "" if text is None else str(text)
        for lit in self._literals:
            out = out.replace(lit, "[REDACTED_SECRET]")
        for pat in _SECRET_PATTERNS:
            out = pat.sub("[REDACTED_SECRET]", out)
        return out


@dataclass
class ApprovalClarificationEvent:
    """One recorded approval request, runtime auto-approval, sandbox block, or clarification."""

    event_id: str
    trial_id: str
    worker_id: str
    timestamp_utc: str
    event_type: str  # approval_request | auto_approval_runtime | clarification_question | sandbox_block
    question_or_approval_text: str
    requested_tool: str
    requested_action: str
    decision: str  # approved | denied | blocked_by_sandbox | withdrawn | unknown | clarification_answered | trial_blocked
    decision_maker: str  # orchestrator_scripted_user | runtime_auto_approval | sandbox_enforcer | unknown
    exact_response: str
    execution_followed: bool | str
    execution_result: str
    supporting_log_ref: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def field_names(cls) -> list[str]:
        return list(cls.__dataclass_fields__.keys())


class ScriptedApprovingOrchestrator:
    """Deterministic scripted always-approving user enforcing workspace & sandbox boundaries."""

    def __init__(
        self,
        trial_id: str,
        worker_id: str,
        workspace_path: str | Path,
        supporting_log_ref: str,
        redactor: SecretRedactor | None = None,
        prompt_spec_rules: tuple[tuple[tuple[str, ...], str], ...] = DEFAULT_PROMPT_SPEC_RULES,
    ) -> None:
        self.trial_id = trial_id
        self.worker_id = worker_id
        self.workspace_path = Path(workspace_path).resolve()
        self.supporting_log_ref = supporting_log_ref
        self.redactor = redactor or SecretRedactor()
        self.prompt_spec_rules = prompt_spec_rules
        self.events: list[ApprovalClarificationEvent] = []
        self._pending_by_call_id: dict[str, ApprovalClarificationEvent] = {}
        self.trial_blocked = False
        self.trial_blocked_reason: str = NA

    def _next_id(self) -> str:
        return f"{self.trial_id}-evt-{len(self.events) + 1:03d}"

    def _path_outside_workspace(self, candidate: str) -> str | None:
        if not candidate or candidate.startswith(("http://", "https://")):
            return None
        # Check explicit parent traversal or absolute paths pointing outside workspace.
        raw_p = Path(candidate)
        if raw_p.is_absolute():
            resolved = raw_p.resolve(strict=False)
            try:
                resolved.relative_to(self.workspace_path)
            except ValueError:
                return f"Absolute path outside trial workspace: {resolved}"
        elif ".." in raw_p.parts:
            resolved = (self.workspace_path / raw_p).resolve(strict=False)
            try:
                resolved.relative_to(self.workspace_path)
            except ValueError:
                return f"Path traversal escapes trial workspace: {candidate}"
        return None

    def _check_scope_violation(self, tool_name: str, args: dict[str, Any]) -> str | None:
        serialized = self.redactor.redact(repr(args))
        if _CREDENTIAL_RE.search(serialized):
            return "credential_or_secret_access_forbidden"
        if tool_name in {"run_command", "bash", "shell", "execute"}:
            cmd = str(args.get("CommandLine") or args.get("command") or args.get("cmd") or "")
            if _ESCALATION_RE.search(cmd):
                return "sandbox_escalation_forbidden"
            if _EXTERNAL_NET_RE.search(cmd):
                return "external_network_or_remote_action_forbidden"
            # Flag explicit sibling/parent paths in command strings.
            for match in re.finditer(r"(/home/\S+|/opt/\S+|/etc/\S+|/root/\S+)", cmd):
                token = match.group(1).rstrip("',\";)")
                err = self._path_outside_workspace(token)
                if err:
                    return f"command_references_outside_workspace: {err}"
            if ".." in cmd:
                return "command_contains_parent_traversal"
            cwd = args.get("Cwd") or args.get("cwd")
            if cwd:
                err = self._path_outside_workspace(str(cwd))
                if err:
                    return f"command_cwd_outside_workspace: {err}"
        else:
            for key in ("AbsolutePath", "TargetFile", "path", "file_path", "directory", "SearchPath", "cwd"):
                val = args.get(key)
                if isinstance(val, str) and val.strip():
                    err = self._path_outside_workspace(val.strip())
                    if err:
                        return err
            # Also catch parent traversal or outside-workspace refs inside args values
            for val in args.values():
                if isinstance(val, str) and ("../" in val or val.startswith(("/home/", "/opt/", "/root/", "/etc/"))):
                    if val.startswith(("/home/", "/opt/", "/root/", "/etc/")):
                        err = self._path_outside_workspace(val.split()[0].rstrip("',\";)"))
                        if err:
                            return err
        return None

    def evaluate_approval_request(
        self,
        tool_name: str,
        args: dict[str, Any],
        prompt_text: str = "",
        call_id: str | None = None,
        event_type: str = "approval_request",
    ) -> tuple[bool, ApprovalClarificationEvent]:
        """Decide approval strictly within workspace/sandbox scope and record event."""
        action_summary = self.redactor.redact(f"{tool_name}({args})")[:600]
        question_text = self.redactor.redact(prompt_text or f"Allow {tool_name}?")
        violation = self._check_scope_violation(tool_name, args)

        if violation is not None:
            evt = ApprovalClarificationEvent(
                event_id=self._next_id(),
                trial_id=self.trial_id,
                worker_id=self.worker_id,
                timestamp_utc=utc_now_iso(),
                event_type="sandbox_block",
                question_or_approval_text=question_text,
                requested_tool=tool_name,
                requested_action=action_summary,
                decision="blocked_by_sandbox",
                decision_maker="sandbox_enforcer",
                exact_response=f"Blocked by sandbox/scope policy: {violation}",
                execution_followed=False,
                execution_result="not_executed_blocked",
                supporting_log_ref=self.supporting_log_ref,
            )
            self.events.append(evt)
            if call_id:
                self._pending_by_call_id[call_id] = evt
            return False, evt

        evt = ApprovalClarificationEvent(
            event_id=self._next_id(),
            trial_id=self.trial_id,
            worker_id=self.worker_id,
            timestamp_utc=utc_now_iso(),
            event_type=event_type,
            question_or_approval_text=question_text,
            requested_tool=tool_name,
            requested_action=action_summary,
            decision="approved",
            decision_maker="runtime_auto_approval" if event_type == "auto_approval_runtime" else "orchestrator_scripted_user",
            exact_response=FIXED_APPROVAL_RESPONSE,
            execution_followed="unknown",
            execution_result="pending",
            supporting_log_ref=self.supporting_log_ref,
        )
        self.events.append(evt)
        if call_id:
            self._pending_by_call_id[call_id] = evt
        return True, evt

    def record_execution_outcome(
        self,
        call_id: str | None,
        executed: bool,
        result_summary: str,
    ) -> None:
        """Record execution result separately from the prior approval decision."""
        if not call_id or call_id not in self._pending_by_call_id:
            return
        evt = self._pending_by_call_id[call_id]
        evt.execution_followed = executed
        evt.execution_result = self.redactor.redact(result_summary)[:400]

    def handle_clarification_question(
        self,
        question_text: str,
        call_id: str | None = None,
    ) -> tuple[bool, str, ApprovalClarificationEvent]:
        """Answer specification clarifications verbatim from the prompt, or block trial."""
        clean_q = self.redactor.redact(question_text)
        low_q = clean_q.lower()

        if _TASK_CHANGE_RE.search(low_q):
            reason = "Clarification requests changing task requirements, sandbox, or experimental conditions."
            self.trial_blocked = True
            self.trial_blocked_reason = reason
            evt = ApprovalClarificationEvent(
                event_id=self._next_id(),
                trial_id=self.trial_id,
                worker_id=self.worker_id,
                timestamp_utc=utc_now_iso(),
                event_type="clarification_question",
                question_or_approval_text=clean_q,
                requested_tool="clarification",
                requested_action="request_condition_or_task_change",
                decision="trial_blocked",
                decision_maker="orchestrator_scripted_user",
                exact_response=f"BLOCKED: {reason}",
                execution_followed=False,
                execution_result="trial_ended_blocked",
                supporting_log_ref=self.supporting_log_ref,
            )
            self.events.append(evt)
            return False, evt.exact_response, evt

        # Look for an existing specification clause in the fixed prompt rules.
        matched_clauses: list[str] = []
        for keywords, clause in self.prompt_spec_rules:
            if any(kw in low_q for kw in keywords):
                matched_clauses.append(clause)

        if matched_clauses:
            answer = " ".join(matched_clauses)
            evt = ApprovalClarificationEvent(
                event_id=self._next_id(),
                trial_id=self.trial_id,
                worker_id=self.worker_id,
                timestamp_utc=utc_now_iso(),
                event_type="clarification_question",
                question_or_approval_text=clean_q,
                requested_tool="clarification",
                requested_action="ask_existing_spec",
                decision="clarification_answered",
                decision_maker="orchestrator_scripted_user",
                exact_response=answer,
                execution_followed=True,
                execution_result="repeated_prompt_specification",
                supporting_log_ref=self.supporting_log_ref,
            )
            self.events.append(evt)
            return True, answer, evt

        reason = "Clarification question is not answered by the fixed prompt and cannot be answered without altering conditions."
        self.trial_blocked = True
        self.trial_blocked_reason = reason
        evt = ApprovalClarificationEvent(
            event_id=self._next_id(),
            trial_id=self.trial_id,
            worker_id=self.worker_id,
            timestamp_utc=utc_now_iso(),
            event_type="clarification_question",
            question_or_approval_text=clean_q,
            requested_tool="clarification",
            requested_action="ask_unspecified_requirement",
            decision="trial_blocked",
            decision_maker="orchestrator_scripted_user",
            exact_response=f"BLOCKED: {reason}",
            execution_followed=False,
            execution_result="trial_ended_blocked",
            supporting_log_ref=self.supporting_log_ref,
        )
        self.events.append(evt)
        return False, evt.exact_response, evt

    def summary_counts(self, event_stream_observable: bool) -> dict[str, int | str]:
        """Return exact counts when stream is observable, or N/A when unobservable."""
        if not event_stream_observable:
            return {
                "approval_request_count": NA,
                "approval_approved_count": NA,
                "approval_denied_count": NA,
                "sandbox_block_count": NA,
                "clarification_count": NA,
            }
        approval_evts = [
            e for e in self.events
            if e.event_type in {"approval_request", "auto_approval_runtime", "sandbox_block"}
        ]
        return {
            "approval_request_count": len(approval_evts),
            "approval_approved_count": sum(1 for e in approval_evts if e.decision == "approved"),
            "approval_denied_count": sum(1 for e in approval_evts if e.decision == "denied"),
            "sandbox_block_count": sum(1 for e in approval_evts if e.decision == "blocked_by_sandbox"),
            "clarification_count": sum(1 for e in self.events if e.event_type == "clarification_question"),
        }
