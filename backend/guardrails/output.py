import time
from typing import Any

from backend.core.logging_config import get_logger
from backend.guardrails.models import OutputGuardrailReport

AGENT_NAME = "output_guardrail"
logger = get_logger(AGENT_NAME)

REQUIRED_SECTIONS = {"executive_summary", "findings", "analysis", "recommendations"}


def _validate_report(report: dict[str, Any]) -> OutputGuardrailReport:
    issues: list[str] = []

    missing = REQUIRED_SECTIONS - set(report.keys())
    if missing:
        issues.append(f"Missing required sections: {', '.join(sorted(missing))}")

    for section, content in report.items():
        if isinstance(content, str) and len(content.strip()) < 50:
            issues.append(f"Section '{section}' is too short (< 50 chars).")

    refs = report.get("references")
    if refs is not None and (not isinstance(refs, list) or len(refs) == 0):
        issues.append("References section is empty or malformed.")

    return OutputGuardrailReport(
        valid=not issues,
        issues=issues,
        rationale="Schema validation passed." if not issues else f"{len(issues)} issue(s) found.",
    )


async def run_output_guardrail(
    report: dict[str, Any], task_id: str | None = None
) -> OutputGuardrailReport:
    start = time.time()
    try:
        result = _validate_report(report)
        logger.info(
            "output_guardrail_result",
            task_id=task_id,
            valid=result.valid,
            issue_count=len(result.issues),
            duration=round(time.time() - start, 3),
        )
        return result
    except Exception as exc:
        logger.error("output_guardrail_crashed", task_id=task_id, error=str(exc))
        return OutputGuardrailReport(
            valid=False,
            issues=[f"Output validation error: {exc}"],
            rationale="Internal validation error.",
        )
