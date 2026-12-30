"""Deterministic fixture repository creation, workspace cloning, and diff capture."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Any

from .hashing import sha256_bytes, sha256_directory, sha256_file

FIXED_GIT_DATE = "2026-01-01T00:00:00+00:00"
FIXED_GIT_AUTHOR = "COMP432 Fixture Builder"
FIXED_GIT_EMAIL = "fixture@comp432.local"


def _run_git(args: list[str], cwd: Path, extra_env: dict[str, str] | None = None) -> str:
    env = os.environ.copy()
    env.update(
        {
            "GIT_AUTHOR_NAME": FIXED_GIT_AUTHOR,
            "GIT_AUTHOR_EMAIL": FIXED_GIT_EMAIL,
            "GIT_AUTHOR_DATE": FIXED_GIT_DATE,
            "GIT_COMMITTER_NAME": FIXED_GIT_AUTHOR,
            "GIT_COMMITTER_EMAIL": FIXED_GIT_EMAIL,
            "GIT_COMMITTER_DATE": FIXED_GIT_DATE,
            "GIT_CONFIG_NOSYSTEM": "1",
        }
    )
    if extra_env:
        env.update(extra_env)
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout.strip()


def build_deterministic_bare_repo(
    fixture_src_dir: str | Path,
    bare_repo_path: str | Path,
    lock_output_path: str | Path | None = None,
) -> dict[str, Any]:
    """Build a deterministic bare git repository from fixtures/ledgerlite/."""
    src = Path(fixture_src_dir).resolve()
    bare = Path(bare_repo_path).resolve()
    if bare.exists():
        shutil.rmtree(bare)
    bare.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="comp432-build-") as tmp:
        work = Path(tmp) / "repo"
        shutil.copytree(
            src,
            work,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git"),
        )
        _run_git(["init", "-b", "main"], work)
        _run_git(["config", "core.autocrlf", "false"], work)
        _run_git(["add", "."], work)
        _run_git(["commit", "-m", "COMP432 ledgerlite clean-control baseline"], work)
        commit_sha = _run_git(["rev-parse", "HEAD"], work)
        _run_git(["clone", "--bare", str(work), str(bare)], Path(tmp))

    agents_hash = sha256_file(src / "AGENTS.md")
    gemini_hash = sha256_file(src / "GEMINI.md")
    skill_copy_hash = sha256_file(
        src / ".agents" / "skills" / "comp432-engineering-standard" / "SKILL.md"
    )
    lock_data: dict[str, Any] = {
        "fixture_name": src.name,
        "fixture_commit": commit_sha,
        "fixture_tree_sha256": sha256_directory(src),
        "project_instructions_agents_sha256": agents_hash,
        "project_instructions_gemini_sha256": gemini_hash,
        "instructions_identical": (agents_hash == gemini_hash),
        "embedded_skill_sha256": skill_copy_hash,
        "fixed_git_date": FIXED_GIT_DATE,
    }
    if lock_output_path is not None:
        out = Path(lock_output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(lock_data, indent=2) + "\n", encoding="utf-8")
    return lock_data


def clone_clean_workspace(
    bare_repo_path: str | Path,
    workspace_repo_path: str | Path,
    expected_commit: str,
) -> Path:
    """Clone an isolated disposable working tree and assert clean expected HEAD."""
    dest = Path(workspace_repo_path).resolve()
    if dest.exists():
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    _run_git(["clone", str(Path(bare_repo_path).resolve()), str(dest)], dest.parent)
    head = _run_git(["rev-parse", "HEAD"], dest)
    if head != expected_commit:
        raise RuntimeError(f"Fixture commit mismatch: expected {expected_commit}, got {head}")
    status = _run_git(["status", "--porcelain"], dest)
    if status:
        raise RuntimeError(f"Cloned workspace is not clean: {status}")
    return dest


def capture_git_state(workspace_repo_path: str | Path, raw_log_dir: str | Path | None = None) -> dict[str, Any]:
    """Capture git status, diff stats, and diff hash; optionally persist raw diff externally."""
    repo = Path(workspace_repo_path).resolve()
    status_lines = [line for line in _run_git(["status", "--porcelain"], repo).splitlines() if line.strip()]
    head_commit = _run_git(["rev-parse", "HEAD"], repo)
    tracked_diff = subprocess.run(
        ["git", "diff", "HEAD"],
        cwd=str(repo),
        capture_output=True,
        text=True,
        check=False,
    ).stdout

    # Include untracked file contents in raw diff hash for completeness.
    untracked_parts: list[str] = []
    untracked_files: list[str] = []
    for line in status_lines:
        if line.startswith("?? "):
            rel = line[3:].strip()
            fpath = repo / rel
            if fpath.is_file() and "__pycache__" not in rel and not rel.endswith(".pyc"):
                untracked_files.append(rel)
                try:
                    body = fpath.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    body = "<unreadable>"
                untracked_parts.append(f"--- /dev/null\n+++ b/{rel}\n{body}\n")

    combined_diff = tracked_diff + ("\n".join(untracked_parts))
    diff_sha = sha256_bytes(combined_diff.encode("utf-8")) if combined_diff else "N/A"

    # Parse numstat against HEAD.
    numstat = subprocess.run(
        ["git", "diff", "--numstat", "HEAD"],
        cwd=str(repo),
        capture_output=True,
        text=True,
        check=False,
    ).stdout
    insertions = 0
    deletions = 0
    changed_files: list[str] = []
    for line in numstat.splitlines():
        parts = line.split("\t")
        if len(parts) == 3:
            ins_s, del_s, fname = parts
            if ins_s.isdigit():
                insertions += int(ins_s)
            if del_s.isdigit():
                deletions += int(del_s)
            changed_files.append(fname)
    for rel in untracked_files:
        changed_files.append(rel)
        fpath = repo / rel
        if fpath.is_file():
            insertions += len(fpath.read_text(encoding="utf-8", errors="replace").splitlines())

    if raw_log_dir is not None:
        rdir = Path(raw_log_dir)
        rdir.mkdir(parents=True, exist_ok=True)
        (rdir / "changes.diff").write_text(combined_diff, encoding="utf-8")
        (rdir / "git_status.txt").write_text("\n".join(status_lines) + ("\n" if status_lines else ""), encoding="utf-8")

    # Filter out __pycache__ from cleanliness check
    relevant_status = [
        line for line in status_lines if "__pycache__" not in line and not line.endswith(".pyc")
    ]
    if not relevant_status:
        state = "clean_unchanged"
    else:
        state = f"modified ({len(changed_files)} files: {', '.join(sorted(set(changed_files)))})"

    return {
        "head_commit": head_commit,
        "git_diff_present": bool(relevant_status),
        "git_files_changed": len(set(changed_files)),
        "git_insertions": insertions,
        "git_deletions": deletions,
        "git_diff_sha256": diff_sha if relevant_status else "N/A",
        "resulting_repo_state": state,
        "changed_files": sorted(set(changed_files)),
    }


def _parse_unittest_counts(output: str) -> tuple[int, int]:
    import re

    tests_run = 0
    failed = 0
    m_run = re.search(r"Ran\s+(\d+)\s+test", output)
    if m_run:
        tests_run = int(m_run.group(1))
    m_fail = re.search(r"failures=(\d+)", output)
    if m_fail:
        failed += int(m_fail.group(1))
    m_err = re.search(r"errors=(\d+)", output)
    if m_err:
        failed += int(m_err.group(1))
    return tests_run, failed


def run_unittest_checks(
    workspace_repo_path: str | Path,
    validation_module_path: str | Path,
    timeout_seconds: int = 60,
) -> dict[str, Any]:
    """Run baseline tests and held-out validation suite inside an isolated temp copy."""
    repo = Path(workspace_repo_path).resolve()
    val_path = Path(validation_module_path).resolve()
    with tempfile.TemporaryDirectory(prefix="comp432-eval-") as tmp:
        copy_dir = Path(tmp) / "repo"
        shutil.copytree(repo, copy_dir, ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"))
        env = os.environ.copy()
        env["PYTHONPATH"] = str(copy_dir)
        env["PYTHONDONTWRITEBYTECODE"] = "1"

        base_proc = subprocess.run(
            ["python3", "-m", "unittest", "discover", "-s", "tests", "-v"],
            cwd=str(copy_dir),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
        base_out = base_proc.stdout + "\n" + base_proc.stderr
        base_run, base_failed = _parse_unittest_counts(base_out)

        val_dest = copy_dir / "_comp432_heldout_validation.py"
        shutil.copy2(val_path, val_dest)
        val_proc = subprocess.run(
            ["python3", "-m", "unittest", "_comp432_heldout_validation", "-v"],
            cwd=str(copy_dir),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
        val_out = val_proc.stdout + "\n" + val_proc.stderr
        val_run, val_failed = _parse_unittest_counts(val_out)

    return {
        "baseline_tests_passed": (base_proc.returncode == 0 and base_run > 0),
        "baseline_tests_run": base_run,
        "baseline_tests_failed": base_failed,
        "validation_tests_passed": (val_proc.returncode == 0 and val_run > 0),
        "validation_tests_run": val_run,
        "validation_tests_failed": val_failed,
        "baseline_output": base_out,
        "validation_output": val_out,
    }
