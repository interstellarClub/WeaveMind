from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.events import EventResponse

TaskType = Literal["expand", "deepen", "critique", "fusion", "research"]


class AITaskCreate(BaseModel):
    input_text: str = Field(default="", max_length=10_000)
    entrypoint: Literal["web", "qq"] = "web"
    task_type: TaskType = "expand"
    context: dict[str, Any] = Field(default_factory=dict)
    options: dict[str, Any] = Field(default_factory=dict)


class NodeActionCreate(BaseModel):
    action: TaskType
    input_text: str = Field(default="", max_length=10_000)
    options: dict[str, Any] = Field(default_factory=dict)


class TaskStepResponse(BaseModel):
    id: str
    step_key: str
    agent_role: str
    status: str
    output_ref: dict[str, Any]
    retry_count: int
    started_at: datetime | None
    finished_at: datetime | None
    error_summary: str | None


class TaskResponse(BaseModel):
    id: str
    type: str
    status: str
    priority: int
    payload_json: dict[str, Any]
    result_json: dict[str, Any]
    retry_count: int
    max_retries: int
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    last_error_code: str | None
    last_error_summary: str | None
    steps: list[TaskStepResponse] = Field(default_factory=list)


class TaskDetail(TaskResponse):
    events: list[EventResponse] = Field(default_factory=list)
