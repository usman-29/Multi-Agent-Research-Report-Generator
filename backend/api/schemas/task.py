from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class TaskStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"


class TaskEventResponse(BaseModel):
    id: str
    event_type: str
    agent_name: str | None
    message: str | None
    event_metadata: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class TaskResponse(BaseModel):
    id: str
    status: TaskStatus
    input_text: str | None
    input_document_paths: list[str]
    input_urls: list[str]
    result_summary: str | None
    report_path: str | None
    error: str | None
    task_metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    events: list[TaskEventResponse] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class TaskListResponse(BaseModel):
    total: int
    items: list[TaskResponse]
