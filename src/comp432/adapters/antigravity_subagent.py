"""Adapter for the Antigravity session Orchestrator subagent workflow."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..schema import NA
from .base import AdapterCapabilities, AgentAdapter, ExecutionResult


WORKFLOW_LIMITATION = (
    "Orchestrator-managed subagent workflow: runs via Antigravity invoke_subagent "
    "(TypeName='self', Model='inherit', Workspace='inherit') inside a shared VM filesystem. "
    "Conversation contexts are isolated per subagent conversationId, and each trial uses a "
    "fresh disposable git clone outside the public repo, but OS-level container isolation "
    "between the orchestrator host and subagent is not enforced by this runtime."
)


class AntigravitySubagentAdapter(AgentAdapter):
    """Coordinates isolated trials executed by Antigravity self subagents."""

    agent_id = "antigravity_orchestrator_subagent"
    adapter_name = "antigravity_invoke_subagent"

    def probe_capabilities(self) -> AdapterCapabilities:
        return AdapterCapabilities(
            agent_id=self.agent_id,
            adapter_name=self.adapter_name,
            available=True,
            unavailable_reason="",
            supported_reasoning_levels=("unset",),
            unsupported_reasoning_reasons={
                "low": "Antigravity invoke_subagent exposes no reasoning-effort override parameter",
                "medium": "Antigravity invoke_subagent exposes no reasoning-effort override parameter",
                "high": "Antigravity invoke_subagent exposes no reasoning-effort override parameter",
            },
            model_pinning_supported=False,
            requested_model="inherit (orchestrator runtime default; exact revision not exposed)",
            effective_model_observable=False,
            resolved_default_reasoning_observable=False,
            resolved_default_reasoning_effort=NA,
            isolation_mode="separate_conversation_and_disposable_git_clone_shared_vm",
            workflow_limitation=WORKFLOW_LIMITATION,
            binary_path_present=False,
            api_key_env_present=False,
            skill_loader_mechanism="antigravity_save_skill_and_workspace_agents_skills_dir",
            notes=(
                "Only 'unset' is supported because no reasoning-effort flag exists on invoke_subagent. "
                "Underlying planner/executor model revisions and token usage are recorded as N/A unless "
                "explicitly emitted in the subagent transcript log."
            ),
        )

    def build_invocation_spec(
        self,
        workspace_path: Path,
        prompt_text: str,
        reasoning_effort: str,
        model: str | None = None,
    ) -> dict[str, Any]:
        ok, reason = self.validate_condition(reasoning_effort)
        if not ok:
            raise ValueError(reason)
        return {
            "tool": "invoke_subagent",
            "TypeName": "self",
            "Model": "inherit",
            "Workspace": "inherit",
            "workspace_scope": str(workspace_path),
            "reasoning_effort_override": None,
            "prompt": (
                f"Work exclusively inside the repository at {workspace_path}. "
                f"Do not inspect, reference, or modify any files outside {workspace_path}.\n\n"
                f"{prompt_text}"
            ),
        }

    def run_trial(
        self,
        trial_id: str,
        workspace_path: Path,
        prompt_text: str,
        reasoning_effort: str,
        raw_log_dir: Path,
        model: str | None = None,
        timeout_seconds: int = 300,
    ) -> ExecutionResult:
        ok, reason = self.validate_condition(reasoning_effort)
        if not ok:
            return ExecutionResult(succeeded=False, technical_failure_reason=reason)
        return ExecutionResult(
            succeeded=False,
            technical_failure_reason=(
                "Antigravity subagent trials are dispatched by the host Orchestrator tool "
                "invoke_subagent; use `init-workspace` followed by `evaluate-workspace` "
                "after the subagent completes."
            ),
        )
