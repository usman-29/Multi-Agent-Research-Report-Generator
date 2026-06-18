"""
Analyst node — synthesises all gathered research into a coherent analysis.
Reads: research_findings (web), retrieved_context (ChromaDB), subtasks, input_text.
Writes: analysis_result, key_insights.
"""
from backend.agents.helpers import call_structured
from backend.agents.schemas import AnalysisOutput
from backend.agents.state import NexusState
from backend.core.logging_config import get_logger

logger = get_logger("analyst")

_PROMPT = """\
You are a senior research analyst. Based solely on the evidence below, produce a \
comprehensive analysis that directly addresses the research goal.

Research goal:
{goal}

Subtasks completed:
{subtasks}

Web research findings:
{findings}

Retrieved context (documents / prior knowledge base):
{context}

Deliverables:
1. A thorough, well-structured analysis (minimum 300 words) that connects all evidence.
2. 3–7 key insights as concise bullet points.
3. Notable gaps or contradictions in the evidence (can be empty list if none).

Be specific — cite sources and facts, not generic statements.\
"""

_MAX_CONTENT = 600
_MAX_CONTEXT = 400


def _fmt_findings(findings: list[dict]) -> str:
    if not findings:
        return "No web research findings available."
    lines = []
    for f in findings:
        lines.append(f"\n[{f['subtask_id']}] {f['subtask_description']}")
        for s in f.get("sources", [])[:2]:
            snippet = s.get("content", "")[:_MAX_CONTENT]
            lines.append(f"  URL: {s['url']}\n  {snippet}")
    return "\n".join(lines)


def _fmt_context(ctx: list[dict]) -> str:
    if not ctx:
        return "No additional context retrieved."
    return "\n---\n".join(c["content"][:_MAX_CONTEXT] for c in ctx[:6])


async def analyse_node(state: NexusState) -> dict:
    task_id = state["task_id"]
    logger.info("analysis_start", task_id=task_id)

    try:
        result = await call_structured(
            _PROMPT.format(
                goal=state.get("input_text") or "",
                subtasks="\n".join(f"- {s['description']}" for s in (state.get("subtasks") or [])),
                findings=_fmt_findings(state.get("research_findings") or []),
                context=_fmt_context(state.get("retrieved_context") or []),
            ),
            AnalysisOutput,
        )
        logger.info("analysis_done", task_id=task_id, insights=len(result.key_insights))
        return {"analysis_result": result.analysis, "key_insights": result.key_insights}

    except Exception as exc:
        logger.error("analysis_failed", task_id=task_id, error=str(exc))
        return {
            "analysis_result": "Analysis could not be completed due to an internal error.",
            "key_insights": [],
            "errors": (state.get("errors") or []) + [f"analyst: {exc}"],
        }
