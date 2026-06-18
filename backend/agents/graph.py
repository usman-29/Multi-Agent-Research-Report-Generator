"""
LangGraph assembly for NEXUS.

Graph flow:
  START → ingest → plan → research → rag → analyse → write → evaluate
                                                              ↓ (conditional)
                                                   score ≥ 0.70 → render → END
                                                   score < 0.70 → write  (revision loop, capped)
"""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from backend.agents.analyst import analyse_node
from backend.agents.evaluator import PASS_SCORE, evaluate_node
from backend.agents.ingest import ingest_node
from backend.agents.planner import plan_node
from backend.agents.rag import rag_node
from backend.agents.researcher import research_node
from backend.agents.state import NexusState
from backend.agents.writer import write_node
from backend.core.config import settings
from backend.core.logging_config import get_logger

logger = get_logger(__name__)


async def render_node(state: NexusState) -> dict:
    """Final node: output guardrail → PDF render."""
    from backend.guardrails.output import run_output_guardrail
    from backend.report.renderer import render_pdf

    task_id = state["task_id"]
    sections = state.get("report_sections") or {}

    # Bug 3 fix: treat a failed output guardrail as a hard block — return a
    # failed status instead of falling through and rendering a broken report.
    validation = await run_output_guardrail(sections, task_id)
    if not validation.valid:
        logger.error("output_guardrail_blocked", task_id=task_id, issues=validation.issues)
        return {
            "status": "failed",
            "errors": (state.get("errors") or []) + [
                f"output_guardrail: {'; '.join(validation.issues)}"
            ],
        }

    try:
        pdf_path = render_pdf(sections, task_id, settings.REPORTS_DIR)
        summary = (sections.get("executive_summary") or "")[:500]
        return {"report_path": pdf_path, "result_summary": summary, "status": "completed"}
    except Exception as exc:
        logger.error("render_failed", task_id=task_id, error=str(exc))
        return {
            "status": "failed",
            "errors": (state.get("errors") or []) + [f"renderer: {exc}"],
        }


def _route_after_evaluate(state: NexusState) -> str:
    score = state.get("evaluation_score") or 0.0
    revision_count = state.get("revision_count") or 0
    if score >= PASS_SCORE or revision_count >= settings.EVALUATOR_MAX_ITER:
        return "render"
    return "write"


def build_graph() -> StateGraph:
    g = StateGraph(NexusState)

    g.add_node("ingest", ingest_node)
    g.add_node("plan", plan_node)
    g.add_node("research", research_node)
    g.add_node("rag", rag_node)
    g.add_node("analyse", analyse_node)
    g.add_node("write", write_node)
    g.add_node("evaluate", evaluate_node)
    g.add_node("render", render_node)

    g.add_edge(START, "ingest")
    g.add_edge("ingest", "plan")
    g.add_edge("plan", "research")
    g.add_edge("research", "rag")
    g.add_edge("rag", "analyse")
    g.add_edge("analyse", "write")
    g.add_edge("write", "evaluate")
    g.add_conditional_edges(
        "evaluate",
        _route_after_evaluate,
        {"write": "write", "render": "render"},
    )
    g.add_edge("render", END)

    return g


_compiled = None


def get_compiled_graph():
    global _compiled
    if _compiled is None:
        _compiled = build_graph().compile()
        logger.info("graph_compiled")
    return _compiled
