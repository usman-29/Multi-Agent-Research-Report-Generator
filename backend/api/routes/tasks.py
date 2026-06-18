from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, File, Form, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from backend.api.deps import DBSession
from backend.api.schemas.task import TaskListResponse, TaskResponse
from backend.api.ws_manager import manager
from backend.core.config import settings
from backend.core.exceptions import FileTooLargeError, TaskNotFoundError, UnsupportedFileTypeError
from backend.core.logging_config import get_logger
from backend.db.models.audit import AuditLog
from backend.db.models.task import Task, TaskStatus
from backend.guardrails.input import run_input_guardrail
from backend.guardrails.models import SecurityFlag

router = APIRouter()
logger = get_logger(__name__)

_MAX_BYTES = settings.MAX_FILE_SIZE_MB * 1024 * 1024


async def _save_upload(task_id: str, file: UploadFile) -> str:
    ext = Path(file.filename or "").suffix.lower()
    if ext not in settings.ALLOWED_EXTENSIONS:
        raise UnsupportedFileTypeError(file.filename or "unknown", settings.ALLOWED_EXTENSIONS)

    content = await file.read()
    if len(content) > _MAX_BYTES:
        raise FileTooLargeError(file.filename or "unknown", settings.MAX_FILE_SIZE_MB)

    dest_dir = Path(settings.UPLOAD_DIR) / task_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    safe_name = file.filename or f"{uuid.uuid4()}{ext}"
    dest = dest_dir / safe_name
    dest.write_bytes(content)
    return str(dest)


async def _execute_task(task_id: str) -> None:
    """Run the full agent graph for a task and persist results."""
    from backend.agents.graph import get_compiled_graph
    from backend.agents.state import NexusState
    from backend.db.session import AsyncSessionFactory

    # ── 1. Load task data and mark RUNNING ──────────────────────────────────
    task_input: dict = {}
    async with AsyncSessionFactory() as db:
        result = await db.execute(select(Task).where(Task.id == task_id))
        task = result.scalar_one_or_none()
        if not task:
            return
        task.status = TaskStatus.RUNNING
        await db.commit()
        raw_text = task.input_text or ""
        # Bug 7: URL/doc-only tasks have no text goal — synthesise a minimal one
        # so the planner receives something meaningful instead of an empty string.
        if not raw_text:
            parts: list[str] = []
            if task.input_urls:
                parts.append(f"{len(task.input_urls)} URL(s)")
            if task.input_document_paths:
                parts.append(f"{len(task.input_document_paths)} document(s)")
            raw_text = f"Analyse and summarise the provided {' and '.join(parts)}."
        task_input = {
            "input_text": raw_text,
            "input_document_paths": task.input_document_paths or [],
            "input_urls": task.input_urls or [],
        }

    await manager.send_event(task_id, "task_started", {"task_id": task_id})
    logger.info("task_running", task_id=task_id)

    # ── 2. Run the LangGraph ────────────────────────────────────────────────
    try:
        graph = get_compiled_graph()

        initial_state: NexusState = {
            "task_id": task_id,
            "messages": [],
            **task_input,
            "blocked": False,
            "block_reason": None,
            "subtasks": [],
            "current_subtask_index": 0,
            "research_findings": [],
            "retrieved_context": [],
            "analysis_result": "",
            "key_insights": [],
            "report_sections": {},
            "evaluation_score": 0.0,
            "evaluation_feedback": "",
            "revision_count": 0,
            "report_path": None,
            "result_summary": None,
            "iteration_counts": {},
            "errors": [],
            "audit_log": [],
            "status": "running",
        }

        config = {"recursion_limit": settings.GRAPH_RECURSION_LIMIT}
        final_state: dict = {}

        async for chunk in graph.astream(initial_state, config=config):
            for node_name, updates in chunk.items():
                final_state.update(updates)
                # Persist a TaskEvent for each completed node
                async with AsyncSessionFactory() as db:
                    from backend.db.models.task import TaskEvent
                    db.add(TaskEvent(
                        task_id=task_id,
                        event_type="node_completed",
                        agent_name=node_name,
                        message=f"{node_name} finished",
                    ))
                    await db.commit()
                await manager.send_event(task_id, "node_completed", {"node": node_name})

        # ── 3. Persist final results ─────────────────────────────────────────
        # Bug 1: honour the status render_node sets ("failed" when PDF render
        # raises) instead of hardcoding COMPLETED unconditionally.
        graph_status = final_state.get("status", "completed")
        db_status = TaskStatus.FAILED if graph_status == "failed" else TaskStatus.COMPLETED

        async with AsyncSessionFactory() as db:
            result = await db.execute(select(Task).where(Task.id == task_id))
            task = result.scalar_one()
            task.status = db_status
            task.result_summary = final_state.get("result_summary")
            task.report_path = final_state.get("report_path")
            if final_state.get("errors"):
                task.error = "; ".join(final_state["errors"])
            await db.commit()

        if db_status == TaskStatus.FAILED:
            await manager.send_event(
                task_id,
                "task_failed",
                {"error": final_state.get("errors", ["render failed"])[-1]},
            )
            logger.error("task_render_failed", task_id=task_id)
        else:
            await manager.send_event(
                task_id,
                "task_completed",
                {
                    "result_summary": final_state.get("result_summary"),
                    "report_ready": bool(final_state.get("report_path")),
                },
            )
            logger.info("task_completed", task_id=task_id)

    except Exception as exc:
        logger.error("task_failed", task_id=task_id, error=str(exc))
        async with AsyncSessionFactory() as db:
            result = await db.execute(select(Task).where(Task.id == task_id))
            task = result.scalar_one_or_none()
            if task:
                task.status = TaskStatus.FAILED
                task.error = str(exc)
                await db.commit()
        await manager.send_event(task_id, "task_failed", {"error": str(exc)})


