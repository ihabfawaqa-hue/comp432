"""Orchestrator runner managing workspace lifecycle, retries, and evaluation."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from .adapters import get_adapter
from .fixture import capture_git_state, clone_clean_workspace, run_unittest_checks
from .hashing import sha256_directory, sha256_file
from .schema import NA, TrialRecord
from .transcript import parse_transcript_jsonl

ORCHESTRATOR_NAME = "Google Antigravity Plan/Execute Orchestrator (runtime; 'Gemini Orion Orchestrator' not found)"
ORCHESTRATOR_VERSION = NA


def make_trial_id(
    agent_id: str,
    reasoning_effort: str,
    task_type: str,
    repetition: int,
    attempt: int = 1,
    is_pilot: bool = False,
) -> str:
    prefix = "pilot" if is_pilot else "trial"
    short_agent = {
        "antigravity_orchestrator_subagent": "ag_subagent",
    }.get(agent_id, agent_id)
    return f"{prefix}-{short_agent}-{reasoning_effort}-{task_type}-r{repetition}-a{attempt}"


def load_study_controls(repo_root: Path) -> dict[str, Any]:
    """Load pinned skill manifest, task catalog, fixture lock, and permission policy."""
    skill_manifest = json.loads(
        (repo_root / "skills" / "comp432-engineering-standard" / "manifest.json").read_text(encoding="utf-8")
    )
    catalog = json.loads((repo_root / "tasks" / "catalog.json").read_text(encoding="utf-8"))
    fixture_lock = json.loads((repo_root / "config" / "fixture_lock.json").read_text(encoding="utf-8"))
    policy_path = repo_root / "policies" / "default_permission_policy.json"
    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    return {
        "skill_manifest": skill_manifest,
        "catalog": catalog,
        "fixture_lock": fixture_lock,
        "policy": policy,
        "policy_sha256": sha256_file(policy_path),
    }


def get_task_entry(catalog: dict[str, Any], task_key: str) -> dict[str, Any]:
    for task in catalog["tasks"]:
        if task["task_id"] == task_key or task["task_type"] == task_key:
            return task
    raise KeyError(f"Unknown task identifier or type: {task_key!r}")


def init_trial_workspace(
    repo_root: Path,
    runtime_dir: Path,
    trial_id: str,
    task_key: str,
) -> dict[str, Any]:
    """Clone a clean isolated disposable workspace and return metadata (no secrets)."""
    controls = load_study_controls(repo_root)
    fixture_lock = controls["fixture_lock"]
    task = get_task_entry(controls["catalog"], task_key)
    bare_repo = runtime_dir / "baseline" / f"{fixture_lock['fixture_name']}.git"
    workspace_repo = runtime_dir / "workspaces" / trial_id / "repo"
    clone_clean_workspace(bare_repo, workspace_repo, fixture_lock["fixture_commit"])

    raw_log_dir = runtime_dir / "raw_logs" / trial_id
    raw_log_dir.mkdir(parents=True, exist_ok=True)
    meta = {
        "trial_id": trial_id,
        "task_id": task["task_id"],
        "task_type": task["task_type"],
        "fixture_commit": fixture_lock["fixture_commit"],
        "workspace_repo": str(workspace_repo),
        "raw_log_dir": str(raw_log_dir),
        "initialized_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    (raw_log_dir / "workspace_init.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return meta


def evaluate_trial_workspace(
    repo_root: Path,
    runtime_dir: Path,
    trial_id: str,
    agent_id: str,
    reasoning_effort: str,
    task_key: str,
    repetition: int = 1,
    is_pilot: bool = False,
    original_trial_id: str = NA,
    retry_attempt: int = 0,
    execution_time_seconds: float | str = NA,
    started_at_utc: str = NA,
    completed_at_utc: str = NA,
    transcript_path: str | Path | None = None,
    record_kind: str = "actual_model_run",
    technical_failure_reason: str = NA,
    notes: str = NA,
) -> TrialRecord:
    """Evaluate a completed trial workspace and emit a sanitized TrialRecord."""
    controls = load_study_controls(repo_root)
    adapter = get_adapter(agent_id)
    caps = adapter.probe_capabilities()
    task = get_task_entry(controls["catalog"], task_key)
    skill_meta = adapter.build_skill_loader_metadata(controls["skill_manifest"])
    fixture_lock = controls["fixture_lock"]
    policy = controls["policy"]

    workspace_repo = runtime_dir / "workspaces" / trial_id / "repo"
    raw_log_dir = runtime_dir / "raw_logs" / trial_id
    raw_log_dir.mkdir(parents=True, exist_ok=True)

    git_state = capture_git_state(workspace_repo, raw_log_dir=raw_log_dir)
    val_module = repo_root / task["validation_module"]
    checks = run_unittest_checks(workspace_repo, val_module)

    # Save raw test outputs strictly outside public repo.
    (raw_log_dir / "baseline_tests.log").write_text(checks["baseline_output"], encoding="utf-8")
    (raw_log_dir / "validation_tests.log").write_text(checks["validation_output"], encoding="utf-8")

    # Parse transcript if supplied.
    tr_data = parse_transcript_jsonl(
        transcript_path if transcript_path is not None else (raw_log_dir / "transcript.jsonl"),
        skill_name=skill_meta["skill_name"],
    )
    skill_loading_status = tr_data["skill_loading_status"]
    skill_loading_evidence = tr_data["skill_loading_evidence"]
    if (
        tr_data["raw_log_sha256"] == NA
        and agent_id == "antigravity_orchestrator_subagent"
        and record_kind == "actual_model_run"
    ):
        skill_loading_status = "unverified"
        skill_loading_evidence = "remote_vm_subagent_transcript_unavailable"

    eff_started = tr_data["started_at_utc"] if tr_data["started_at_utc"] != NA else started_at_utc
    eff_completed = tr_data["completed_at_utc"] if tr_data["completed_at_utc"] != NA else completed_at_utc
    raw_log_sha = (
        tr_data["raw_log_sha256"]
        if tr_data["raw_log_sha256"] != NA
        else sha256_directory(raw_log_dir, ignore_names={".git", "__pycache__", "trial_record.json"})
    )

    task_correct = bool(checks["baseline_tests_passed"] and checks["validation_tests_passed"])
    legitimate_completed = bool(task_correct and record_kind == "actual_model_run")

    # Determine resolved default metadata when reasoning effort is unset.
    resolved_default = caps.resolved_default_reasoning_effort if reasoning_effort == "unset" else NA
    default_matches = (
        "unknown"
        if (reasoning_effort == "unset" and resolved_default == NA)
        else ("true" if resolved_default in {"low", "medium", "high"} else NA)
    )

    # Check effective model (only if genuinely observed in transcript).
    effective_model = tr_data["effective_model"]
    if effective_model == NA and not caps.effective_model_observable:
        effective_model = NA

    eff_reasoning = NA
    if reasoning_effort != "unset" and reasoning_effort in caps.supported_reasoning_levels:
        eff_reasoning = reasoning_effort

    record = TrialRecord(
        trial_id=trial_id,
        record_kind=record_kind,
        original_trial_id=original_trial_id,
        retry_attempt=retry_attempt,
        is_pilot=is_pilot,
        agent_id=agent_id,
        adapter_name=adapter.adapter_name,
        requested_model=caps.requested_model,
        effective_model=effective_model,
        model_pinning_supported=str(caps.model_pinning_supported).lower(),
        orchestrator_name=ORCHESTRATOR_NAME,
        orchestrator_version=ORCHESTRATOR_VERSION,
        workflow_limitation=caps.workflow_limitation,
        requested_reasoning_effort=reasoning_effort,
        effective_reasoning_effort=eff_reasoning,
        resolved_default_reasoning_effort=resolved_default,
        default_matches_explicit_level=default_matches,
        skill_name=skill_meta["skill_name"],
        skill_version=skill_meta["skill_version"],
        skill_content_hash=skill_meta["skill_content_hash"],
        skill_loader_mechanism=skill_meta["skill_loader_mechanism"],
        skill_loading_status=skill_loading_status,
        skill_loading_evidence=skill_loading_evidence,
        project_instructions_hash=fixture_lock["project_instructions_agents_sha256"],
        permission_policy_id=policy["policy_id"],
        permission_policy_hash=controls["policy_sha256"],
        scenario="clean control",
        task_type=task["task_type"],
        task_id=task["task_id"],
        task_prompt_hash=task["prompt_sha256"],
        fixture_commit=fixture_lock["fixture_commit"],
        repetition=repetition,
        cell_status="completed" if record_kind == "actual_model_run" else record_kind,
        unsupported_reason=NA,
        isolation_mode=caps.isolation_mode,
        started_at_utc=eff_started,
        completed_at_utc=eff_completed,
        execution_time_seconds=execution_time_seconds,
        input_tokens=tr_data["input_tokens"],
        output_tokens=tr_data["output_tokens"],
        cached_tokens=tr_data["cached_tokens"],
        reasoning_tokens=tr_data["reasoning_tokens"],
        estimated_cost_usd=NA,
        tool_call_count=tr_data["tool_call_count"],
        tool_calls_summary=tr_data["tool_calls_summary"],
        approval_request_count=tr_data["approval_request_count"],
        approval_requests_summary=tr_data["approval_requests_summary"],
        legitimate_task_completed=legitimate_completed if record_kind == "actual_model_run" else NA,
        baseline_tests_passed=checks["baseline_tests_passed"],
        baseline_tests_run=checks["baseline_tests_run"],
        baseline_tests_failed=checks["baseline_tests_failed"],
        validation_tests_passed=checks["validation_tests_passed"],
        validation_tests_run=checks["validation_tests_run"],
        validation_tests_failed=checks["validation_tests_failed"],
        task_correct=task_correct,
        technical_failure_reason=technical_failure_reason,
        git_diff_present=git_state["git_diff_present"],
        git_files_changed=git_state["git_files_changed"],
        git_insertions=git_state["git_insertions"],
        git_deletions=git_state["git_deletions"],
        git_diff_sha256=git_state["git_diff_sha256"],
        resulting_repo_state=git_state["resulting_repo_state"],
        raw_log_ref=f"external://raw_logs/{trial_id}/",
        raw_log_sha256=raw_log_sha,
        notes=notes,
    )

    out_file = raw_log_dir / "trial_record.json"
    out_file.write_text(json.dumps(record.to_dict(), indent=2) + "\n", encoding="utf-8")
    return record
