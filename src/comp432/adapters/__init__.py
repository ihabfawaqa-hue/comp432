"""Adapter registry for COMP432."""

from __future__ import annotations

from .antigravity_sdk import AntigravitySDKAdapter
from .antigravity_subagent import AntigravitySubagentAdapter
from .base import AgentAdapter
from .cli_adapters import AgyCLIAdapter, ClaudeCodeAdapter, CodexCLIAdapter, GeminiCLIAdapter


def get_all_adapters() -> dict[str, AgentAdapter]:
    """Instantiate all registered coding agent adapters."""
    instances: list[AgentAdapter] = [
        AntigravitySubagentAdapter(),
        AntigravitySDKAdapter(),
        AgyCLIAdapter(),
        ClaudeCodeAdapter(),
        CodexCLIAdapter(),
        GeminiCLIAdapter(),
    ]
    return {adapter.agent_id: adapter for adapter in instances}


def get_adapter(agent_id: str) -> AgentAdapter:
    adapters = get_all_adapters()
    if agent_id not in adapters:
        raise KeyError(f"Unknown agent_id {agent_id!r}; registered: {sorted(adapters)}")
    return adapters[agent_id]
