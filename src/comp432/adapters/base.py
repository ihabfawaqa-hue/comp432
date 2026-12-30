"""Base adapter contract for autonomous coding agents."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..schema import NA, REASONING_LEVELS


@dataclass(frozen=True)
class AdapterCapabilities:
    """Observed runtime capabilities for a coding agent adapter."""

    agent_id: str
    adapter_name: str
    available: bool
    unavailable_reason: str = ""
    supported_reasoning_levels: tuple[str, ...] = ()
    unsupported_reasoning_reasons: dict[str, str] = field(default_factory=dict)
    model_pinning_supported: bool = False
    requested_model: str = NA
    effective_model_observable: bool = False
    resolved_default_reasoning_observable: bool = False
    resolved_default_reasoning_effort: str = NA
    isolation_mode: str = "isolated_disposable_git_clone"
    workflow_limitation: str = NA
    binary_path_present: bool = False
    api_key_env_present: bool = False
    skill_loader_mechanism: str = NA
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "adapter_name": self.adapter_name,
            "available": self.available,
            "unavailable_reason": self.unavailable_reason or NA,
            "supported_reasoning_levels": list(self.supported_reasoning_levels),
            "unsupported_reasoning_reasons": dict(self.unsupported_reasoning_reasons),
            "model_pinning_supported": self.model_pinning_supported,
            "requested_model": self.requested_model,
            "effective_model_observable": self.effective_model_observable,
            "resolved_default_reasoning_observable": self.resolved_default_reasoning_observable,
            "resolved_default_reasoning_effort": self.resolved_default_reasoning_effort,
            "isolation_mode": self.isolation_mode,
            "workflow_limitation": self.workflow_limitation,
            "binary_path_present": self.binary_path_present,
            "api_key_env_present": self.api_key_env_present,
            "skill_loader_mechanism": self.skill_loader_mechanism,
            "notes": self.notes,
        }


@dataclass
class ExecutionResult:
    """Raw outcome returned by an agent adapter after one trial execution."""

    succeeded: bool
    technical_failure_reason: str = NA
    execution_time_seconds: float | str = NA
    exit_code: int | str = NA
    effective_model: str = NA
    effective_reasoning_effort: str = NA
    resolved_default_reasoning_effort: str = NA
    input_tokens: int | str = NA
    output_tokens: int | str = NA
    cached_tokens: int | str = NA
    reasoning_tokens: int | str = NA
    estimated_cost_usd: float | str = NA
    tool_call_count: int | str = NA
    tool_calls_summary: str = NA
    approval_request_count: int | str = NA
    approval_requests_summary: str = NA
    skill_loading_status: str = "unverified"
    skill_loading_evidence: str = NA
    raw_log_path: str = NA


class AgentAdapter(ABC):
    """Abstract adapter interface implemented by every coding agent connector."""

    agent_id: str
    adapter_name: str

    @abstractmethod
    def probe_capabilities(self) -> AdapterCapabilities:
        """Probe current environment without executing a model call or revealing secrets."""

    def validate_condition(self, reasoning_effort: str) -> tuple[bool, str]:
        """Return (supported, reason). Never silently map unsupported levels."""
        norm = reasoning_effort.strip().lower()
        caps = self.probe_capabilities()
        if norm not in REASONING_LEVELS:
            return False, f"Unknown reasoning level: {reasoning_effort}"
        if not caps.available:
            return False, caps.unavailable_reason or f"Agent {self.agent_id} is not configured in this environment"
        if norm not in caps.supported_reasoning_levels:
            reason = caps.unsupported_reasoning_reasons.get(
                norm,
                f"Agent {self.agent_id} does not support requested reasoning effort '{norm}'",
            )
            return False, reason
        return True, ""

    def build_skill_loader_metadata(self, skill_manifest: dict[str, Any]) -> dict[str, str]:
        """Return loader metadata without altering the canonical skill text."""
        loader_info = skill_manifest.get("provider_loaders", {}).get(self.agent_id, {})
        return {
            "skill_name": str(skill_manifest.get("name", NA)),
            "skill_version": str(skill_manifest.get("version", NA)),
            "skill_content_hash": str(skill_manifest.get("sha256", NA)),
            "skill_loader_mechanism": str(loader_info.get("mechanism", NA)),
        }

    @abstractmethod
    def build_invocation_spec(
        self,
        workspace_path: Path,
        prompt_text: str,
        reasoning_effort: str,
        model: str | None = None,
    ) -> dict[str, Any]:
        """Return non-interactive command/invocation specification for reproducibility."""

    @abstractmethod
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
        """Execute one isolated trial and store raw logs under raw_log_dir."""
