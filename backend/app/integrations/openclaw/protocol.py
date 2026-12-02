from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl


class MediaAttachment(BaseModel):
    media_id: str
    media_type: Literal["image", "audio", "video", "document"]
    filename: str
    mime_type: str
    temporary_ref: str


class QQChannelEvent(BaseModel):
    provider: Literal["qqbot"] = "qqbot"
    account_id: str
    event_id: str
    sender_open_id: str
    conversation_id: str
    conversation_type: Literal["c2c", "group"]
    message_type: Literal["text", "mixed"]
    text: str = ""
    attachments: list[MediaAttachment] = Field(default_factory=list)
    received_at: datetime


class ChannelAccepted(BaseModel):
    accepted: bool = True
    source_id: str
    task_id: str
    task_url: HttpUrl

