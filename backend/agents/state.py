from typing import Annotated, Any, TypedDict

from langgraph.graph.message import add_messages


class NexusState(TypedDict, total=False):
    # Identifiers
    task_id: str
    messages: Annotated[list, add_messages]

    # Raw inputs
    input_text: str
    input_document_paths: list[str]
    input_urls: list[str]

    # Guardrail
    input_security_flag: str
    blocked: bool
    block_reason: str | None

    # Planner output
    subtasks: list[dict[str, Any]]
    current_subtask_index: int

    # Research agent output
    research_findings: list[dict[str, Any]]

    # RAG agent output
    retrieved_context: list[dict[str, Any]]

    # Analyst output
    analysis_result: str
    key_insights: list[str]

    # Report writer output
    report_sections: dict[str, Any]

    # Evaluator output — drives revision loop (capped by EVALUATOR_MAX_ITER)
    evaluation_score: float
    evaluation_feedback: str
    revision_count: int

    # Final
    report_path: str | None
    result_summary: str | None

    # Tracking
    iteration_counts: dict[str, int]
    errors: list[str]
    audit_log: list[dict[str, Any]]
    status: str
