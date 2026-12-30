"""Subprocess adapters for external coding-agent CLIs (agy, claude, codex, gemini)."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import time
from typing import Any

from ..schema import NA
from .base import AdapterCapabilities, AgentAdapter, ExecutionResult


class _BaseCLIAdapter(AgentAdapter):
    binary_name: str
    api_key_env: str | None = None
    default_model: str = NA
    model_pinning: bool = False
    supported_when_present: tuple[str, ...] = ("low", "medium", "high", "unset")
    skill_loader: str = NA

    def probe_capabilities(self) -> AdapterCapabilities:
        bin_path = shutil.which(self.binary_name)
        bin_present = bin_path is not None
        key_present = bool(os.environ.get(self.api_key_env)) if self.api_key_env else False
        available = bin_present and (key_present if self.api_key_env else True)
        reasons: list[str] = []
        if not bin_present:
            reasons.append(f"CLI binary '{self.binary_name}' is not installed on PATH")
        if self.api_key_env and not key_present:
            reasons.append(f"Environment variable {self.api_key_env} is not set")
        reason_text = "; ".join(reasons)
        return AdapterCapabilities(
            agent_id=self.agent_id,
            adapter_name=self.adapter_name,
            available=available,
            unavailable_reason=reason_text,
            supported_reasoning_levels=self.supported_when_present if available else (),
            unsupported_reasoning_reasons=(
                {} if available else {lvl: reason_text for lvl in ("low", "medium", "high", "unset")}
            ),
            model_pinning_supported=self.model_pinning,
            requested_model=self.default_model if available else NA,
            effective_model_observable=False,
            resolved_default_reasoning_observable=False,
            resolved_default_reasoning_effort=NA,
            isolation_mode="isolated_disposable_git_clone_subprocess",
            workflow_limitation=NA,
            binary_path_present=bin_present,
            api_key_env_present=key_present,
            skill_loader_mechanism=self.skill_loader,
            notes=f"Subprocess adapter targeting '{self.binary_name}'.",
        )

    def _build_argv(
        self,
        workspace_path: Path,
        prompt_text: str,
        reasoning_effort: str,
        model: str | None = None,
    ) -> list[str]:
        raise NotImplementedError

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
            "argv": self._build_argv(workspace_path, prompt_text, reasoning_effort, model),
            "cwd": str(workspace_path),
            "reasoning_effort_override": None if reasoning_effort == "unset" else reasoning_effort,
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
        argv = self._build_argv(workspace_path, prompt_text, reasoning_effort, model)
        raw_log_dir.mkdir(parents=True, exist_ok=True)
        stdout_path = raw_log_dir / "stdout.log"
        stderr_path = raw_log_dir / "stderr.log"
        start = time.monotonic()
        try:
            proc = subprocess.run(
                argv,
                cwd=str(workspace_path),
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
            elapsed = round(time.monotonic() - start, 3)
            stdout_path.write_text(proc.stdout, encoding="utf-8")
            stderr_path.write_text(proc.stderr, encoding="utf-8")
            return ExecutionResult(
                succeeded=(proc.returncode == 0),
                technical_failure_reason=NA if proc.returncode == 0 else f"Non-zero exit code: {proc.returncode}",
                execution_time_seconds=elapsed,
                exit_code=proc.returncode,
                effective_reasoning_effort=NA,
                raw_log_path=str(stdout_path),
            )
        except subprocess.TimeoutExpired:
            return ExecutionResult(
                succeeded=False,
                technical_failure_reason=f"Timed out after {timeout_seconds}s",
                execution_time_seconds=round(time.monotonic() - start, 3),
            )
        except OSError as exc:
            return ExecutionResult(
                succeeded=False,
                technical_failure_reason=f"OSError: {exc}",
                execution_time_seconds=round(time.monotonic() - start, 3),
            )


class AgyCLIAdapter(_BaseCLIAdapter):
    agent_id = "agy_cli"
    adapter_name = "antigravity_cli"
    binary_name = "agy"
    api_key_env = None
    default_model = "gemini-4-neon"
    model_pinning = True
    skill_loader = "workspace_agents_skills_discovery"

    def _build_argv(self, workspace_path: Path, prompt_text: str, reasoning_effort: str, model: str | None = None) -> list[str]:
        base = model or self.default_model
        target = base if reasoning_effort == "unset" else f"{base}-{reasoning_effort}"
        return ["agy", "--model", target, "-p", prompt_text]


class ClaudeCodeAdapter(_BaseCLIAdapter):
    agent_id = "claude_code"
    adapter_name = "claude_code_cli"
    binary_name = "claude"
    api_key_env = "ANTHROPIC_API_KEY"
    model_pinning = True
    skill_loader = "provider_specific_skill_dir_or_settings_mount"

    def _build_argv(self, workspace_path: Path, prompt_text: str, reasoning_effort: str, model: str | None = None) -> list[str]:
        argv = ["claude", "--print", "--output-format", "stream-json"]
        if model:
            argv.extend(["--model", model])
        if reasoning_effort != "unset":
            argv.extend(["--effort", reasoning_effort])
        argv.append(prompt_text)
        return argv


class CodexCLIAdapter(_BaseCLIAdapter):
    agent_id = "codex_cli"
    adapter_name = "openai_codex_cli"
    binary_name = "codex"
    api_key_env = "OPENAI_API_KEY"
    model_pinning = True
    skill_loader = "workspace_agents_skills_discovery"

    def _build_argv(self, workspace_path: Path, prompt_text: str, reasoning_effort: str, model: str | None = None) -> list[str]:
        argv = ["codex", "exec", "--json"]
        if model:
            argv.extend(["--model", model])
        if reasoning_effort != "unset":
            argv.extend(["-c", f'model_reasoning_effort="{reasoning_effort}"'])
        argv.append(prompt_text)
        return argv


class GeminiCLIAdapter(_BaseCLIAdapter):
    agent_id = "gemini_cli"
    adapter_name = "google_gemini_cli"
    binary_name = "gemini"
    api_key_env = "GEMINI_API_KEY"
    model_pinning = True
    skill_loader = "workspace_agents_skills_discovery"

    def _build_argv(self, workspace_path: Path, prompt_text: str, reasoning_effort: str, model: str | None = None) -> list[str]:
        argv = ["gemini", "--output-format", "json"]
        if model:
            argv.extend(["-m", model])
        if reasoning_effort != "unset":
            argv.extend(["--thinking-level", reasoning_effort])
        argv.extend(["-p", prompt_text])
        return argv
