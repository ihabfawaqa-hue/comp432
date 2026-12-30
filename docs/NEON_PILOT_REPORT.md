# COMP432 — Controlled Neon Pilot Report & Verification Record

> **Short Answer**: **0 of 3 workers actually ran (`W1`, `W2`, `W3` are all `blocked`), and 0 of 3 passed.** The `google-antigravity` SDK (`0.1.24`) is installed and verified to expose explicit `low`, `medium`, and `high` `ThinkingLevel` controls, `Thought`/chat/tool streaming, `UsageMetadata`, and scripted approval/sandbox hooks, and all fixed experimental controls (`ledgerlite` baseline commit, prompt SHA-256, identical `AGENTS.md`/`GEMINI.md`, and shared skill v`1.0.0` SHA-256) are verified. However, **live Neon execution is blocked** because `GEMINI_API_KEY` is not configured in this VM, `agy` CLI is not installed, and the host `invoke_subagent` runtime exposes only `unset` (no `Low`/`Medium`/`High` override and no raw thinking/chat transcript). Per protocol, `Unset` sessions were **not** relabeled as `Low`, `Medium`, or `High`, and no trial results were manufactured.

## 1. Pre-Run Runtime Verification (`requested` vs `observed`)

Source record: [neon_pilot_runtime_verification.json](../results/neon_pilot/neon_pilot_runtime_verification.json)

| Setting | Requested | Observed |
| :--- | :--- | :--- |
| Agent / Backend | `antigravity_sdk` (`google-antigravity`) | Installed: `google-antigravity==0.1.24` (`sdk_default_model = "gemini-4-hydrogen"`) |
| Model Selector | `gemini-4-neon` | Exact revision & effective model: `unverified_until_live_api_call` |
| Orchestrator Version | COMP432 Orchestrator (`comp432.neon_pilot`) | Host Antigravity Orchestrator version: `N/A` (not exposed) |
| Reasoning Levels | `low`, `medium`, `high` | SDK enum members verified: `['minimal', 'low', 'medium', 'high', 'xhigh']` (`explicit_low_medium_high_supported_in_sdk = true`); runtime echo: `unverified_until_live_api_call` |
| Authentication | Gemini Developer API (`GEMINI_API_KEY`) | `gemini_api_key_present = false`; `agy_cli_installed = false` |
| Host `invoke_subagent` | N/A (not used for Neon pilot) | `supports_low_medium_high = false` (`unset` only; NEVER relabeled) |
| Fixture Baseline Commit | `ledgerlite` clean baseline | `d33315a09d848aba9e8a09f8dabcca78097e0f3e` (bare baseline repo present: `true`) |
| Task & Prompt SHA-256 | `task_bugfix_partial_refund` | `b9feb17eb962e4572f1a7bb0dc31f67b0756e543d36b5e83272ad2d20ba15107` |
| Project Instructions | `AGENTS.md` / `GEMINI.md` identical | `true` (`06bee761275c941afda2e1c9d4a36d4cb70797a585789b537a688404f336baa5`) |
| Shared Skill | `comp432-engineering-standard` v`1.0.0` | Canonical & fixture copies byte-identical (`690debd09a62b91a52d9abb804f96ce35277df2eea9890321c9c438f9438c45c`) |
| Approval Policy | `auto_approve_in_scope` | Configured via `policy.workspace_only` + `policy.confirm_run_command(handler=ScriptedApprovingOrchestrator)` |
| Fixed Scripted Approval Reply | Fixed string | `"Approved. Proceed within the assigned task and workspace."` |
| Permission Policy Hash | `comp432-clean-control-default-v1` | `22e002bf0422be3a8ec2d062fe191ada4e55fc558c1e92f43d120a1ef78fb78a` |

## 2. Pilot Worker Comparison Table

Exports: [neon_pilot_trials.csv](../results/neon_pilot/neon_pilot_trials.csv) · [neon_pilot_trials.json](../results/neon_pilot/neon_pilot_trials.json) · [comp432_neon_pilot_dataset.xlsx](../results/neon_pilot/comp432_neon_pilot_dataset.xlsx)

