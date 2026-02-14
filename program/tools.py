from __future__ import annotations

from collections.abc import Callable


RESERVED_TOOL_NAMES = frozenset({"llm_query", "llm_query_batched", "SUBMIT", "print"})


def validate_user_tools(tools: list[Callable] | None) -> list[Callable]:
    if not tools:
        return []
    validated: list[Callable] = []
    seen: set[str] = set()
    for tool in tools:
        if not callable(tool):
            raise TypeError(f"Tool {tool!r} must be callable")
        name = getattr(tool, "__name__", "")
        if not name or not name.isidentifier():
            raise ValueError(f"Invalid tool name '{name}': must be a valid Python identifier")
        if name in RESERVED_TOOL_NAMES:
            raise ValueError(f"Tool name '{name}' conflicts with built-in sandbox function")
        if name in seen:
            raise ValueError(f"Duplicate tool name '{name}'")
        seen.add(name)
        validated.append(tool)
    return validated
