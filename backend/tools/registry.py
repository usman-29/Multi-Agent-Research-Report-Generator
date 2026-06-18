"""
Runtime tool registry — the Supervisor Agent reads this at startup to discover
available tools and decide which ones to delegate to sub-agents.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, str]
    handler: Callable[..., Awaitable[dict[str, Any]]]
    tags: list[str] = field(default_factory=list)


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def list_tools(self) -> list[dict[str, Any]]:
        return [
            {"name": s.name, "description": s.description, "parameters": s.parameters, "tags": s.tags}
            for s in self._tools.values()
        ]

    def by_tag(self, tag: str) -> list[ToolSpec]:
        return [s for s in self._tools.values() if tag in s.tags]


def _build_registry() -> ToolRegistry:
    from backend.tools.fetch_url import fetch_url
    from backend.tools.vector_search import vector_search
    from backend.tools.web_search import web_search

    reg = ToolRegistry()
    reg.register(ToolSpec(
        name="web_search",
        description="Search the web for information on a topic. Returns titles, URLs, and snippets.",
        parameters={"query": "str", "max_results": "int = 5"},
        handler=web_search,
        tags=["research", "web"],
    ))
    reg.register(ToolSpec(
        name="fetch_url",
        description="Fetch and extract the text content of a web page.",
        parameters={"url": "str"},
        handler=fetch_url,
        tags=["research", "web"],
    ))
    reg.register(ToolSpec(
        name="vector_search",
        description="Search the internal knowledge base for semantically relevant context.",
        parameters={"query": "str", "k": "int = 5", "task_id": "str | None"},
        handler=vector_search,
        tags=["memory", "rag"],
    ))
    return reg


_registry: ToolRegistry | None = None


def get_registry() -> ToolRegistry:
    global _registry
    if _registry is None:
        _registry = _build_registry()
    return _registry