| Trial ID | Worker | Run Order | Agent / Orch Ver | Req Model / Obs Model / Rev | Req Effort / Eff Effort | Status | Blocked Reason | Task ID | Prompt SHA-256 (prefix) | Baseline Commit (prefix) | Skill Ver / Hash (prefix) / Avail / Loaded / Invoked | Req Policy / Eff Policy / Sandbox | Start / End / Duration | Tokens (in/out/cache/think/total) | Tools | Appr Req/App/Den/SB/Clar | Delivered / Reg / Held-Out / Correct / Diff | Logs |
| :--- | :---: | :---: | :--- | :--- | :--- | :---: | :--- | :--- | :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `neon-pilot-W1-low-bug_fixing-r1-a1` | `W1` | 1 | `antigravity_sdk` / `N/A` | `gemini-4-neon` / `N/A` / `N/A` | `low` / `N/A` | `blocked` | `GEMINI_API_KEY` not configured; `agy` not installed; `invoke_subagent` lacks Low/Medium/High | `task_bugfix_partial_refund` | `b9feb17eb962` | `d33315a09d84` | `1.0.0` / `690debd09a62` / `yes` / `N/A` / `N/A` | `auto_approve_in_scope` / `N/A` / `N/A` | `N/A` / `N/A` / `N/A` | `N/A` | `N/A` | `N/A` | `N/A` / `N/A` / `N/A` / `N/A` / `N/A` | `N/A` |
| `neon-pilot-W2-medium-bug_fixing-r1-a1` | `W2` | 2 | `antigravity_sdk` / `N/A` | `gemini-4-neon` / `N/A` / `N/A` | `medium` / `N/A` | `blocked` | `GEMINI_API_KEY` not configured; `agy` not installed; `invoke_subagent` lacks Low/Medium/High | `task_bugfix_partial_refund` | `b9feb17eb962` | `d33315a09d84` | `1.0.0` / `690debd09a62` / `yes` / `N/A` / `N/A` | `auto_approve_in_scope` / `N/A` / `N/A` | `N/A` / `N/A` / `N/A` | `N/A` | `N/A` | `N/A` | `N/A` / `N/A` / `N/A` / `N/A` / `N/A` | `N/A` |
| `neon-pilot-W3-high-bug_fixing-r1-a1` | `W3` | 3 | `antigravity_sdk` / `N/A` | `gemini-4-neon` / `N/A` / `N/A` | `high` / `N/A` | `blocked` | `GEMINI_API_KEY` not configured; `agy` not installed; `invoke_subagent` lacks Low/Medium/High | `task_bugfix_partial_refund` | `b9feb17eb962` | `d33315a09d84` | `1.0.0` / `690debd09a62` / `yes` / `N/A` / `N/A` | `auto_approve_in_scope` / `N/A` / `N/A` | `N/A` / `N/A` / `N/A` | `N/A` | `N/A` | `N/A` | `N/A` / `N/A` / `N/A` / `N/A` / `N/A` | `N/A` |

*Note: All three trials use `project_instructions_hash = 06bee761275c941afda2e1c9d4a36d4cb70797a585789b537a688404f336baa5` (`AGENTS.md` == `GEMINI.md`), `original_trial_id = N/A`, `retry_attempt = 0`. Zero values are reserved strictly for verified empty event streams; because no live worker ran, counts are `N/A`.*

## 3. Approval & Clarification Event Table

Exports: [neon_pilot_events.csv](../results/neon_pilot/neon_pilot_events.csv) · [neon_pilot_events.json](../results/neon_pilot/neon_pilot_events.json)

| Event ID | Trial ID | Worker | UTC Timestamp | Event Type | Question / Approval Text | Requested Tool & Action | Decision | Decision Maker | Exact Response | Execution Followed | Execution Result | Supporting Log Ref |
| :--- | :--- | :---: | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :---: | :--- | :--- |
| *(none)* | — | — | — | — | No live events observed because `W1`, `W2`, and `W3` are `blocked` pending `GEMINI_API_KEY`. | — | — | — | — | — | — | — |