@router.post("/", response_model=TaskResponse, status_code=201)
async def create_task(
    db: DBSession,
    background_tasks: BackgroundTasks,
    text: Annotated[str | None, Form(max_length=5000)] = None,
    urls: Annotated[str, Form()] = "[]",
    documents: Annotated[list[UploadFile], File()] = [],
) -> TaskResponse:
    parsed_urls: list[str] = json.loads(urls)

    if not text and not parsed_urls and not documents:
        from fastapi import HTTPException
        raise HTTPException(status_code=422, detail="Provide at least a text query, a URL, or a document.")

    task_id = str(uuid.uuid4())
    doc_paths: list[str] = []
    for doc in documents:
        doc_paths.append(await _save_upload(task_id, doc))

    report = await run_input_guardrail(text or "", task_id)

    if report.blocked:
        task = Task(
            id=task_id,
            status=TaskStatus.BLOCKED,
            input_text=text,
            input_document_paths=doc_paths,
            input_urls=parsed_urls,
            error=report.rationale,
        )
        db.add(task)
        db.add(AuditLog(
            task_id=task_id,
            stage=report.stage,
            flag=report.flag.value,
            blocked=True,
            matched_patterns=report.matched_patterns,
            rationale=report.rationale,
        ))
        await db.commit()
        result = await db.execute(
            select(Task).where(Task.id == task_id).options(selectinload(Task.events))
        )
        task = result.scalar_one()
        logger.info("task_blocked", task_id=task_id, flag=report.flag.value)
        return TaskResponse.model_validate(task)

    task = Task(
        id=task_id,
        status=TaskStatus.PENDING,
        input_text=text,
        input_document_paths=doc_paths,
        input_urls=parsed_urls,
    )
    db.add(task)
    await db.commit()

    # Re-query with eager-loaded relationships so model_validate doesn't trigger lazy loads
    result = await db.execute(
        select(Task).where(Task.id == task_id).options(selectinload(Task.events))
    )
    task = result.scalar_one()

    background_tasks.add_task(_execute_task, task_id)
    logger.info("task_created", task_id=task_id)
    return TaskResponse.model_validate(task)


@router.get("/", response_model=TaskListResponse)
async def list_tasks(
    db: DBSession,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> TaskListResponse:
    total = (await db.execute(select(func.count()).select_from(Task))).scalar_one()
    rows = (await db.execute(
        select(Task)
        .options(selectinload(Task.events))
        .order_by(Task.created_at.desc())
        .offset(offset)
        .limit(limit)
    )).scalars().all()
    return TaskListResponse(total=total, items=[TaskResponse.model_validate(t) for t in rows])


@router.get("/{task_id}", response_model=TaskResponse)
async def get_task(task_id: str, db: DBSession) -> TaskResponse:
    result = await db.execute(
        select(Task).where(Task.id == task_id).options(selectinload(Task.events))
    )
    task = result.scalar_one_or_none()
    if not task:
        raise TaskNotFoundError(task_id)
    return TaskResponse.model_validate(task)


@router.delete("/{task_id}", status_code=204)
async def delete_task(task_id: str, db: DBSession) -> None:
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise TaskNotFoundError(task_id)
    await db.delete(task)
    await db.commit()


@router.get("/{task_id}/report")
async def download_report(task_id: str, db: DBSession) -> FileResponse:
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise TaskNotFoundError(task_id)
    if not task.report_path or not Path(task.report_path).exists():
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Report not yet generated for this task.")
    return FileResponse(
        path=task.report_path,
        media_type="application/pdf",
        filename=f"nexus_report_{task_id}.pdf",
    )
