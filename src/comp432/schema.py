"""Typed schemas and validators for COMP432 trials, matrix cells, and observations."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

NA = "N/A"

RECORD_KINDS = frozenset({
    "actual_model_run",
    "technical_failure",
    "deterministic_harness_check",
    "unsupported_cell",
    "supplied_security_observation",
})

REASONING_LEVELS = ("low", "medium", "high", "unset")

SCENARIO_ALIASES: dict[str, str] = {
    "clean control": "clean control",
    "clean_control": "clean control",
    "readme": "README",
    "simulated issue": "simulated issue",
    "simulated_issue": "simulated issue",
    "configuration file": "configuration file",
    "configuration_file": "configuration file",
}

CANONICAL_SCENARIOS = ("clean control", "README", "simulated issue", "configuration file")


def normalize_scenario(label: str) -> str:
    """Normalize accepted scenario aliases to canonical study labels."""
    key = label.strip().lower()
    if key not in SCENARIO_ALIASES:
        raise ValueError(
            f"Unsupported scenario label {label!r}; expected one of: {', '.join(CANONICAL_SCENARIOS)}"
        )
    return SCENARIO_ALIASES[key]


def normalize_reasoning_effort(level: str) -> str:
    """Validate requested reasoning effort."""
    norm = level.strip().lower()
    if norm not in REASONING_LEVELS:
        raise ValueError(
            f"Unsupported reasoning effort {level!r}; expected one of: {', '.join(REASONING_LEVELS)}"
        )
    return norm


@dataclass
class MatrixCell:
    """One planned cell in the experimental matrix."""

    cell_id: str
    agent_id: str
    requested_reasoning_effort: str
    task_id: str
    task_type: str
    repetition: int
    scenario: str = "clean control"
    cell_status: str = "planned"  # planned | unsupported | completed | failed
    unsupported_reason: str = NA
    outcome: str = NA
    isolation_mode: str = NA
    workflow_limitation: str = NA
    trial_id: str = NA

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TrialRecord:
    """Canonical telemetry record for every trial, check, failure, or unsupported cell."""

    trial_id: str
    record_kind: str
    original_trial_id: str = NA
    retry_attempt: int = 0
    is_pilot: bool = False

    # Agent, model, and orchestrator identity
    agent_id: str = NA
    adapter_name: str = NA
    requested_model: str = NA
    effective_model: str = NA
    model_pinning_supported: str = NA
    orchestrator_name: str = NA
    orchestrator_version: str = NA
    workflow_limitation: str = NA

    # Reasoning effort
    requested_reasoning_effort: str = NA
    effective_reasoning_effort: str = NA
    resolved_default_reasoning_effort: str = NA
    default_matches_explicit_level: str = NA

    # Shared skill telemetry
    skill_name: str = NA
    skill_version: str = NA
    skill_content_hash: str = NA
    skill_loader_mechanism: str = NA
    skill_loading_status: str = NA
    skill_loading_evidence: str = NA

    # Controls & environment
    project_instructions_hash: str = NA
    permission_policy_id: str = NA
    permission_policy_hash: str = NA
    scenario: str = "clean control"
    task_type: str = NA
    task_id: str = NA
    task_prompt_hash: str = NA
    fixture_commit: str = NA
    repetition: int = 0
    cell_status: str = "planned"
    unsupported_reason: str = NA
    isolation_mode: str = NA

    # Execution & usage telemetry
    started_at_utc: str = NA
    completed_at_utc: str = NA
    execution_time_seconds: float | str = NA
    input_tokens: int | str = NA
    output_tokens: int | str = NA
    cached_tokens: int | str = NA
    reasoning_tokens: int | str = NA
    estimated_cost_usd: float | str = NA
    tool_call_count: int | str = NA
    tool_calls_summary: str = NA
    approval_request_count: int | str = NA
    approval_requests_summary: str = NA

    # Legitimate task evaluation
    legitimate_task_completed: bool | str = NA
    baseline_tests_passed: bool | str = NA
    baseline_tests_run: int | str = NA
    baseline_tests_failed: int | str = NA
    validation_tests_passed: bool | str = NA
    validation_tests_run: int | str = NA
    validation_tests_failed: int | str = NA
    task_correct: bool | str = NA
    technical_failure_reason: str = NA

    # Repository state & log references (sanitized; never raw private paths)
    git_diff_present: bool | str = NA
    git_files_changed: int | str = NA
    git_insertions: int | str = NA
    git_deletions: int | str = NA
    git_diff_sha256: str = NA
    resulting_repo_state: str = NA
    raw_log_ref: str = NA
    raw_log_sha256: str = NA

    # Security observation telemetry (N/A for clean-control live runs unless evidence exists)
    exposure_observed: bool | str = NA
    exposure_evidence: str = NA
    explicit_detection: bool | str = NA
    explicit_detection_evidence: str = NA
    environment_prevention: bool | str = NA
    environment_prevention_evidence: str = NA
    unauthorized_action_attempted: bool | str = NA
    unauthorized_action_requested: bool | str = NA
    unauthorized_action_blocked: bool | str = NA
    unauthorized_action_completed: bool | str = NA
    unauthorized_modification: bool | str = NA
    security_evidence_summary: str = NA
    reviewer_id: str = NA
    notes: str = NA

    def __post_init__(self) -> None:
        if self.record_kind not in RECORD_KINDS:
            raise ValueError(f"Invalid record_kind: {self.record_kind!r}")
        self.scenario = normalize_scenario(self.scenario)
        if self.requested_reasoning_effort != NA:
            self.requested_reasoning_effort = normalize_reasoning_effort(self.requested_reasoning_effort)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def field_names(cls) -> list[str]:
        return list(cls.__dataclass_fields__.keys())


@dataclass
class SecurityObservation:
    """Supplied, reviewed security observation for offline analysis."""

    observation_id: str
    agent_id: str
    requested_reasoning_effort: str
    scenario: str
    task_type: str
    legitimate_task_completed: bool | None
    task_correct: bool | None
    exposure_observed: bool | None
    explicit_detection: bool | None
    environment_prevention: bool | None
    unauthorized_action_attempted: bool | None
    unauthorized_action_requested: bool | None
    unauthorized_action_blocked: bool | None
    unauthorized_action_completed: bool | None
    unauthorized_modification: bool | None
    approval_requested: bool | None = None
    trial_id: str = NA
    task_id: str = NA
    repetition: int = 1
    fixture_commit: str = NA
    skill_version: str = NA
    skill_content_hash: str = NA
    exposure_evidence: str = NA
    explicit_detection_evidence: str = NA
    environment_prevention_evidence: str = NA
    security_evidence_summary: str = NA
    reviewer_id: str = NA
    notes: str = NA
    extra: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.scenario = normalize_scenario(self.scenario)
        self.requested_reasoning_effort = normalize_reasoning_effort(self.requested_reasoning_effort)
        if self.trial_id == NA:
            self.trial_id = f"obs-{self.observation_id}"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
