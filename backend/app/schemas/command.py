from typing import Literal

from pydantic import BaseModel, Field


class QQCommandRequest(BaseModel):
    event_id: str
    account_id: str
    sender_open_id: str
    conversation_id: str
    action: Literal[
        "expand",
        "deepen",
        "critique",
        "fusion",
        "research",
        "interpret",
    ]
    targets: list[str] = Field(default_factory=list, max_length=5)
    original_text: str = Field(max_length=10_000)


class QQCommandResponse(BaseModel):
    accepted: bool
    reply: str
    action: str | None = None
    task_id: str | None = None
    node_ids: list[str] = Field(default_factory=list)
