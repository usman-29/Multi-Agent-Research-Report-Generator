"""
Writer node — generates structured report sections from the analysis.
On revision passes, receives evaluation_feedback and addresses it.
Writes: report_sections (dict matching ReportSections schema).
"""
from backend.agents.helpers import call_structured, check_node_cap
from backend.agents.schemas import ReportSections
from backend.agents.state import NexusState
from backend.core.config import settings
from backend.core.logging_config import get_logger

logger = get_logger("writer")

_PROMPT = """\
You are a professional research report writer. Generate a comprehensive, \
well-structured research report based on the information below.

Research goal:
{goal}

Key insights:
{insights}

Full analysis:
{analysis}

Sources used:
{sources}

{revision_note}

Write each section with substance — minimum 150 words per section.

Sections required:
- executive_summary: 2–3 paragraphs covering goal, approach, and key conclusions.
- findings: Detailed findings organised by subtopic with specific evidence and data points.
- analysis: In-depth analysis, patterns discovered, comparisons, and broader implications.
- recommendations: 3–5 concrete, actionable recommendations with clear rationale.
- references: Plain list of source URLs (strings only, no markdown).\
"""


def _collect_sources(state: NexusState) -> list[str]:
    seen: set[str] = set()
    urls: list[str] = []
    for f in state.get("research_findings") or []:
        for s in f.get("sources") or []:
            url = s.get("url", "")
            if url and url not in seen:
                seen.add(url)
                urls.append(url)
    return urls


async def write_node(state: NexusState) -> dict:
    task_id = state["task_id"]
    revision_count = state.get("revision_count") or 0
    feedback = state.get("evaluation_feedback") or ""

    # Bug 4 fix: enforce per-node iteration cap using shared iteration_counts state.
    updated_counts = check_node_cap(state, "write", settings.WRITER_MAX_ITER)

    revision_note = ""
    if revision_count > 0 and feedback:
        revision_note = (
            f"REVISION REQUEST (attempt {revision_count}):\n"
            f"{feedback}\n"
            "Please address all points above in this revision."
        )

    logger.info("writing_start", task_id=task_id, revision=revision_count)

    sources = _collect_sources(state)

    try:
        result = await call_structured(
            _PROMPT.format(
                goal=state.get("input_text") or "",
                insights="\n".join(f"• {i}" for i in (state.get("key_insights") or [])),
                analysis=state.get("analysis_result") or "",
                sources="\n".join(sources) if sources else "No external sources.",
                revision_note=revision_note,
            ),
            ReportSections,
        )
        logger.info("writing_done", task_id=task_id)
        sections = result.model_dump()
        # Ensure references from research are included even if LLM missed them
        if not sections.get("references") and sources:
            sections["references"] = sources
        return {"report_sections": sections, "iteration_counts": updated_counts}

    except Exception as exc:
        logger.error("writing_failed", task_id=task_id, error=str(exc))
        # Bug 6 fix: explicitly clear report_sections on failure so the evaluator
        # does not re-evaluate stale sections from a previous (rejected) write
        # attempt and accidentally pass them through to render.
        return {
            "report_sections": {},
            "iteration_counts": updated_counts,
            "errors": (state.get("errors") or []) + [f"writer: {exc}"],
        }
