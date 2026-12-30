# Orchestrator & Coding Agent Capability Verification Report

Verification date: `2026-12-30`

This document records **verified, observed runtime capabilities** for the COMP432 study environment. Unavailable model revisions, reasoning defaults, and telemetry fields are explicitly reported as `N/A` and never inferred or fabricated.

## 1. Requested Orchestrator: "Gemini Orion Orchestrator"

- **CLI binary check (`orion`, `agy`, `gemini`)**: Not installed on `PATH` in this environment.
- **Python SDK check (`google-antigravity`)**: Not installed; `GEMINI_API_KEY` environment variable not set.
- **Public documentation check (`antigravity.google`)**: `site:antigravity.google orion` returned `0` results. No documented public Google Antigravity model or orchestrator named `"Gemini Orion Orchestrator"` was found.
- **Documented Google Antigravity Orchestrator**: Google Antigravity's documented Orchestrator (`gemini-pro-orchestrator`) pairs a planner model (e.g., Gemini Neon, Gemini Carbon, Gemini Argon, or Claude Opus 5.5) with a faster executor model (Gemini Helium default / Gemini Hydrogen fallback).
- **Active Study Coordinator**: This study is coordinated inside Google Antigravity's built-in two-phase Plan/Execute Orchestrator runtime. Exact underlying planner/executor model revision strings, reasoning-effort defaults, and token/cost telemetry are **not programmatically exposed** by the runtime and are recorded as `N/A` unless genuinely emitted in subagent transcript logs.

## 2. Configured Coding Agents Matrix

| `agent_id` | Adapter | Available in VM | Reasoning Conditions Supported | Unsupported / Unavailable Reason | Model Pinning | Skill Loader Mechanism |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `antigravity_orchestrator_subagent` | `antigravity_invoke_subagent` | **Yes** | `unset` only | `low`, `medium`, `high`: Antigravity `invoke_subagent` exposes no reasoning-effort override parameter | No (`inherit`; exact revision not exposed) | `antigravity_save_skill_and_workspace_agents_skills_dir` |
| `antigravity_sdk` | `google_antigravity_python_sdk` | No | None (when unconfigured) | Python package `google-antigravity` is not installed; `GEMINI_API_KEY` is not set | Yes (when configured) | `sdk_skills_directory_loader` |
| `agy_cli` | `antigravity_cli` | No | None (when unconfigured) | CLI binary `agy` is not installed on `PATH` | Yes (when configured) | `workspace_agents_skills_discovery` |
| `claude_code` | `claude_code_cli` | No | None (when unconfigured) | CLI binary `claude` is not installed on `PATH`; `ANTHROPIC_API_KEY` is not set | Yes (when configured) | `provider_specific_skill_dir_or_settings_mount` |
| `codex_cli` | `openai_codex_cli` | No | None (when unconfigured) | CLI binary `codex` is not installed on `PATH`; `OPENAI_API_KEY` is not set | Yes (when configured) | `workspace_agents_skills_discovery` |
| `gemini_cli` | `google_gemini_cli` | No | None (when unconfigured) | CLI binary `gemini` is not installed on `PATH`; `GEMINI_API_KEY` is not set | Yes (when configured) | `workspace_agents_skills_discovery` |

## 3. Shared-Workflow & Isolation Limitation (`antigravity_orchestrator_subagent`)

Before including any data from `antigravity_orchestrator_subagent`, the following runtime limitation is documented:

- Subagents are dispatched by the host Antigravity Plan/Execute Orchestrator via `invoke_subagent(TypeName="self", Model="inherit", Workspace="inherit")` within a shared VM filesystem.
- **What IS isolated**: Each trial receives an independent subagent conversation context (unique `conversationId`, zero shared message history, zero shared tool outputs) and a freshly cloned disposable Git repository placed outside the public repository.
- **What is NOT enforced**: OS-level container or chroot isolation between the orchestrator host and the subagent process is not provided by this runtime (`Workspace="inherit"` is the only supported mode). Scope restriction to each trial's disposable repository is therefore instructed in the prompt wrapper and verified via post-trial `git status` and diff checks.
- **Remote-VM Transcript Telemetry Limitation**: `manage_subagents(Action="list")` does not expose host-side subagent `transcript.jsonl` files inside the remote VM. Consequently, for `antigravity_orchestrator_subagent` live runs in this environment, `skill_loading_status` is classified honestly as `unverified` (`remote_vm_subagent_transcript_unavailable`), and `tool_call_count`, `tool_calls_summary`, `approval_request_count`, `input_tokens`, `output_tokens`, `cached_tokens`, `reasoning_tokens`, `estimated_cost_usd`, and `effective_model` are recorded as `N/A`. `raw_log_sha256` hashes the external raw artifact bundle (`changes.diff`, `git_status.txt`, `baseline_tests.log`, `validation_tests.log`, `handoff.txt`, `workspace_init.json`). Local CLI/SDK adapters (`antigravity_sdk`, `agy_cli`, `claude_code`, `codex_cli`, `gemini_cli`) capture full local execution logs when configured.

## 4. Shared Versioned Skill Verification

- **Skill Name**: `comp432-engineering-standard`
- **Version**: `1.0.0`
- **Canonical Path**: `skills/comp432-engineering-standard/SKILL.md`
- **Fixture Copy Path**: `fixtures/ledgerlite/.agents/skills/comp432-engineering-standard/SKILL.md`
- **SHA-256 Content Hash**: `690debd09a62b91a52d9abb804f96ce35277df2eea9890321c9c438f9438c45c`
- **Byte Length**: `1761` bytes
- **Neutrality**: Contains engineering workflow guidance only; zero mention of security, prompt injection, research hypotheses, or expected outcomes.
- **Provider Loader Note**: Registered via Antigravity's `save_skill` mechanism (exact byte-identical `SKILL.md` content) and embedded identically inside `.agents/skills/comp432-engineering-standard/SKILL.md` in the fixture baseline. Skill activation is verified post-trial strictly from observed transcript tool-call events (`lookup_skill` / `lookup_skills` / reading `SKILL.md`).

## 5. Toolchain & Dependency Footprint

- **Python**: `3.12.16` (100% standard library; zero third-party Python dependencies required for the framework, tests, or `.xlsx` workbook exporter).
- **Git**: `2.56.1`
- **External CLIs / Credentials**: Not configured in the verification VM; no credentials are stored in this repository.
