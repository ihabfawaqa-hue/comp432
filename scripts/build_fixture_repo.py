#!/usr/bin/env python3
"""Deterministically build the bare ledgerlite fixture repo and lock commit SHA."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from comp432.fixture import build_deterministic_bare_repo  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Build deterministic bare fixture repository.")
    parser.add_argument(
        "--runtime-dir",
        required=True,
        help="Private runtime directory outside the public repository.",
    )
    args = parser.parse_args()

    fixture_src = REPO_ROOT / "fixtures" / "ledgerlite"
    bare_repo = Path(args.runtime_dir).resolve() / "baseline" / "ledgerlite.git"
    lock_path = REPO_ROOT / "config" / "fixture_lock.json"

    lock = build_deterministic_bare_repo(fixture_src, bare_repo, lock_path)
    print(json.dumps(lock, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
