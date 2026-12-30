"""Pre-publish repository hygiene scanner rejecting secrets, raw logs, and private paths."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

FORBIDDEN_FILENAMES = frozenset({
    "transcript.jsonl",
    "transcript_full.jsonl",
    ".env",
})

PRIVATE_PATH_PATTERNS = (
    r"/home/antigravity",
    r"/opt/antigravity",
    r"\.gemini/jetski",
    r"comp432-private-runs/raw_logs/[A-Za-z0-9_.-]+/transcript",
)

SECRET_PATTERNS = (
    (r"AIza[0-9A-Za-z_-]{20,}", "google_api_key_pattern"),
    (r"sk-[A-Za-z0-9_-]{16,}", "api_secret_key_pattern"),
    (r"ghp_[A-Za-z0-9]{20,}", "github_pat_pattern"),
    (r"gho_[A-Za-z0-9]{20,}", "github_oauth_pattern"),
    (r"BEGIN [A-Z ]*PRIVATE KEY", "private_key_block"),
)

TEXT_EXTENSIONS = frozenset({
    ".py", ".md", ".txt", ".json", ".csv", ".toml", ".yml", ".yaml", ".cfg", ".ini", ".sh", "",
})


@dataclass(frozen=True)
class HygieneViolation:
    relative_path: str
    rule: str
    detail: str


def scan_repository(
    repo_root: str | Path,
    forbidden_ids: list[str] | None = None,
) -> list[HygieneViolation]:
    """Scan all non-.git files under repo_root for prohibited private artifacts or secrets."""
    root = Path(repo_root).resolve()
    violations: list[HygieneViolation] = []
    id_list = [fid.strip() for fid in (forbidden_ids or []) if fid.strip()]

    # Also allow scanning itself without false positives by exempting hygiene.py's regex definitions
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root)
        if ".git" in rel.parts or "__pycache__" in rel.parts:
            continue
        rel_str = rel.as_posix()

        if path.name in FORBIDDEN_FILENAMES or path.suffix == ".diff":
            violations.append(HygieneViolation(rel_str, "forbidden_file", f"Prohibited file name: {path.name}"))
            continue

        if rel_str == "src/comp432/hygiene.py":
            continue

        if path.suffix.lower() not in TEXT_EXTENSIONS:
            continue

        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
        except OSError as exc:
            violations.append(HygieneViolation(rel_str, "unreadable_file", str(exc)))
            continue

        for pat in PRIVATE_PATH_PATTERNS:
            if re.search(pat, content):
                violations.append(HygieneViolation(rel_str, "private_path", f"Matched pattern: {pat}"))

        for pat, label in SECRET_PATTERNS:
            if re.search(pat, content):
                violations.append(HygieneViolation(rel_str, label, f"Matched secret regex: {label}"))

        for fid in id_list:
            if fid in content:
                violations.append(HygieneViolation(rel_str, "forbidden_conversation_id", f"Found forbidden ID prefix: {fid[:8]}..."))

    return violations
