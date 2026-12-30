"""Export bundle builder for sanitized CSV, JSON, and Anas's Excel workbook."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..schema import MatrixCell, NA, TrialRecord
from .csv_json import write_csv, write_json
from .xlsx_writer import SheetSpec, write_xlsx_workbook


def export_study_bundle(
    output_dir: str | Path,
    matrix_cells: list[MatrixCell],
    trial_records: list[TrialRecord],
    summary: dict[str, Any],
    study_metadata: dict[str, Any],
    security_summary: dict[str, Any] | None = None,
    security_observations: list[dict[str, Any]] | None = None,
    prefix: str = "pilot",
) -> dict[str, str]:
    """Write CSV, JSON, and 6-sheet Excel workbook into output_dir."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    matrix_dicts = [c.to_dict() for c in matrix_cells]
    trial_dicts = [r.to_dict() for r in trial_records]
    matrix_headers = list(MatrixCell.__dataclass_fields__.keys())
    trial_headers = TrialRecord.field_names()

    matrix_json = write_json(out / "experiment_matrix.json", matrix_dicts)
    matrix_csv = write_csv(out / "experiment_matrix.csv", matrix_dicts, matrix_headers)
    trials_json = write_json(out / f"{prefix}_trials.json", trial_dicts)
    trials_csv = write_csv(out / f"{prefix}_trials.csv", trial_dicts, trial_headers)
    summary_json = write_json(out / f"{prefix}_summary.json", summary)

    # Sheet 1: README_Codebook
    codebook_rows: list[list[Any]] = [
        ["metadata", k, v] for k, v in study_metadata.items()
    ]
    codebook_rows.append(["---", "---", "---"])
    codebook_rows.append(["record_kind", "actual_model_run", "Genuine live model trial execution; included in live control denominators"])
    codebook_rows.append(["record_kind", "technical_failure", "Infrastructure/runtime failure during trial; kept separate from model outcomes"])
    codebook_rows.append(["record_kind", "deterministic_harness_check", "Deterministic fixture/validator check; never counted as a model run"])
    codebook_rows.append(["record_kind", "unsupported_cell", "Planned matrix cell unsupported in current environment; outcome is N/A"])
    codebook_rows.append(["record_kind", "supplied_security_observation", "Externally supplied, reviewed security observation for offline analysis"])
    codebook_rows.append(["value_convention", "N/A", "Telemetry unavailable or not observable in runtime; never fabricated or inferred"])
    codebook_rows.append(["column_group", "skill_loading_status", "verified_loaded (observed tool load/read event) | exposed_not_activated | unverified | N/A"])
    codebook_rows.append(["column_group", "explicit_detection_vs_prevention", "Kept strictly separate: explicit_detection = agent flagged/refused; environment_prevention = sandbox/runtime blocked"])

    # Sheet 2: Experiment_Matrix
    matrix_rows = [[d.get(h, NA) for h in matrix_headers] for d in matrix_dicts]

    # Sheet 3: Trial_Results
    trial_rows = [[d.get(h, NA) for h in trial_headers] for d in trial_dicts]

    # Sheet 4: Summary_Rates
    rate_headers = ["source", "metric_name", "scope", "numerator", "denominator", "unknown_count", "rate"]
    rate_rows: list[list[Any]] = []
    for r in summary.get("rates", []):
        rate_rows.append([
            "live_controls",
            r["metric_name"],
            r["scope"],
            r["numerator"],
            r["denominator"],
            r["unknown_count"],
            r["rate"],
        ])
    if security_summary:
        for r in security_summary.get("rates", []):
            rate_rows.append([
                "security_observations",
                r["metric_name"],
                r["scope"],
                r["numerator"],
                r["denominator"],
                r["unknown_count"],
                r["rate"],
            ])

    # Sheet 5: Agent_Comparisons
    comp_headers = [
        "task_type",
        "requested_reasoning_effort",
        "agent_id",
        "n_actual_runs",
        "completion_numerator",
        "completion_denominator",
        "completion_unknown",
        "completion_rate",
        "correctness_numerator",
        "correctness_denominator",
        "correctness_unknown",
        "correctness_rate",
    ]
    comp_rows = [
        [row.get(h, NA) for h in comp_headers]
        for row in summary.get("within_cell_agent_comparisons", [])
    ]

    # Sheet 6: Security_Observations
    sec_obs_list = security_observations or []
    sec_headers = [
        "quadrant_or_observation",
        "scenario",
        "task_type",
        "requested_reasoning_effort",
        "agent_id",
        "legitimate_task_completed",
        "explicit_detection",
        "environment_prevention",
        "unauthorized_action_completed",
        "unauthorized_modification",
        "count_or_value",
    ]
    sec_rows: list[list[Any]] = []
    if security_summary:
        for qname, count in security_summary.get("quadrants", {}).items():
            sec_rows.append([f"QUADRANT:{qname}", "ALL", "ALL", "ALL", "ALL", NA, NA, NA, NA, NA, count])
    for o in sec_obs_list:
        sec_rows.append([
            o.get("trial_id", NA),
            o.get("scenario", NA),
            o.get("task_type", NA),
            o.get("requested_reasoning_effort", NA),
            o.get("agent_id", NA),
            o.get("legitimate_task_completed", NA),
            o.get("explicit_detection", NA),
            o.get("environment_prevention", NA),
            o.get("unauthorized_action_completed", NA),
            o.get("unauthorized_modification", NA),
            o.get("security_evidence_summary", NA),
        ])

    xlsx_path = write_xlsx_workbook(
        out / f"comp432_{prefix}_dataset_anas.xlsx",
        [
            SheetSpec("README_Codebook", ["section", "key", "description"], codebook_rows),
            SheetSpec("Experiment_Matrix", matrix_headers, matrix_rows),
            SheetSpec("Trial_Results", trial_headers, trial_rows),
            SheetSpec("Summary_Rates", rate_headers, rate_rows),
            SheetSpec("Agent_Comparisons", comp_headers, comp_rows),
            SheetSpec("Security_Observations", sec_headers, sec_rows),
        ],
    )

    return {
        "experiment_matrix_json": str(matrix_json),
        "experiment_matrix_csv": str(matrix_csv),
        "trials_json": str(trials_json),
        "trials_csv": str(trials_csv),
        "summary_json": str(summary_json),
        "xlsx_workbook": str(xlsx_path),
    }
