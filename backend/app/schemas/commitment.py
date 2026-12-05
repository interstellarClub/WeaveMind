from datetime import datetime

from pydantic import BaseModel, Field


class CommitmentCreate(BaseModel):
    description: str = Field(min_length=1, max_length=5000)
    due_at: datetime | None = None
    task_id: str | None = None


class CommitmentUpdate(BaseModel):
    description: str | None = Field(default=None, min_length=1, max_length=5000)
    due_at: datetime | None = None
    status: str | None = None


class CommitmentResponse(BaseModel):
    id: str
    user_id: str
    task_id: str | None
    description: str
    due_at: datetime | None
    status: str
    reminder_sent_at: datetime | None = None
    last_revisit_at: datetime | None = None
    revisit_count: int = 0
    last_revisit_note: str | None = None
    created_at: datetime
    updated_at: datetime


class CommitmentRevisitRequest(BaseModel):
    note: str = Field(min_length=1, max_length=5000)
    status: str = Field(default="in_progress", max_length=24)
