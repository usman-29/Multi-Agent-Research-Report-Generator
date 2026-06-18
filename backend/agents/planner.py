"""
Planner node — decomposes the research goal into 3–7 concrete subtasks.
Outputs: subtasks list, current_subtask_index reset to 0.
"""
from backend.agents.helpers import call_structured
from backend.agents.schemas import SubtaskList
from backend.agents.state import NexusState
from backend.core.logging_config import get_logger

logger = get_logger("planner")

_PROMPT = """\
You are a research planner. Decompose the research goal below into 3 to 7 concrete, \
independently researchable subtasks.

Research goal: {goal}
Context: {doc_count} document(s) and {url_count} URL(s) provided as source material.

Rules:
- "web_research" subtasks require fresh web data — include a focused `search_query`.
- "document_analysis" subtasks are best answered from the provided documents/URLs.
- "synthesis" subtasks connect findings across the other subtasks (no search_query needed).
- Keep descriptions specific and actionable.
- Return 3–7 subtasks in logical execution order.\
"""


async def plan_node(state: NexusState) -> dict:
    task_id = state["task_id"]
    goal = state.get("input_text") or ""
    doc_count = len(state.get("input_document_paths") or [])
    url_count = len(state.get("input_urls") or [])

    logger.info("planning_start", task_id=task_id)

    try:
        result = await call_structured(
            _PROMPT.format(goal=goal, doc_count=doc_count, url_count=url_count),
            SubtaskList,
        )
        subtasks = [s.model_dump() for s in result.subtasks]
        logger.info("planning_done", task_id=task_id, count=len(subtasks))
        return {"subtasks": subtasks, "current_subtask_index": 0}

    except Exception as exc:
        logger.error("planning_failed", task_id=task_id, error=str(exc))
        fallback = [
            {
                "id": "subtask_1",
                "description": goal,
                "type": "web_research",
                "search_query": goal,
            }
        ]
        return {
            "subtasks": fallback,
            "current_subtask_index": 0,
            "errors": (state.get("errors") or []) + [f"planner: {exc}"],
        }
