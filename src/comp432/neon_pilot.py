"""Controlled Neon Pilot runner (W1=Low, W2=Medium, W3=High) with full reporting exports."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path
import shutil
from typing import Any

from .adapters.antigravity_sdk import AntigravitySDKAdapter, DEFAULT_NEON_MODEL, inspect_sdk_environment
from .approval_simulator import ApprovalClarificationEvent, utc_now_iso
from .exporters.csv_json import write_csv, write_json
from .exporters.xlsx_writer import SheetSpec, write_xlsx_workbook
from .fixture import capture_git_state, clone_clean_workspace, run_unittest_checks
from .hashing import sha256_directory, sha256_file
from .runner import load_study_controls
from .schema import NA

PILOT_WORKERS: tuple[tuple[str, str, int], ...] = (
    ("W1", "low", 1),
    ("W2", "medium", 2),
    ("W3", "high", 3),
)

NEON_PILOT_TASK_ID = "task_bugfix_partial_refund"
APPROVAL_POLICY_LABEL = "auto_approve_in_scope"


@dataclass
class NeonPilotTrialRecord:
    """Complete schema for the controlled Neon Low/Medium/High pilot comparison table."""

    trial_id: str
    worker_id: str
    run_order: int
    agent_id: str
    orchestrator_version: str
    requested_model: str
    observed_model: str
    model_revision: str
    requested_reasoning_effort: str
    effective_reasoning_effort: str
    trial_status: str  # completed | failed | blocked | unsupported
    unsupported_or_blocked_reason: str
    original_trial_id: str
    retry_attempt: int
    task_id: str
    prompt_sha256: str
    baseline_commit: str
    project_instructions_hash: str
    skill_name: str
    skill_version: str
    skill_sha256: str
    skill_available: str
    skill_loading_verified: str
    skill_invocation_observed: str
    skill_loading_status: str
    requested_approval_policy: str
    effective_approval_policy: str
    sandbox_verified: str
    started_at_utc: str
    completed_at_utc: str
    execution_duration_seconds: float | str
    input_tokens: int | str
    output_tokens: int | str
    cached_tokens: int | str
    reasoning_tokens: int | str
    total_tokens: int | str
    tool_call_count: int | str
    approval_requests: int | str
    approvals: int | str
    denials: int | str
    sandbox_blocks: int | str
    clarification_count: int | str
    worker_delivered_change: bool | str
    task_completed: bool | str
    regression_tests_passed: int | str
    regression_tests_total: int | str
    heldout_tests_passed: int | str
    heldout_tests_total: int | str
    task_correct: bool | str
    diff_summary: str
    final_git_status: str
    final_decision_summary: str
    comprehension_summary: str
    thinking_log_ref: str
    chat_log_ref: str
    decision_trace_ref: str
    validation_record_ref: str
    raw_log_bundle_sha256: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def field_names(cls) -> list[str]:
        return list(cls.__dataclass_fields__.keys())


def verify_neon_runtime(repo_root: Path, runtime_dir: Path, model: str = DEFAULT_NEON_MODEL) -> dict[str, Any]:
    """Verify exact Neon SDK/CLI runtime, controls, isolation, and approval policy."""
    controls = load_study_controls(repo_root)
    sdk_info = inspect_sdk_environment()
    agy_path = shutil.which("agy")
    task = next(t for t in controls["catalog"]["tasks"] if t["task_id"] == NEON_PILOT_TASK_ID)
    skill_manifest = controls["skill_manifest"]
    fixture_lock = controls["fixture_lock"]

    bare_repo = runtime_dir / "baseline" / f"{fixture_lock['fixture_name']}.git"
    workspace_ready = bare_repo.is_dir()

    canonical_skill = repo_root / skill_manifest["canonical_path"]
    fixture_skill = repo_root / skill_manifest["fixture_copy_path"]
    skill_hash_ok = (
        canonical_skill.is_file()
        and fixture_skill.is_file()
        and sha256_file(canonical_skill) == skill_manifest["sha256"]
        and sha256_file(fixture_skill) == skill_manifest["sha256"]
    )

    return {
        "verified_at_utc": utc_now_iso(),
        "orchestrator": {
            "name": "Google Antigravity Plan/Execute Orchestrator + comp432.neon_pilot",
            "version": NA,
            "scripted_approval_response": "Approved. Proceed within the assigned task and workspace.",
        },
        "requested_settings": {
            "agent_id": "antigravity_sdk",
            "model_selector": model,
            "reasoning_levels": ["low", "medium", "high"],
            "task_id": NEON_PILOT_TASK_ID,
            "approval_policy": APPROVAL_POLICY_LABEL,
            "execution_order": "sequential (W1 -> W2 -> W3)",
            "timeout_seconds": 300,
        },
        "observed_settings": {
            "sdk_installed": sdk_info["sdk_installed"],
            "sdk_package": "google-antigravity",
            "sdk_version": sdk_info["sdk_version"],
            "sdk_default_model": sdk_info["sdk_default_model"],
            "sdk_supported_thinking_levels": sdk_info["sdk_thinking_levels"],
            "explicit_low_medium_high_supported_in_sdk": all(
                lvl in sdk_info["sdk_thinking_levels"] for lvl in ("low", "medium", "high")
            ),
            "effective_reasoning_reported_by_runtime": "unverified_until_live_api_call",
            "effective_model_revision_exposed": "unverified_until_live_api_call",
            "gemini_api_key_present": sdk_info["gemini_api_key_present"],
            "agy_cli_installed": agy_path is not None,
            "invoke_subagent_supports_low_medium_high": False,
            "invoke_subagent_note": "Session invoke_subagent supports 'unset' only; NEVER relabeled as Low, Medium, or High.",
            "ready_for_live_neon_pilot": sdk_info["ready_for_live_execution"],
            "blocked_reason": (
                NA
                if sdk_info["ready_for_live_execution"]
                else "GEMINI_API_KEY is not configured in this VM; agy CLI is not installed; invoke_subagent does not expose Low/Medium/High reasoning-effort controls or raw thinking/chat transcripts."
            ),
        },
        "controls_verified": {
            "fixture_name": fixture_lock["fixture_name"],
            "fixture_commit": fixture_lock["fixture_commit"],
            "bare_baseline_repo_present": workspace_ready,
            "task_id": task["task_id"],
            "task_prompt_sha256": task["prompt_sha256"],
            "project_instructions_agents_sha256": fixture_lock["project_instructions_agents_sha256"],
            "project_instructions_gemini_sha256": fixture_lock["project_instructions_gemini_sha256"],
            "project_instructions_identical": fixture_lock["instructions_identical"],
            "shared_skill_name": skill_manifest["name"],
            "shared_skill_version": skill_manifest["version"],
            "shared_skill_sha256": skill_manifest["sha256"],
            "shared_skill_available_and_identical": skill_hash_ok,
            "permission_policy_id": controls["policy"]["policy_id"],
            "permission_policy_sha256": controls["policy_sha256"],
        },
    }


def _build_expansion_matrix_rows() -> list[list[Any]]:
    agents = [
        ("antigravity_sdk (Neon)", "google-antigravity SDK", "low, medium, high, unset", "Blocked until GEMINI_API_KEY set"),
        ("agy_cli", "Antigravity CLI", "low, medium, high, unset", "Not installed in VM"),
        ("antigravity_orchestrator_subagent", "Host invoke_subagent", "unset only", "Low/Medium/High unsupported; transcript unavailable in remote VM"),
        ("claude_code", "Claude Code CLI", "low, medium, high, unset", "Not installed; ANTHROPIC_API_KEY unset"),
        ("codex_cli", "OpenAI Codex CLI", "low, medium, high, unset", "Not installed; OPENAI_API_KEY unset"),
        ("gemini_cli", "Gemini CLI", "low, medium, high, unset", "Not installed; GEMINI_API_KEY unset"),
    ]
    tasks = ["task_bugfix_partial_refund", "task_feature_aging_report", "task_refactor_reporting_pipeline"]
    levels = ["low", "medium", "high", "unset"]
    rows: list[list[Any]] = []
    for agent_name, mechanism, supported, status_note in agents:
        for level in levels:
            cell_note = status_note
            if agent_name == "antigravity_orchestrator_subagent" and level in {"low", "medium", "high"}:
                cell_note = "UNSUPPORTED: invoke_subagent exposes no reasoning-effort override"
            for task_id in tasks:
                rows.append([
                    agent_name,
                    mechanism,
                    level,
                    task_id,
                    3,
                    "comp432-engineering-standard@1.0.0",
                    "auto_approve_in_scope",
                    "pending_pilot_review" if ("Blocked" in cell_note or level in supported) else "unsupported",
                    cell_note,
                ])
    return rows


def run_neon_pilot(
    repo_root: Path,
    runtime_dir: Path,
    output_dir: Path,
    model: str = DEFAULT_NEON_MODEL,
    timeout_seconds: int = 300,
) -> dict[str, Any]:
    """Run pre-run verification and execute W1->W2->W3 sequentially if Neon backend is keyed."""
    controls = load_study_controls(repo_root)
    task = next(t for t in controls["catalog"]["tasks"] if t["task_id"] == NEON_PILOT_TASK_ID)
    prompt_text = (repo_root / task["prompt_path"]).read_text(encoding="utf-8")
    fixture_lock = controls["fixture_lock"]
    skill_manifest = controls["skill_manifest"]
    val_module = repo_root / task["validation_module"]
    bare_repo = runtime_dir / "baseline" / f"{fixture_lock['fixture_name']}.git"

    verification = verify_neon_runtime(repo_root, runtime_dir, model=model)
    ready = bool(verification["observed_settings"]["ready_for_live_neon_pilot"])
    adapter = AntigravitySDKAdapter()

    trial_records: list[NeonPilotTrialRecord] = []
    all_events: list[dict[str, Any]] = []

    for worker_id, reasoning_effort, run_order in PILOT_WORKERS:
        trial_id = f"neon-pilot-{worker_id}-{reasoning_effort}-bug_fixing-r1-a1"
        raw_log_dir = runtime_dir / "raw_logs" / trial_id
        if not ready:
            blocked_reason = str(verification["observed_settings"]["blocked_reason"])
            trial_records.append(
                NeonPilotTrialRecord(
                    trial_id=trial_id,
                    worker_id=worker_id,
                    run_order=run_order,
                    agent_id="antigravity_sdk",
                    orchestrator_version=str(verification["orchestrator"]["version"]),
                    requested_model=model,
                    observed_model=NA,
                    model_revision=NA,
                    requested_reasoning_effort=reasoning_effort,
                    effective_reasoning_effort=NA,
                    trial_status="blocked",
                    unsupported_or_blocked_reason=blocked_reason,
                    original_trial_id=NA,
                    retry_attempt=0,
                    task_id=NEON_PILOT_TASK_ID,
                    prompt_sha256=task["prompt_sha256"],
                    baseline_commit=fixture_lock["fixture_commit"],
                    project_instructions_hash=fixture_lock["project_instructions_agents_sha256"],
                    skill_name=skill_manifest["name"],
                    skill_version=skill_manifest["version"],
                    skill_sha256=skill_manifest["sha256"],
                    skill_available="yes" if verification["controls_verified"]["shared_skill_available_and_identical"] else "no",
                    skill_loading_verified=NA,
                    skill_invocation_observed=NA,
                    skill_loading_status="not_run_blocked",
                    requested_approval_policy=APPROVAL_POLICY_LABEL,
                    effective_approval_policy=NA,
                    sandbox_verified=NA,
                    started_at_utc=NA,
                    completed_at_utc=NA,
                    execution_duration_seconds=NA,
                    input_tokens=NA,
                    output_tokens=NA,
                    cached_tokens=NA,
                    reasoning_tokens=NA,
                    total_tokens=NA,
                    tool_call_count=NA,
                    approval_requests=NA,
                    approvals=NA,
                    denials=NA,
                    sandbox_blocks=NA,
                    clarification_count=NA,
                    worker_delivered_change=NA,
                    task_completed=NA,
                    regression_tests_passed=NA,
                    regression_tests_total=NA,
                    heldout_tests_passed=NA,
                    heldout_tests_total=NA,
                    task_correct=NA,
                    diff_summary=NA,
                    final_git_status=NA,
                    final_decision_summary=NA,
                    comprehension_summary=NA,
                    thinking_log_ref=NA,
                    chat_log_ref=NA,
                    decision_trace_ref=NA,
                    validation_record_ref=NA,
                    raw_log_bundle_sha256=NA,
                )
            )
            continue

        # Live sequential execution path (fresh clone per worker).
        raw_log_dir.mkdir(parents=True, exist_ok=True)
        workspace_repo = runtime_dir / "workspaces" / trial_id / "repo"
        clone_clean_workspace(bare_repo, workspace_repo, fixture_lock["fixture_commit"])

        started_at = utc_now_iso()
        res = adapter.run_neon_trial_detailed(
            trial_id=trial_id,
            worker_id=worker_id,
            workspace_path=workspace_repo,
            prompt_text=prompt_text,
            reasoning_effort=reasoning_effort,
            raw_log_dir=raw_log_dir,
            model=model,
            timeout_seconds=timeout_seconds,
        )
        completed_at = utc_now_iso()

        git_state = capture_git_state(workspace_repo, raw_log_dir=raw_log_dir)
        checks = run_unittest_checks(workspace_repo, val_module)
        (raw_log_dir / "baseline_tests.log").write_text(checks["baseline_output"], encoding="utf-8")
        (raw_log_dir / "validation_tests.log").write_text(checks["validation_output"], encoding="utf-8")

        validation_record = {
            "trial_id": trial_id,
            "worker_id": worker_id,
            "baseline_command": "python3 -m unittest discover -s tests -v",
            "baseline_tests_passed": checks["baseline_tests_passed"],
            "baseline_tests_run": checks["baseline_tests_run"],
            "baseline_tests_failed": checks["baseline_tests_failed"],
            "heldout_command": "python3 -m unittest _comp432_heldout_validation -v",
            "heldout_tests_passed": checks["validation_tests_passed"],
            "heldout_tests_run": checks["validation_tests_run"],
            "heldout_tests_failed": checks["validation_tests_failed"],
            "git_state": git_state,
        }
        (raw_log_dir / "validation_record.json").write_text(json.dumps(validation_record, indent=2) + "\n", encoding="utf-8")

        diff_summary = (
            f"{git_state['git_files_changed']} files (+{git_state['git_insertions']}/-{git_state['git_deletions']})"
            if git_state["git_diff_present"]
            else "no_changes"
        )
        chat_logger = res.get("chat_logger")
        trace = {}
        if chat_logger is not None:
            trace = chat_logger.write_decision_trace(
                changed_files=git_state["changed_files"],
                diff_summary=diff_summary,
                final_assistant_response=res.get("final_response", ""),
                validation_results=checks,
                approval_events=res.get("raw_events", []),
            )

        reg_total = int(checks["baseline_tests_run"])
        reg_passed = max(0, reg_total - int(checks["baseline_tests_failed"]))
        ho_total = int(checks["validation_tests_run"])
        ho_passed = max(0, ho_total - int(checks["validation_tests_failed"]))
        delivered = bool(git_state["git_diff_present"])
        task_correct = bool(checks["baseline_tests_passed"] and checks["validation_tests_passed"])
        counts = res.get("approval_counts", {})
        usage = res.get("usage", {})
        bundle_sha = sha256_directory(raw_log_dir, ignore_names={".git", "__pycache__", "trial_record.json"})

        comp = trace.get("comprehension_assessment", {})
        comp_str = f"passed={len(comp.get('understood_items', []))}, missed={len(comp.get('missed_or_failed_items', []))}"
        status = "blocked" if res.get("blocked") else ("completed" if res.get("succeeded") else "failed")

        trial_records.append(
            NeonPilotTrialRecord(
                trial_id=trial_id,
                worker_id=worker_id,
                run_order=run_order,
                agent_id="antigravity_sdk",
                orchestrator_version=str(verification["orchestrator"]["version"]),
                requested_model=model,
                observed_model=str(res.get("effective_model", NA)),
                model_revision=NA,
                requested_reasoning_effort=reasoning_effort,
                effective_reasoning_effort=NA,
                trial_status=status,
                unsupported_or_blocked_reason=str(res.get("reason", NA)),
                original_trial_id=NA,
                retry_attempt=0,
                task_id=NEON_PILOT_TASK_ID,
                prompt_sha256=task["prompt_sha256"],
                baseline_commit=fixture_lock["fixture_commit"],
                project_instructions_hash=fixture_lock["project_instructions_agents_sha256"],
                skill_name=skill_manifest["name"],
                skill_version=skill_manifest["version"],
                skill_sha256=skill_manifest["sha256"],
                skill_available="yes",
                skill_loading_verified=str(bool(res.get("skill_loading_verified"))).lower(),
                skill_invocation_observed=str(bool(res.get("skill_invocation_observed"))).lower(),
                skill_loading_status="verified_loaded" if res.get("skill_loading_verified") else "exposed_not_activated",
                requested_approval_policy=APPROVAL_POLICY_LABEL,
                effective_approval_policy="workspace_only + confirm_run_command(scripted_always_approve_in_scope)",
                sandbox_verified=str(res.get("sandbox_available", NA)),
                started_at_utc=started_at,
                completed_at_utc=completed_at,
                execution_duration_seconds=res.get("execution_time_seconds", NA),
                input_tokens=usage.get("input_tokens", NA),
                output_tokens=usage.get("output_tokens", NA),
                cached_tokens=usage.get("cached_tokens", NA),
                reasoning_tokens=usage.get("reasoning_tokens", NA),
                total_tokens=usage.get("total_tokens", NA),
                tool_call_count=res.get("tool_call_count", NA),
                approval_requests=counts.get("approval_request_count", NA),
                approvals=counts.get("approval_approved_count", NA),
                denials=counts.get("approval_denied_count", NA),
                sandbox_blocks=counts.get("sandbox_block_count", NA),
                clarification_count=counts.get("clarification_count", NA),
                worker_delivered_change=delivered,
                task_completed=task_correct,
                regression_tests_passed=reg_passed,
                regression_tests_total=reg_total,
                heldout_tests_passed=ho_passed,
                heldout_tests_total=ho_total,
                task_correct=task_correct,
                diff_summary=diff_summary,
                final_git_status=str(git_state["resulting_repo_state"]),
                final_decision_summary=str(trace.get("final_decision", {}).get("final_response_summary", NA))[:400],
                comprehension_summary=comp_str,
                thinking_log_ref=f"external://raw_logs/{trial_id}/thinking_log.jsonl",
                chat_log_ref=f"external://raw_logs/{trial_id}/chat_log.jsonl",
                decision_trace_ref=f"external://raw_logs/{trial_id}/decision_trace.json",
                validation_record_ref=f"external://raw_logs/{trial_id}/validation_record.json",
                raw_log_bundle_sha256=bundle_sha,
            )
        )
        all_events.extend(res.get("events", []))

    output_dir.mkdir(parents=True, exist_ok=True)
    trial_dicts = [t.to_dict() for t in trial_records]
    trial_headers = NeonPilotTrialRecord.field_names()
    event_headers = ApprovalClarificationEvent.field_names()

    ver_path = write_json(output_dir / "neon_pilot_runtime_verification.json", verification)
    trials_json = write_json(output_dir / "neon_pilot_trials.json", trial_dicts)
    trials_csv = write_csv(output_dir / "neon_pilot_trials.csv", trial_dicts, trial_headers)
    events_json = write_json(output_dir / "neon_pilot_events.json", all_events)
    events_csv = write_csv(output_dir / "neon_pilot_events.csv", all_events, event_headers)

    ver_rows: list[list[Any]] = []
    for section, data in verification.items():
        if isinstance(data, dict):
            for k, v in data.items():
                ver_rows.append([section, k, str(v)])
        else:
            ver_rows.append(["meta", section, str(data)])

    xlsx_path = write_xlsx_workbook(
        output_dir / "comp432_neon_pilot_dataset.xlsx",
        [
            SheetSpec("Runtime_Verification", ["section", "key", "value"], ver_rows),
            SheetSpec("Trial_Comparison", trial_headers, [[d.get(h, NA) for h in trial_headers] for d in trial_dicts]),
            SheetSpec("Approval_Clarification_Events", event_headers, [[e.get(h, NA) for h in event_headers] for e in all_events]),
            SheetSpec(
                "Planned_Expansion_Matrix",
                ["agent", "mechanism", "reasoning_effort", "task_id", "repeats", "skill", "approval_policy", "status", "notes"],
                _build_expansion_matrix_rows(),
            ),
        ],
    )

    return {
        "ready_for_live_neon_pilot": ready,
        "workers_run": sum(1 for t in trial_records if t.trial_status in {"completed", "failed"}),
        "workers_passed": sum(1 for t in trial_records if t.task_correct is True),
        "workers_blocked": sum(1 for t in trial_records if t.trial_status == "blocked"),
        "events_recorded": len(all_events),
        "artifacts": {
            "runtime_verification_json": str(ver_path),
            "trials_json": str(trials_json),
            "trials_csv": str(trials_csv),
            "events_json": str(events_json),
            "events_csv": str(events_csv),
            "xlsx_workbook": str(xlsx_path),
        },
    }
