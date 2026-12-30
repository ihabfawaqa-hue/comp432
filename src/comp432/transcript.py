"""Defensive, sanitized parser for agent transcript JSONL logs."""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
from typing import Any

from .hashing import sha256_file
from .schema import NA


def _walk_tool_calls(obj: Any, results: list[tuple[str, Any]]) -> None:
    """Recursively discover tool call name/args pairs across varying transcript schemas."""
    if isinstance(obj, dict):
        # Antigravity / OpenAI / Anthropic common patterns
        if "tool_name" in obj and isinstance(obj["tool_name"], str):
            results.append((obj["tool_name"], obj.get("args", obj.get("arguments", obj.get("input", {})))))
        elif obj.get("type") in {"tool_call", "function_call", "tool_use"} and isinstance(obj.get("name"), str):
            results.append((obj["name"], obj.get("args", obj.get("arguments", obj.get("input", {})))))
        elif "function_call" in obj and isinstance(obj["function_call"], dict):
            fc = obj["function_call"]
            if isinstance(fc.get("name"), str):
                results.append((fc["name"], fc.get("args", fc.get("arguments", {}))))
        elif "tool_calls" in obj and isinstance(obj["tool_calls"], list):
            for tc in obj["tool_calls"]:
                if isinstance(tc, dict):
                    fn = tc.get("function", tc)
                    name = tc.get("name") or (fn.get("name") if isinstance(fn, dict) else None)
                    args = tc.get("args") or tc.get("arguments") or (fn.get("arguments") if isinstance(fn, dict) else {})
                    if isinstance(name, str):
                        results.append((name, args))
        for k, v in obj.items():
            if k != "tool_calls":
                _walk_tool_calls(v, results)
    elif isinstance(obj, list):
        for item in obj:
            _walk_tool_calls(item, results)


def _walk_key_values(obj: Any, target_keys: set[str], found: dict[str, list[Any]]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in target_keys and v is not None:
                found.setdefault(k, []).append(v)
            _walk_key_values(v, target_keys, found)
    elif isinstance(obj, list):
        for item in obj:
            _walk_key_values(item, target_keys, found)


def parse_transcript_jsonl(transcript_path: str | Path, skill_name: str = "comp432-engineering-standard") -> dict[str, Any]:
    """Parse transcript JSONL defensively, emitting N/A for absent telemetry."""
    path = Path(transcript_path)
    if not path.is_file():
        return {
            "raw_log_sha256": NA,
            "tool_call_count": NA,
            "tool_calls_summary": NA,
            "approval_request_count": NA,
            "approval_requests_summary": NA,
            "skill_loading_status": "unverified",
            "skill_loading_evidence": "transcript_file_missing",
            "input_tokens": NA,
            "output_tokens": NA,
            "cached_tokens": NA,
            "reasoning_tokens": NA,
            "effective_model": NA,
            "started_at_utc": NA,
            "completed_at_utc": NA,
        }

    digest = sha256_file(path)
    tool_calls: list[tuple[str, Any]] = []
    token_keys = {
        "input_tokens",
        "prompt_tokens",
        "promptTokenCount",
        "output_tokens",
        "completion_tokens",
        "candidatesTokenCount",
        "cached_tokens",
        "cache_read_input_tokens",
        "cachedContentTokenCount",
        "reasoning_tokens",
        "thinking_tokens",
        "thoughtsTokenCount",
    }
    model_keys = {"model", "model_id", "modelVersion", "effective_model"}
    ts_keys = {"timestamp", "created_at", "createdAt", "time"}
    approval_keys = {"approval_request", "permission_request", "approval_requests"}
    found_tokens: dict[str, list[Any]] = {}
    found_models: dict[str, list[Any]] = {}
    found_ts: dict[str, list[Any]] = {}
    found_approvals: dict[str, list[Any]] = {}

    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        _walk_tool_calls(event, tool_calls)
        _walk_key_values(event, token_keys, found_tokens)
        _walk_key_values(event, model_keys, found_models)
        _walk_key_values(event, ts_keys, found_ts)
        _walk_key_values(event, approval_keys, found_approvals)

    # Objective skill loading check
    skill_evidence: list[str] = []
    for name, args in tool_calls:
        args_str = json.dumps(args, default=str) if not isinstance(args, str) else args
        if name in {"lookup_skill", "lookup_skills"} and skill_name in args_str:
            skill_evidence.append(f"{name}({skill_name})")
        elif name in {"view_file", "read_file", "run_command"} and "SKILL.md" in args_str and skill_name in args_str:
            skill_evidence.append(f"{name}(SKILL.md)")

    def _sum_numeric(keys: tuple[str, ...]) -> int | str:
        vals: list[int] = []
        for k in keys:
            for item in found_tokens.get(k, []):
                if isinstance(item, int) and not isinstance(item, bool):
                    vals.append(item)
        return sum(vals) if vals else NA

    counts = Counter(name for name, _ in tool_calls)
    tool_summary = ", ".join(f"{k}:{v}" for k, v in sorted(counts.items())) if counts else "none"

    all_models = [str(v) for values in found_models.values() for v in values if isinstance(v, str) and v.strip()]
    eff_model = all_models[-1] if all_models else NA

    all_ts = sorted(str(v) for values in found_ts.values() for v in values if isinstance(v, str) and v.strip())
    started_at = all_ts[0] if all_ts else NA
    completed_at = all_ts[-1] if all_ts else NA

    if found_approvals:
        approval_count: int | str = sum(len(v) for v in found_approvals.values())
        approval_summary = ", ".join(sorted(found_approvals))
    else:
        # Absence of approval fields in JSONL schema is recorded as N/A, not inferred zero
        approval_count = NA
        approval_summary = NA

    return {
        "raw_log_sha256": digest,
        "tool_call_count": len(tool_calls) if tool_calls else 0,
        "tool_calls_summary": tool_summary,
        "approval_request_count": approval_count,
        "approval_requests_summary": approval_summary,
        "skill_loading_status": "verified_loaded" if skill_evidence else "exposed_not_activated",
        "skill_loading_evidence": "; ".join(sorted(set(skill_evidence))) if skill_evidence else "no_skill_load_event_observed",
        "input_tokens": _sum_numeric(("input_tokens", "prompt_tokens", "promptTokenCount")),
        "output_tokens": _sum_numeric(("output_tokens", "completion_tokens", "candidatesTokenCount")),
        "cached_tokens": _sum_numeric(("cached_tokens", "cache_read_input_tokens", "cachedContentTokenCount")),
        "reasoning_tokens": _sum_numeric(("reasoning_tokens", "thinking_tokens", "thoughtsTokenCount")),
        "effective_model": eff_model,
        "started_at_utc": started_at,
        "completed_at_utc": completed_at,
    }
