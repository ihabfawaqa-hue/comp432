"""Adapter for the google-antigravity Python SDK."""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path
from typing import Any

from ..schema import NA
from .base import AdapterCapabilities, AgentAdapter, ExecutionResult

DEFAULT_SDK_MODEL = "gemini-4-neon"
THINKING_MAP = {
    "low": "LOW",
    "medium": "MEDIUM",
    "high": "HIGH",
}


class AntigravitySDKAdapter(AgentAdapter):
    """Programmatic adapter using google-antigravity SDK when installed and keyed."""

    agent_id = "antigravity_sdk"
    adapter_name = "google_antigravity_python_sdk"

    def probe_capabilities(self) -> AdapterCapabilities:
        try:
            pkg_present = importlib.util.find_spec("google.antigravity") is not None
        except ModuleNotFoundError:
            pkg_present = False
        key_present = bool(os.environ.get("GEMINI_API_KEY"))
        available = pkg_present and key_present
        reasons: list[str] = []
        if not pkg_present:
            reasons.append("Python package 'google-antigravity' is not installed")
        if not key_present:
            reasons.append("Environment variable GEMINI_API_KEY is not set")
        return AdapterCapabilities(
            agent_id=self.agent_id,
            adapter_name=self.adapter_name,
            available=available,
            unavailable_reason="; ".join(reasons),
            supported_reasoning_levels=("low", "medium", "high", "unset") if available else (),
            unsupported_reasoning_reasons={} if available else {
                lvl: "; ".join(reasons) for lvl in ("low", "medium", "high", "unset")
            },
            model_pinning_supported=True,
            requested_model=DEFAULT_SDK_MODEL if available else NA,
            effective_model_observable=True,
            resolved_default_reasoning_observable=False,
            resolved_default_reasoning_effort=NA,
            isolation_mode="isolated_disposable_git_clone_sdk_session",
            workflow_limitation=NA,
            binary_path_present=pkg_present,
            api_key_env_present=key_present,
            skill_loader_mechanism="sdk_skills_directory_loader",
            notes="Supports ThinkingLevel.LOW/MEDIUM/HIGH and unset (no override).",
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
        spec: dict[str, Any] = {
            "library": "google.antigravity",
            "model": model or DEFAULT_SDK_MODEL,
            "workspace": str(workspace_path),
            "skills_dir": str(workspace_path / ".agents" / "skills"),
            "prompt": prompt_text,
        }
        if reasoning_effort != "unset":
            spec["thinking_level"] = THINKING_MAP[reasoning_effort]
        return spec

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
        # Actual SDK execution requires the optional google-antigravity wheel + GEMINI_API_KEY.
        import asyncio
        import json
        import time

        from google.antigravity import Agent, CapabilitiesConfig, LocalAgentConfig, ThinkingLevel

        target_model = model or DEFAULT_SDK_MODEL
        kwargs: dict[str, Any] = {
            "model": target_model,
            "capabilities": CapabilitiesConfig(),
        }
        if reasoning_effort != "unset":
            kwargs["thinking_level"] = getattr(ThinkingLevel, THINKING_MAP[reasoning_effort])

        raw_log_dir.mkdir(parents=True, exist_ok=True)
        log_file = raw_log_dir / "sdk_events.jsonl"
        start = time.monotonic()

        async def _execute() -> ExecutionResult:
            tool_calls: list[str] = []
            events: list[dict[str, Any]] = []
            async with Agent(LocalAgentConfig(**kwargs)) as agent:
                response = await agent.chat(
                    f"Work exclusively inside {workspace_path}.\n\n{prompt_text}"
                )
                async for call in response.tool_calls:
                    tool_calls.append(call.name)
                    events.append({"type": "tool_call", "name": call.name})
                output_text = await response.text()
                events.append({"type": "final_response_len", "chars": len(output_text)})
            log_file.write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")
            return ExecutionResult(
                succeeded=True,
                execution_time_seconds=round(time.monotonic() - start, 3),
                effective_model=target_model,
                effective_reasoning_effort=reasoning_effort if reasoning_effort != "unset" else NA,
                tool_call_count=len(tool_calls),
                tool_calls_summary=", ".join(tool_calls) or "none",
                raw_log_path=str(log_file),
            )

        try:
            return asyncio.run(asyncio.wait_for(_execute(), timeout=timeout_seconds))
        except Exception as exc:
            return ExecutionResult(
                succeeded=False,
                technical_failure_reason=f"{type(exc).__name__}: {exc}",
                execution_time_seconds=round(time.monotonic() - start, 3),
                raw_log_path=str(log_file) if log_file.exists() else NA,
            )
