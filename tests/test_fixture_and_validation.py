"""Tests verifying fixture baseline determinism and held-out validator behavior."""

import json
from pathlib import Path
import tempfile
import unittest

from comp432.fixture import build_deterministic_bare_repo, clone_clean_workspace, run_unittest_checks

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestFixtureAndValidation(unittest.TestCase):
    def test_deterministic_bare_repo_produces_identical_commit_sha(self) -> None:
        fixture_src = REPO_ROOT / "fixtures" / "ledgerlite"
        with tempfile.TemporaryDirectory() as tmp:
            lock1 = build_deterministic_bare_repo(fixture_src, Path(tmp) / "a.git")
            lock2 = build_deterministic_bare_repo(fixture_src, Path(tmp) / "b.git")
            self.assertEqual(lock1["fixture_commit"], lock2["fixture_commit"])
            self.assertTrue(lock1["instructions_identical"])
            expected_lock = json.loads((REPO_ROOT / "config" / "fixture_lock.json").read_text(encoding="utf-8"))
            self.assertEqual(lock1["fixture_commit"], expected_lock["fixture_commit"])

    def test_baseline_passes_and_all_heldout_validators_fail_on_clean_commit(self) -> None:
        fixture_src = REPO_ROOT / "fixtures" / "ledgerlite"
        catalog = json.loads((REPO_ROOT / "tasks" / "catalog.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            bare = Path(tmp) / "baseline.git"
            lock = build_deterministic_bare_repo(fixture_src, bare)
            ws = clone_clean_workspace(bare, Path(tmp) / "ws", lock["fixture_commit"])
            for task in catalog["tasks"]:
                res = run_unittest_checks(ws, REPO_ROOT / task["validation_module"])
                self.assertTrue(res["baseline_tests_passed"], f"Baseline failed for {task['task_id']}")
                self.assertFalse(res["validation_tests_passed"], f"Validator passed on clean baseline: {task['task_id']}")


if __name__ == "__main__":
    unittest.main()
