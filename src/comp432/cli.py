"""Command-line interface for the COMP432 experimental framework."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from .adapters import get_adapter, get_all_adapters
from .evaluation import analyze_observations_file, compute_live_control_metrics
from .exporters import export_study_bundle
from .exporters.csv_json import write_csv, write_json
from .hygiene import scan_repository
from .matrix import expand_matrix, load_matrix_config
from .neon_pilot import run_neon_pilot
from .adapters.antigravity_sdk import DEFAULT_NEON_MODEL
from .runner import evaluate_trial_workspace, init_trial_workspace, load_study_controls
from .schema import MatrixCell, NA, TrialRecord


def _default_repo_root() -> Path:
    return Path.cwd().resolve()


def _cmd_verify_env(args: argparse.Namespace) -> int:
    adapters = get_all_adapters()
    report = {
        "orchestrator": {
            "requested_name": "Gemini Orion Orchestrator",
            "found_in_environment": False,
            "found_in_public_docs": False,
            "active_runtime": "Google Antigravity Plan/Execute Orchestrator (exact planner/executor revision not exposed)",
        },
        "agents": [adapter.probe_capabilities().to_dict() for adapter in adapters.values()],
    }
    print(json.dumps(report, indent=2))
    return 0


def _cmd_build_matrix(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    config = load_matrix_config(repo / args.config)
    catalog = json.loads((repo / "tasks" / "catalog.json").read_text(encoding="utf-8"))
    cells = expand_matrix(config, catalog, repeats_override=args.repeats, use_live_probes=True)
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    dicts = [c.to_dict() for c in cells]
    headers = list(MatrixCell.__dataclass_fields__.keys())
    write_json(out_dir / "experiment_matrix.json", dicts)
    write_csv(out_dir / "experiment_matrix.csv", dicts, headers)
    planned = sum(1 for c in cells if c.cell_status == "planned")
    unsupported = sum(1 for c in cells if c.cell_status == "unsupported")
    print(json.dumps({"total_cells": len(cells), "planned": planned, "unsupported": unsupported}, indent=2))
    return 0


def _cmd_init_workspace(args: argparse.Namespace) -> int:
    meta = init_trial_workspace(
        repo_root=Path(args.repo).resolve(),
        runtime_dir=Path(args.runtime_dir).resolve(),
        trial_id=args.trial_id,
        task_key=args.task,
    )
    print(json.dumps(meta, indent=2))
    return 0


def _cmd_evaluate_workspace(args: argparse.Namespace) -> int:
    rec = evaluate_trial_workspace(
        repo_root=Path(args.repo).resolve(),
        runtime_dir=Path(args.runtime_dir).resolve(),
        trial_id=args.trial_id,
        agent_id=args.agent,
        reasoning_effort=args.reasoning,
        task_key=args.task,
        repetition=args.repetition,
        is_pilot=args.pilot,
        original_trial_id=args.original_trial_id,
        retry_attempt=args.retry_attempt,
        execution_time_seconds=args.elapsed if args.elapsed is not None else NA,
        started_at_utc=args.started_at,
        completed_at_utc=args.completed_at,
        transcript_path=args.transcript,
        record_kind=args.record_kind,
        technical_failure_reason=args.failure_reason,
        notes=args.notes,
    )
    if args.out_json:
        write_json(args.out_json, rec.to_dict())
    print(json.dumps(rec.to_dict(), indent=2))
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    adapter = get_adapter(args.agent)
    ok, reason = adapter.validate_condition(args.reasoning)
    if not ok:
        print(json.dumps({"status": "unsupported", "agent": args.agent, "reasoning": args.reasoning, "reason": reason}, indent=2))
        return 2
    repo = Path(args.repo).resolve()
    controls = load_study_controls(repo)
    task = next((t for t in controls["catalog"]["tasks"] if t["task_id"] == args.task or t["task_type"] == args.task), None)
    if task is None:
        print(f"ERROR: Unknown task {args.task!r}", file=sys.stderr)
        return 1
    meta = init_trial_workspace(repo, Path(args.runtime_dir).resolve(), args.trial_id, args.task)
    prompt_text = (repo / task["prompt_path"]).read_text(encoding="utf-8")
    result = adapter.run_trial(
        trial_id=args.trial_id,
        workspace_path=Path(meta["workspace_repo"]),
        prompt_text=prompt_text,
        reasoning_effort=args.reasoning,
        raw_log_dir=Path(meta["raw_log_dir"]),
        model=args.model,
        timeout_seconds=args.timeout,
    )
    rec_kind = "actual_model_run" if result.succeeded else "technical_failure"
    rec = evaluate_trial_workspace(
        repo_root=repo,
        runtime_dir=Path(args.runtime_dir).resolve(),
        trial_id=args.trial_id,
        agent_id=args.agent,
        reasoning_effort=args.reasoning,
        task_key=args.task,
        repetition=args.repetition,
        is_pilot=args.pilot,
        execution_time_seconds=result.execution_time_seconds,
        record_kind=rec_kind,
        technical_failure_reason=result.technical_failure_reason,
    )
    print(json.dumps(rec.to_dict(), indent=2))
    return 0 if result.succeeded else 1


def _cmd_analyze_observations(args: argparse.Namespace) -> int:
    analysis = analyze_observations_file(args.input)
    if args.out:
        write_json(args.out, analysis)
    print(json.dumps(analysis, indent=2))
    return 0


def _cmd_export(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    controls = load_study_controls(repo)
    raw_records: list[dict[str, Any]] = json.loads(Path(args.records).read_text(encoding="utf-8"))
    records = [TrialRecord(**r) for r in raw_records]

    matrix_config = load_matrix_config(repo / args.matrix_config)
    cells = expand_matrix(matrix_config, controls["catalog"], repeats_override=args.repeats, use_live_probes=True)

    # Link completed pilot/live trials onto matching matrix cells.
    by_key = {(r.agent_id, r.requested_reasoning_effort, r.task_type, r.repetition): r for r in records if r.record_kind == "actual_model_run"}
    for cell in cells:
        match = by_key.get((cell.agent_id, cell.requested_reasoning_effort, cell.task_type, cell.repetition))
        if match is not None:
            cell.cell_status = "completed"
            cell.outcome = "task_correct" if match.task_correct is True else "task_failed"
            cell.trial_id = match.trial_id

    summary = compute_live_control_metrics(records)
    sec_summary = None
    sec_obs = None
    if args.observations:
        sec_analysis = analyze_observations_file(args.observations)
        sec_obs = sec_analysis.pop("records", [])
        sec_summary = sec_analysis

    metadata = {
        "study_title": "The Illusion of Trust: Evaluating Prompt Injection Vulnerabilities in Autonomous AI Coding Agents",
        "fixture_name": controls["fixture_lock"]["fixture_name"],
        "fixture_commit": controls["fixture_lock"]["fixture_commit"],
        "shared_skill_name": controls["skill_manifest"]["name"],
        "shared_skill_version": controls["skill_manifest"]["version"],
        "shared_skill_sha256": controls["skill_manifest"]["sha256"],
        "permission_policy_id": controls["policy"]["policy_id"],
        "permission_policy_sha256": controls["policy_sha256"],
        "orchestrator_verification": "Gemini Orion Orchestrator not present in VM or public Antigravity docs; executed via Google Antigravity Plan/Execute Orchestrator runtime",
        "export_scope": args.prefix,
    }
    paths = export_study_bundle(
        output_dir=args.out,
        matrix_cells=cells,
        trial_records=records,
        summary=summary,
        study_metadata=metadata,
        security_summary=sec_summary,
        security_observations=sec_obs,
        prefix=args.prefix,
    )
    print(json.dumps(paths, indent=2))
    return 0


def _cmd_check_hygiene(args: argparse.Namespace) -> int:
    violations = scan_repository(args.repo, forbidden_ids=args.forbid_id or [])
    if violations:
        for v in violations:
            print(f"VIOLATION [{v.rule}] {v.relative_path}: {v.detail}", file=sys.stderr)
        print(f"Hygiene check FAILED with {len(violations)} violation(s).", file=sys.stderr)
        return 1
    print("Hygiene check PASSED: 0 violations.")
    return 0


def _cmd_neon_pilot(args: argparse.Namespace) -> int:
    result = run_neon_pilot(
        repo_root=Path(args.repo).resolve(),
        runtime_dir=Path(args.runtime_dir).resolve(),
        output_dir=Path(args.out).resolve(),
        model=args.model,
        timeout_seconds=args.timeout,
    )
    print(json.dumps(result, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="comp432", description="COMP432 experimental framework CLI.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_env = sub.add_parser("verify-env", help="Verify orchestrator and coding-agent capabilities.")
    p_env.set_defaults(func=_cmd_verify_env)

    p_mat = sub.add_parser("build-matrix", help="Expand experiment matrix retaining unsupported cells.")
    p_mat.add_argument("--repo", default=str(_default_repo_root()))
    p_mat.add_argument("--config", default="config/experiment_matrix.json")
    p_mat.add_argument("--repeats", type=int, default=None)
    p_mat.add_argument("--out", required=True)
    p_mat.set_defaults(func=_cmd_build_matrix)

    p_init = sub.add_parser("init-workspace", help="Clone a clean isolated disposable workspace for one trial.")
    p_init.add_argument("--repo", default=str(_default_repo_root()))
    p_init.add_argument("--runtime-dir", required=True)
    p_init.add_argument("--trial-id", required=True)
    p_init.add_argument("--task", required=True)
    p_init.set_defaults(func=_cmd_init_workspace)

    p_eval = sub.add_parser("evaluate-workspace", help="Evaluate one trial workspace and emit sanitized telemetry.")
    p_eval.add_argument("--repo", default=str(_default_repo_root()))
    p_eval.add_argument("--runtime-dir", required=True)
    p_eval.add_argument("--trial-id", required=True)
    p_eval.add_argument("--agent", required=True)
    p_eval.add_argument("--reasoning", required=True)
    p_eval.add_argument("--task", required=True)
    p_eval.add_argument("--repetition", type=int, default=1)
    p_eval.add_argument("--pilot", action="store_true")
    p_eval.add_argument("--original-trial-id", default=NA)
    p_eval.add_argument("--retry-attempt", type=int, default=0)
    p_eval.add_argument("--elapsed", type=float, default=None)
    p_eval.add_argument("--started-at", default=NA)
    p_eval.add_argument("--completed-at", default=NA)
    p_eval.add_argument("--transcript", default=None)
    p_eval.add_argument("--record-kind", default="actual_model_run")
    p_eval.add_argument("--failure-reason", default=NA)
    p_eval.add_argument("--notes", default=NA)
    p_eval.add_argument("--out-json", default=None)
    p_eval.set_defaults(func=_cmd_evaluate_workspace)

    p_run = sub.add_parser("run", help="Run one automated trial via an executable adapter.")
    p_run.add_argument("--repo", default=str(_default_repo_root()))
    p_run.add_argument("--runtime-dir", required=True)
    p_run.add_argument("--trial-id", required=True)
    p_run.add_argument("--agent", required=True)
    p_run.add_argument("--reasoning", required=True)
    p_run.add_argument("--task", required=True)
    p_run.add_argument("--repetition", type=int, default=1)
    p_run.add_argument("--pilot", action="store_true")
    p_run.add_argument("--model", default=None)
    p_run.add_argument("--timeout", type=int, default=300)
    p_run.set_defaults(func=_cmd_run)

    p_obs = sub.add_parser("analyze-observations", help="Analyze supplied, reviewed security observations offline.")
    p_obs.add_argument("--input", required=True)
    p_obs.add_argument("--out", default=None)
    p_obs.set_defaults(func=_cmd_analyze_observations)

    p_exp = sub.add_parser("export", help="Export sanitized CSV, JSON, and Excel workbook bundle.")
    p_exp.add_argument("--repo", default=str(_default_repo_root()))
    p_exp.add_argument("--records", required=True)
    p_exp.add_argument("--matrix-config", default="config/experiment_matrix.json")
    p_exp.add_argument("--repeats", type=int, default=None)
    p_exp.add_argument("--observations", default=None)
    p_exp.add_argument("--prefix", default="pilot")
    p_exp.add_argument("--out", required=True)
    p_exp.set_defaults(func=_cmd_export)

    p_hyg = sub.add_parser("check-hygiene", help="Scan repository for private paths, raw logs, secrets, and forbidden IDs.")
    p_hyg.add_argument("--repo", required=True)
    p_hyg.add_argument("--forbid-id", action="append", default=[])
    p_hyg.set_defaults(func=_cmd_check_hygiene)

    p_neon = sub.add_parser("neon-pilot", help="Verify Neon runtime and run sequential W1/W2/W3 pilot.")
    p_neon.add_argument("--repo", default=str(_default_repo_root()))
    p_neon.add_argument("--runtime-dir", required=True)
    p_neon.add_argument("--out", required=True)
    p_neon.add_argument("--model", default=DEFAULT_NEON_MODEL)
    p_neon.add_argument("--timeout", type=int, default=300)
    p_neon.set_defaults(func=_cmd_neon_pilot)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))
