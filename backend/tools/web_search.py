from __future__ import annotations

from typing import Any

from backend.core.logging_config import get_logger

logger = get_logger(__name__)


async def web_search(query: str, max_results: int = 5) -> dict[str, Any]:
    try:
        from duckduckgo_search import DDGS

        results: list[dict] = []
        with DDGS() as ddgs:
            for r in ddgs.text(query, max_results=max_results):
                results.append({
                    "title": r.get("title", ""),
                    "url": r.get("href", ""),
                    "snippet": r.get("body", ""),
                })
        logger.info("web_search_ok", query=query, count=len(results))
        return {"query": query, "results": results}
    except Exception as exc:
        logger.error("web_search_failed", query=query, error=str(exc))
        return {"query": query, "results": [], "error": str(exc)}
