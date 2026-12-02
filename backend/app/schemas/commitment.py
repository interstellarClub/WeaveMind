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
    created_at: datetime
    updated_at: datetime
