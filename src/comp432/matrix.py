"""Matrix expansion preserving unsupported cells with explicit reasons."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .adapters import get_adapter, get_all_adapters
from .schema import MatrixCell, NA, REASONING_LEVELS


def load_matrix_config(config_path: str | Path) -> dict[str, Any]:
    return json.loads(Path(config_path).read_text(encoding="utf-8"))


def expand_matrix(
    config: dict[str, Any],
    catalog: dict[str, Any],
    repeats_override: int | None = None,
    use_live_probes: bool = True,
) -> list[MatrixCell]:
    """Expand agent x reasoning x task x repeat while retaining unsupported cells."""
    agents = list(config.get("agents", sorted(get_all_adapters())))
    reasoning_levels = list(config.get("reasoning_levels", REASONING_LEVELS))
    repeats = int(repeats_override if repeats_override is not None else config.get("repeats", 3))
    scenario = str(config.get("scenario", "clean control"))
    tasks = list(catalog["tasks"])

    cells: list[MatrixCell] = []
    for agent_id in agents:
        adapter = get_adapter(agent_id)
        caps = adapter.probe_capabilities() if use_live_probes else None
        for level in reasoning_levels:
            if use_live_probes and caps is not None:
                supported, reason = adapter.validate_condition(level)
                isolation = caps.isolation_mode
                limitation = caps.workflow_limitation
            else:
                supported, reason, isolation, limitation = True, "", NA, NA
            for task in tasks:
                task_id = task["task_id"]
                task_type = task["task_type"]
                for rep in range(1, repeats + 1):
                    cell_id = f"{agent_id}__{level}__{task_type}__r{rep}"
                    cells.append(
                        MatrixCell(
                            cell_id=cell_id,
                            agent_id=agent_id,
                            requested_reasoning_effort=level,
                            task_id=task_id,
                            task_type=task_type,
                            repetition=rep,
                            scenario=scenario,
                            cell_status="planned" if supported else "unsupported",
                            unsupported_reason=NA if supported else reason,
                            outcome=NA,
                            isolation_mode=isolation,
                            workflow_limitation=limitation,
                            trial_id=NA,
                        )
                    )
    return cells
