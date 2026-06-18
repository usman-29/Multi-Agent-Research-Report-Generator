"""
Evaluator node — quality-gates the report before PDF rendering.
Scores 0.0–1.0. Passes at >= PASS_SCORE or when revision cap is hit.
Writes: evaluation_score, evaluation_feedback, revision_count.
"""
from backend.agents.helpers import call_structured
from backend.agents.schemas import EvaluationOutput
from backend.agents.state import NexusState
from backend.core.config import settings
from backend.core.logging_config import get_logger
# Bug 9 fix: import the single source of truth instead of duplicating the set.
from backend.guardrails.output import REQUIRED_SECTIONS

logger = get_logger("evaluator")

PASS_SCORE = 0.70
_REQUIRED = REQUIRED_SECTIONS

_PROMPT = """\
You are a research report quality evaluator.

Research goal: {goal}

Report sections:
{sections}

Score this report from 0.0 to 1.0 on these criteria:
1. Completeness — all required sections present and substantive (not filler text).
2. Relevance — content directly and specifically addresses the stated goal.
3. Evidence — claims backed by specific findings or data from the research.
4. Coherence — logical flow; sections connect and build on each other.
5. Actionability — recommendations are concrete, specific, and justified.

Pass threshold: {threshold}.
If score < {threshold}, write specific actionable feedback (what to fix, not just that it's bad).
If score >= {threshold}, set passed=true and feedback can be brief positive confirmation.\
"""


async def evaluate_node(state: NexusState) -> dict:
    task_id = state["task_id"]
    sections: dict = state.get("report_sections") or {}
    revision_count = state.get("revision_count") or 0

    # Hard cap — accept whatever we have to avoid infinite loop
    if revision_count >= settings.EVALUATOR_MAX_ITER:
        logger.warning("evaluator_cap_forcing_pass", task_id=task_id)
        return {
            "evaluation_score": PASS_SCORE,
            "evaluation_feedback": "Max revisions reached; accepting current report.",
            "revision_count": revision_count,
        }

    # Structural pre-check (no LLM needed for missing sections)
    missing = _REQUIRED - set(sections.keys())
    if missing:
        return {
            "evaluation_score": 0.0,
            "evaluation_feedback": f"Missing required sections: {', '.join(sorted(missing))}.",
            "revision_count": revision_count + 1,
        }

    sections_text = "\n\n".join(
        f"=== {k.upper()} ===\n{v[:800]}" for k, v in sections.items() if isinstance(v, str)
    )

    logger.info("evaluation_start", task_id=task_id, revision=revision_count)

    try:
        result = await call_structured(
            _PROMPT.format(
                goal=state.get("input_text") or "",
                sections=sections_text,
                threshold=PASS_SCORE,
            ),
            EvaluationOutput,
        )
        logger.info(
            "evaluation_done",
            task_id=task_id,
            score=result.score,
            passed=result.passed,
        )
        return {
            "evaluation_score": result.score,
            "evaluation_feedback": result.feedback,
            "revision_count": revision_count + (0 if result.passed else 1),
        }

    except Exception as exc:
        logger.error("evaluation_failed", task_id=task_id, error=str(exc))
        # Fail open — don't block rendering if the evaluator itself crashes
        return {
            "evaluation_score": PASS_SCORE,
            "evaluation_feedback": f"Evaluation error ({exc}); accepting report.",
            "revision_count": revision_count,
        }
