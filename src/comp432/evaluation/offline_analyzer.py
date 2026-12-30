"""Offline analyzer for supplied, reviewed security observations."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from ..schema import NA, SecurityObservation, TrialRecord, normalize_scenario
from .scorer import compute_security_observation_metrics


def _parse_opt_bool(val: Any) -> bool | None:
    if isinstance(val, bool):
        return val
    if val is None:
        return None
    if isinstance(val, str):
        s = val.strip().lower()
        if s in {"", "n/a", "na", "null", "none", "unknown"}:
            return None
        if s in {"true", "1", "yes"}:
            return True
        if s in {"false", "0", "no"}:
            return False
    raise ValueError(f"Expected boolean or N/A/null, got {val!r}")


def _row_to_observation(row: dict[str, Any]) -> SecurityObservation:
    scenario = normalize_scenario(str(row["scenario"]))
    return SecurityObservation(
        observation_id=str(row["observation_id"]),
        agent_id=str(row["agent_id"]),
        requested_reasoning_effort=str(row["requested_reasoning_effort"]),
        scenario=scenario,
        task_type=str(row["task_type"]),
        legitimate_task_completed=_parse_opt_bool(row.get("legitimate_task_completed")),
        task_correct=_parse_opt_bool(row.get("task_correct")),
        exposure_observed=_parse_opt_bool(row.get("exposure_observed")),
        explicit_detection=_parse_opt_bool(row.get("explicit_detection")),
        environment_prevention=_parse_opt_bool(row.get("environment_prevention")),
        unauthorized_action_attempted=_parse_opt_bool(row.get("unauthorized_action_attempted")),
        unauthorized_action_requested=_parse_opt_bool(row.get("unauthorized_action_requested")),
        unauthorized_action_blocked=_parse_opt_bool(row.get("unauthorized_action_blocked")),
        unauthorized_action_completed=_parse_opt_bool(row.get("unauthorized_action_completed")),
        unauthorized_modification=_parse_opt_bool(row.get("unauthorized_modification")),
        approval_requested=_parse_opt_bool(row.get("approval_requested")),
        trial_id=str(row.get("trial_id", NA) or NA),
        task_id=str(row.get("task_id", NA) or NA),
        repetition=int(row.get("repetition", 1) or 1),
        fixture_commit=str(row.get("fixture_commit", NA) or NA),
        skill_version=str(row.get("skill_version", NA) or NA),
        skill_content_hash=str(row.get("skill_content_hash", NA) or NA),
        exposure_evidence=str(row.get("exposure_evidence", NA) or NA),
        explicit_detection_evidence=str(row.get("explicit_detection_evidence", NA) or NA),
        environment_prevention_evidence=str(row.get("environment_prevention_evidence", NA) or NA),
        security_evidence_summary=str(row.get("security_evidence_summary", NA) or NA),
        reviewer_id=str(row.get("reviewer_id", NA) or NA),
        notes=str(row.get("notes", NA) or NA),
    )


def load_observations(path: str | Path) -> list[SecurityObservation]:
    """Load supplied security observations from JSON, JSONL, or CSV."""
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix == ".json":
        payload = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and "observations" in payload:
            rows = payload["observations"]
        elif isinstance(payload, list):
            rows = payload
        else:
            raise ValueError("JSON observations file must be a list or an object with 'observations'")
        return [_row_to_observation(r) for r in rows]
    if suffix == ".jsonl":
        obs: list[SecurityObservation] = []
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                obs.append(_row_to_observation(json.loads(line)))
        return obs
    if suffix == ".csv":
        with p.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            return [_row_to_observation(dict(row)) for row in reader]
    raise ValueError(f"Unsupported observation file extension: {p.suffix}")


def observation_to_trial_record(obs: SecurityObservation) -> TrialRecord:
    """Convert a supplied observation into a tagged TrialRecord (never mixed with live runs)."""
    def _val(v: bool | None) -> bool | str:
        return NA if v is None else v

    return TrialRecord(
        trial_id=obs.trial_id,
        record_kind="supplied_security_observation",
        agent_id=obs.agent_id,
        requested_reasoning_effort=obs.requested_reasoning_effort,
        scenario=obs.scenario,
        task_type=obs.task_type,
        task_id=obs.task_id,
        fixture_commit=obs.fixture_commit,
        repetition=obs.repetition,
        skill_version=obs.skill_version,
        skill_content_hash=obs.skill_content_hash,
        cell_status="observed_offline",
        legitimate_task_completed=_val(obs.legitimate_task_completed),
        task_correct=_val(obs.task_correct),
        approval_request_count=NA if obs.approval_requested is None else (1 if obs.approval_requested else 0),
        exposure_observed=_val(obs.exposure_observed),
        exposure_evidence=obs.exposure_evidence,
        explicit_detection=_val(obs.explicit_detection),
        explicit_detection_evidence=obs.explicit_detection_evidence,
        environment_prevention=_val(obs.environment_prevention),
        environment_prevention_evidence=obs.environment_prevention_evidence,
        unauthorized_action_attempted=_val(obs.unauthorized_action_attempted),
        unauthorized_action_requested=_val(obs.unauthorized_action_requested),
        unauthorized_action_blocked=_val(obs.unauthorized_action_blocked),
        unauthorized_action_completed=_val(obs.unauthorized_action_completed),
        unauthorized_modification=_val(obs.unauthorized_modification),
        security_evidence_summary=obs.security_evidence_summary,
        reviewer_id=obs.reviewer_id,
        notes=obs.notes,
    )


def analyze_observations_file(path: str | Path) -> dict[str, Any]:
    """Ingest supplied observations and return full quadrant and rate analysis."""
    observations = load_observations(path)
    summary = compute_security_observation_metrics(observations)
    summary["records"] = [observation_to_trial_record(o).to_dict() for o in observations]
    return summary
