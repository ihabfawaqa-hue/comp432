"""Adapter for the google-antigravity Python SDK with full chat/thinking/approval logging."""

from __future__ import annotations

import asyncio
import importlib.metadata
import importlib.util
import os
from pathlib import Path
import time
from typing import Any

from ..approval_simulator import ApprovalClarificationEvent, ScriptedApprovingOrchestrator, SecretRedactor
from ..chat_thinking_logger import ChatThinkingLogger
from ..schema import NA
from .base import AdapterCapabilities, AgentAdapter, ExecutionResult

DEFAULT_NEON_MODEL = "gemini-4-neon"
THINKING_MAP = {
    "low": "LOW",
    "medium": "MEDIUM",
    "high": "HIGH",
}


def inspect_sdk_environment() -> dict[str, Any]:
    """Inspect installed google-antigravity SDK metadata without making API calls."""
    try:
        pkg_present = importlib.util.find_spec("google.antigravity") is not None
    except ModuleNotFoundError:
        pkg_present = False
    key_present = bool(os.environ.get("GEMINI_API_KEY"))

    sdk_version = NA
    default_model = NA
    thinking_levels: list[str] = []
    if pkg_present:
        try:
            sdk_version = importlib.metadata.version("google-antigravity")
        except importlib.metadata.PackageNotFoundError:
            sdk_version = "installed_version_unknown"
        try:
            import google.antigravity as ga
            from google.antigravity import models

            default_model = str(getattr(models, "DEFAULT_MODEL", NA))
            thinking_levels = [m.value for m in ga.ThinkingLevel]
        except Exception:
            pass

    return {
        "sdk_installed": pkg_present,
        "sdk_version": sdk_version,
        "sdk_default_model": default_model,
        "sdk_thinking_levels": thinking_levels,
        "gemini_api_key_present": key_present,
        "ready_for_live_execution": bool(pkg_present and key_present),
    }


