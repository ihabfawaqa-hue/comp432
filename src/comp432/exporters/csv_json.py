"""Sanitized Excel-compatible CSV (UTF-8 BOM) and JSON exporters."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any


def write_json(path: str | Path, payload: Any) -> Path:
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(payload, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    return dest


def write_csv(path: str | Path, rows: list[dict[str, Any]], fieldnames: list[str] | None = None) -> Path:
    """Write RFC 4180 CSV encoded as UTF-8 with BOM for clean Excel compatibility."""
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fieldnames is None:
        if rows:
            fieldnames = list(rows[0].keys())
        else:
            fieldnames = []
    with dest.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            clean = {
                k: ("" if v is None else (json.dumps(v) if isinstance(v, (dict, list)) else v))
                for k, v in row.items()
            }
            writer.writerow(clean)
    return dest
