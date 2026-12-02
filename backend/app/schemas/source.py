from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.domain.privacy import PrivacyLevel


class SourceCreateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=200_000)
    privacy_level: PrivacyLevel = PrivacyLevel.L1
    metadata: dict[str, Any] = Field(default_factory=dict)


class IngestionRunResponse(BaseModel):
    id: str
    node_id: str | None
    status: str
    pipeline_version: str
    error_code: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class SourceResponse(BaseModel):
    id: str
    channel: str
    event_id: str | None
    payload_hash: str
    media_refs: list[dict[str, Any]]
    raw_text: str
    channel_metadata: dict[str, Any]
    received_at: datetime
    created_at: datetime
    latest_run: IngestionRunResponse | None = None


class IngestionAccepted(BaseModel):
    source: SourceResponse
    accepted: Literal[True] = True


class RelationCandidate(BaseModel):
    target_node_id: str
    relation_type: str
    confidence: float
    reason: str