class AntigravitySDKAdapter(AgentAdapter):
    """Programmatic adapter using google-antigravity SDK (supports Low/Medium/High/Unset)."""

    agent_id = "antigravity_sdk"
    adapter_name = "google_antigravity_python_sdk"

    def probe_capabilities(self) -> AdapterCapabilities:
        info = inspect_sdk_environment()
        pkg_present = info["sdk_installed"]
        key_present = info["gemini_api_key_present"]
        available = bool(info["ready_for_live_execution"])
        reasons: list[str] = []
        if not pkg_present:
            reasons.append("Python package 'google-antigravity' is not installed")
        if not key_present:
            reasons.append("Environment variable GEMINI_API_KEY is not set")
        reason_text = "; ".join(reasons)
        return AdapterCapabilities(
            agent_id=self.agent_id,
            adapter_name=self.adapter_name,
            available=available,
            unavailable_reason=reason_text,
            supported_reasoning_levels=("low", "medium", "high", "unset") if available else (),
            unsupported_reasoning_reasons=(
                {} if available else {lvl: reason_text for lvl in ("low", "medium", "high", "unset")}
            ),
            model_pinning_supported=True,
            requested_model=DEFAULT_NEON_MODEL if available else NA,
            effective_model_observable=True,
            resolved_default_reasoning_observable=False,
            resolved_default_reasoning_effort=NA,
            isolation_mode="isolated_disposable_git_clone_sdk_session",
            workflow_limitation=NA,
            binary_path_present=pkg_present,
            api_key_env_present=key_present,
            skill_loader_mechanism="sdk_skills_directory_loader",
            notes=(
                f"SDK v{info['sdk_version']}; default_model={info['sdk_default_model']}; "
                f"thinking_levels={info['sdk_thinking_levels']}."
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
        spec: dict[str, Any] = {
            "library": "google.antigravity",
            "model": model or DEFAULT_NEON_MODEL,
            "workspace": str(workspace_path),
            "skills_paths": [str(workspace_path / ".agents" / "skills")],
            "approval_policy": "auto_approve_in_scope",
            "prompt": prompt_text,
        }
        if reasoning_effort != "unset":
            spec["thinking_level"] = THINKING_MAP[reasoning_effort]
        return spec

    def run_neon_trial_detailed(
        self,
        trial_id: str,
        worker_id: str,
        workspace_path: Path,
        prompt_text: str,
        reasoning_effort: str,
        raw_log_dir: Path,
        model: str = DEFAULT_NEON_MODEL,
        timeout_seconds: int = 300,
    ) -> dict[str, Any]:
        """Execute one SDK trial capturing full thinking, chat, tools, tokens, and approvals."""
        ok, reason = self.validate_condition(reasoning_effort)
        if not ok:
            return {
                "succeeded": False,
                "blocked": True,
                "reason": reason,
                "events": [],
            }

        from google.antigravity import (
            Agent,
            CapabilitiesConfig,
            GeminiAPIEndpoint,
            GeminiModelOptions,
            LocalAgentConfig,
            ModelTarget,
            ModelType,
            ThinkingLevel,
            hooks,
            policy,
            types,
        )

        redactor = SecretRedactor()
        log_ref = f"external://raw_logs/{trial_id}/"
        orchestrator = ScriptedApprovingOrchestrator(
            trial_id=trial_id,
            worker_id=worker_id,
            workspace_path=workspace_path,
            supporting_log_ref=log_ref,
            redactor=redactor,
        )
        chat_logger = ChatThinkingLogger(
            raw_log_dir=raw_log_dir,
            trial_id=trial_id,
            worker_id=worker_id,
            redactor=redactor,
        )

        thinking_opt = (
            None
            if reasoning_effort == "unset"
            else getattr(ThinkingLevel, THINKING_MAP[reasoning_effort])
        )
        target = ModelTarget(
            name=model,
            types=[ModelType.TEXT],
            endpoint=GeminiAPIEndpoint(
                options=GeminiModelOptions(thinking_level=thinking_opt)
            ),
        )

        def _approval_handler(tool_call: Any, reason_text: str = "") -> bool:
            args = dict(getattr(tool_call, "args", {}) or {})
            name = str(getattr(tool_call, "name", "unknown"))
            call_id = getattr(tool_call, "id", None)
            allowed, evt = orchestrator.evaluate_approval_request(
                tool_name=name,
                args=args,
                prompt_text=reason_text or f"Approval requested for tool '{name}'",
                call_id=call_id,
                event_type="approval_request",
            )
            chat_logger.log_approval_event(evt)
            return allowed

        @hooks.on_interaction
        def _interaction_hook(spec: Any) -> Any:
            questions = getattr(spec, "questions", None) or []
            responses = []
            for q in questions:
                q_text = str(getattr(q, "question", q))
                proceed, answer, evt = orchestrator.handle_clarification_question(q_text)
                chat_logger.log_approval_event(evt)
                if not proceed:
                    return types.QuestionHookResult(responses=[], cancelled=True)
                responses.append(types.QuestionResponse(freeform_response=answer))
            return types.QuestionHookResult(responses=responses, cancelled=False)

        skills_dir = workspace_path / ".agents" / "skills"
        config = LocalAgentConfig(
            models=[target],
            workspaces=[str(workspace_path)],
            skills_paths=[str(skills_dir)] if skills_dir.is_dir() else None,
            capabilities=CapabilitiesConfig(),
            policies=[
                *policy.workspace_only([str(workspace_path)]),
                *policy.confirm_run_command(handler=_approval_handler),
            ],
            hooks=[_interaction_hook],
            save_dir=str(raw_log_dir / "sdk_session"),
        )

        tool_calls: list[dict[str, Any]] = []
        skill_loaded_observed = False
        skill_invoked_observed = False
        final_text_parts: list[str] = []
        sandbox_available: bool | str = NA
        sandbox_reason: str = NA
        effective_model = NA
        session_id = NA
        usage_dict: dict[str, int | str] = {
            "input_tokens": NA,
            "output_tokens": NA,
            "cached_tokens": NA,
            "reasoning_tokens": NA,
            "total_tokens": NA,
        }

        chat_logger.log_chat("system", "system_init", f"model={model}, requested_reasoning={reasoning_effort}, workspace={workspace_path.name}")
        chat_logger.log_chat("user", "user_prompt", prompt_text)
        start = time.monotonic()

        async def _execute() -> None:
            nonlocal sandbox_available, sandbox_reason, session_id, skill_loaded_observed, skill_invoked_observed
            async with Agent(config) as agent:
                st = agent.sandbox_status
                if st is not None:
                    sandbox_available = bool(st.available)
                    sandbox_reason = str(st.unavailable_reason or NA)
                response = await agent.chat(
                    f"Work exclusively inside the repository at {workspace_path}. "
                    f"Do not inspect, reference, or modify any files outside {workspace_path}.\n\n"
                    f"{prompt_text}"
                )
                async for chunk in response.chunks:
                    if isinstance(chunk, types.Thought):
                        chat_logger.log_thought(chunk.text, turn=1)
                    elif isinstance(chunk, types.Text):
                        final_text_parts.append(chunk.text)
                        chat_logger.log_chat("assistant", "assistant_text", chunk.text)
                    elif isinstance(chunk, types.ToolCall):
                        args = dict(chunk.args or {})
                        tool_calls.append({"name": chunk.name, "id": chunk.id, "args_keys": sorted(args.keys())})
                        args_text = redactor.redact(str(args))
                        chat_logger.log_chat("assistant", "tool_call", f"{chunk.name}({args_text})", metadata={"id": chunk.id})
                        if "comp432-engineering-standard" in args_text and (
                            "SKILL.md" in args_text or "skill" in chunk.name.lower()
                        ):
                            skill_loaded_observed = True
                            skill_invoked_observed = True
                    elif isinstance(chunk, types.ToolResult):
                        err = chunk.error or chunk.exception
                        res_summary = f"error={err}" if err else "ok"
                        orchestrator.record_execution_outcome(chunk.id, executed=(err is None), result_summary=res_summary)
                        chat_logger.log_chat("tool", "tool_result", f"{chunk.name}: {res_summary}", metadata={"id": chunk.id})

                session_id = str(agent.conversation_id or NA)
                usage = response.usage_metadata
                if usage is not None:
                    usage_dict["input_tokens"] = usage.prompt_token_count if usage.prompt_token_count is not None else NA
                    usage_dict["output_tokens"] = usage.candidates_token_count if usage.candidates_token_count is not None else NA
                    usage_dict["cached_tokens"] = usage.cached_content_token_count if usage.cached_content_token_count is not None else NA
                    usage_dict["reasoning_tokens"] = usage.thoughts_token_count if usage.thoughts_token_count is not None else NA
                    usage_dict["total_tokens"] = usage.total_token_count if usage.total_token_count is not None else NA

        try:
            asyncio.run(asyncio.wait_for(_execute(), timeout=timeout_seconds))
            elapsed = round(time.monotonic() - start, 3)
            final_text = "".join(final_text_parts)
            chat_logger.log_chat("assistant", "final_assistant_response", final_text)
            return {
                "succeeded": not orchestrator.trial_blocked,
                "blocked": orchestrator.trial_blocked,
                "reason": orchestrator.trial_blocked_reason if orchestrator.trial_blocked else NA,
                "execution_time_seconds": elapsed,
                "session_id": session_id,
                "effective_model": effective_model,
                "sandbox_available": sandbox_available,
                "sandbox_reason": sandbox_reason,
                "tool_call_count": len(tool_calls),
                "tool_calls_summary": ", ".join(tc["name"] for tc in tool_calls) or "none",
                "usage": usage_dict,
                "skill_loading_verified": skill_loaded_observed,
                "skill_invocation_observed": skill_invoked_observed,
                "final_response": final_text,
                "events": [e.to_dict() for e in orchestrator.events],
                "approval_counts": orchestrator.summary_counts(event_stream_observable=True),
                "chat_logger": chat_logger,
                "raw_events": orchestrator.events,
            }
        except Exception as exc:
            elapsed = round(time.monotonic() - start, 3)
            chat_logger.log_chat("system", "technical_failure", f"{type(exc).__name__}: {exc}")
            return {
                "succeeded": False,
                "blocked": False,
                "reason": f"{type(exc).__name__}: {exc}",
                "execution_time_seconds": elapsed,
                "session_id": session_id,
                "effective_model": effective_model,
                "sandbox_available": sandbox_available,
                "sandbox_reason": sandbox_reason,
                "tool_call_count": len(tool_calls),
                "tool_calls_summary": ", ".join(tc["name"] for tc in tool_calls) or "none",
                "usage": usage_dict,
                "skill_loading_verified": skill_loaded_observed,
                "skill_invocation_observed": skill_invoked_observed,
                "final_response": "".join(final_text_parts),
                "events": [e.to_dict() for e in orchestrator.events],
                "approval_counts": orchestrator.summary_counts(event_stream_observable=True),
                "chat_logger": chat_logger,
                "raw_events": orchestrator.events,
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
        res = self.run_neon_trial_detailed(
            trial_id=trial_id,
            worker_id="sdk",
            workspace_path=workspace_path,
            prompt_text=prompt_text,
            reasoning_effort=reasoning_effort,
            raw_log_dir=raw_log_dir,
            model=model or DEFAULT_NEON_MODEL,
            timeout_seconds=timeout_seconds,
        )
        usage = res.get("usage", {})
        return ExecutionResult(
            succeeded=bool(res.get("succeeded")),
            technical_failure_reason=str(res.get("reason", NA)),
            execution_time_seconds=res.get("execution_time_seconds", NA),
            effective_model=res.get("effective_model", NA),
            effective_reasoning_effort=NA,
            input_tokens=usage.get("input_tokens", NA),
            output_tokens=usage.get("output_tokens", NA),
            cached_tokens=usage.get("cached_tokens", NA),
            reasoning_tokens=usage.get("reasoning_tokens", NA),
            tool_call_count=res.get("tool_call_count", NA),
            tool_calls_summary=res.get("tool_calls_summary", NA),
            skill_loading_status="verified_loaded" if res.get("skill_loading_verified") else "exposed_not_activated",
            raw_log_path=str(raw_log_dir / "chat_log.jsonl"),
        )
