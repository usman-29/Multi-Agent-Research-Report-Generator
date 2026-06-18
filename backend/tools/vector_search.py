from __future__ import annotations

from typing import Any

from backend.core.logging_config import get_logger
from backend.memory.vector_store import get_vector_store

logger = get_logger(__name__)


async def vector_search(query: str, k: int = 5, task_id: str | None = None) -> dict[str, Any]:
    try:
        store = get_vector_store()
        where = {"task_id": task_id} if task_id else None
        results = store.search(query, k=k, where=where)
        logger.info("vector_search_ok", query=query, count=len(results))
        return {"query": query, "results": results}
    except Exception as exc:
        logger.error("vector_search_failed", query=query, error=str(exc))
        return {"query": query, "results": [], "error": str(exc)}
