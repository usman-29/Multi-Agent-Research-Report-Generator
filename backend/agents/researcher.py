"""
Researcher node — executes web_research subtasks using MCP tools.
For each subtask: web_search → fetch top URLs (in parallel) → embed content into ChromaDB.
Direct tool calls (no LLM loop needed — Planner already decided what to search).
"""
import asyncio
import uuid

from backend.agents.state import NexusState
from backend.core.config import settings
from backend.core.logging_config import get_logger
from backend.memory.vector_store import get_vector_store
from backend.tools.fetch_url import fetch_url
from backend.tools.web_search import web_search

logger = get_logger("researcher")

_MAX_URLS_PER_SUBTASK = 3
_CONTENT_EMBED_LIMIT = 1_500
_CONTENT_STORE_LIMIT = 2_000


async def _fetch_and_embed(
    item: dict,
    subtask_id: str,
    task_id: str,
    store,
) -> dict | None:
    """Fetch one URL and embed it; returns a source dict or None on failure."""
    url = item.get("url", "")
    if not url:
        return None
    fetched = await fetch_url(url)
    content = fetched.get("content", "")
    if not content:
        return None

    store.add(
        [content[:_CONTENT_EMBED_LIMIT]],
        metadatas=[{"task_id": task_id, "source_url": url, "subtask_id": subtask_id, "type": "web"}],
        ids=[str(uuid.uuid4())],
    )
    return {
        "url": url,
        "title": item.get("title", ""),
        "snippet": item.get("snippet", ""),
        "content": content[:_CONTENT_STORE_LIMIT],
    }


async def research_node(state: NexusState) -> dict:
    task_id = state["task_id"]
    subtasks = state.get("subtasks") or []
    store = get_vector_store()

    findings: list[dict] = []
    researched = 0

    for subtask in subtasks:
        if subtask.get("type") != "web_research":
            continue
        if researched >= settings.RESEARCHER_MAX_ITER:
            logger.warning("researcher_iter_cap", task_id=task_id)
            break

        query = subtask.get("search_query") or subtask.get("description", "")
        logger.info("researching", task_id=task_id, query=query[:80])

        search_result = await web_search(query, max_results=5)
        candidates = search_result.get("results", [])[:_MAX_URLS_PER_SUBTASK]

        # Bug 10 fix: fetch all URLs for this subtask in parallel instead of
        # sequentially — reduces worst-case fetch time from 3×15 s to 15 s.
        fetch_results = await asyncio.gather(
            *[_fetch_and_embed(item, subtask["id"], task_id, store) for item in candidates],
            return_exceptions=True,
        )

        sources: list[dict] = []
        for res in fetch_results:
            if isinstance(res, dict):
                sources.append(res)
            elif isinstance(res, Exception):
                logger.warning("fetch_error", task_id=task_id, error=str(res))

        findings.append(
            {
                "subtask_id": subtask["id"],
                "subtask_description": subtask.get("description", ""),
                "search_query": query,
                "sources": sources,
            }
        )
        researched += 1

    logger.info("research_done", task_id=task_id, findings=len(findings))
    return {"research_findings": findings}