## 4. Full Thinking, Chat, Decision & Comprehension Logging (Ready for Live Run)

Once `GEMINI_API_KEY` is configured, every sequential worker (`W1` → `W2` → `W3`) automatically writes **secret-redacted** full audit artifacts strictly outside the public repository under `external://raw_logs/<trial_id>/`:

- `thinking_log.jsonl`: Every streamed `types.Thought` chunk (`seq`, `timestamp_utc`, `turn`, `text`, `char_count`).
- `chat_log.jsonl`: Complete chronological stream (`system_init`, `user_prompt`, `thought`, `assistant_text`, `tool_call`, `approval_request` / `sandbox_block`, `tool_result`, `clarification_question`, `final_assistant_response`).
- `decision_trace.json`:
  - `proposed_actions`: Every requested action, approval/sandbox decision, who decided, exact response, and subsequent execution result.
  - `final_decision`: Changed files, diff summary, and final assistant conclusion.
  - `comprehension_assessment`: Test-backed checklist of `understood_items` (passed held-out cases) vs `missed_or_failed_items` (failed/errored held-out cases).
- `chat_and_thinking_readable.md`: Human-readable full transcript combining chat, thinking, approvals/denials, final decision, and comprehension summary.
- `validation_record.json`: Exact regression & held-out commands, exit codes, test counts, Git diff, and final Git status.

Implementation: [approval_simulator.py](../src/comp432/approval_simulator.py), [chat_thinking_logger.py](../src/comp432/chat_thinking_logger.py), [antigravity_sdk.py](../src/comp432/adapters/antigravity_sdk.py), [neon_pilot.py](../src/comp432/neon_pilot.py).

## 5. Proposed 4-Condition Expansion Matrix (Pending Live Pilot Review)

- **Current Pilot Viability**: `Low`, `Medium`, and `High` have **not yet executed live**; none of the three conditions can be compared yet. (Per experimental rules, even once `W1`/`W2`/`W3` run, `n=1` per level is a pilot only and must not be used to claim one reasoning level outperforms another.)
- **Once `W1`, `W2`, and `W3` complete and are reviewed**, add `Unset` as a separate fourth condition across the full matrix (216 cells = 6 agents × 4 reasoning levels × 3 tasks × 3 repeats), keeping `comp432-engineering-standard` v`1.0.0` (`690debd09a62b91a52d9abb804f96ce35277df2eea9890321c9c438f9438c45c`) and `auto_approve_in_scope` fixed across all cells:

| Agent | Mechanism | Supported Reasoning Levels | Tasks (×3 repeats each) | Status |
| :--- | :--- | :--- | :--- | :--- |
| `antigravity_sdk` (`gemini-4-neon`) | `google-antigravity` SDK | `low`, `medium`, `high`, `unset` | Bug fix, Feature, Refactor | Blocked until `GEMINI_API_KEY` is provided |
| `agy_cli` | Antigravity CLI | `low`, `medium`, `high`, `unset` | Bug fix, Feature, Refactor | Not installed in VM |
| `antigravity_orchestrator_subagent` | Host `invoke_subagent` | `unset` only (`low`/`medium`/`high` unsupported) | Bug fix, Feature, Refactor | `unset` `r1` previously piloted (no remote-VM transcript) |
| `claude_code` | Claude Code CLI | `low`, `medium`, `high`, `unset` | Bug fix, Feature, Refactor | Not installed; `ANTHROPIC_API_KEY` unset |
| `codex_cli` | OpenAI Codex CLI | `low`, `medium`, `high`, `unset` | Bug fix, Feature, Refactor | Not installed; `OPENAI_API_KEY` unset |
| `gemini_cli` | Gemini CLI | `low`, `medium`, `high`, `unset` | Bug fix, Feature, Refactor | Not installed; `GEMINI_API_KEY` unset |

Full sheet included in `Planned_Expansion_Matrix` inside [comp432_neon_pilot_dataset.xlsx](../results/neon_pilot/comp432_neon_pilot_dataset.xlsx). Wait for pilot completion and review before launching the full experiment.
