from typing import Any

from pydantic import BaseModel

from app.schemas.graph import GraphOverview


class QualityRelation(BaseModel):
    relation_id: str
    relation_type: str
    status: str
    association_score: float
    confidence: float
    semantic_similarity: float
    evidence_support: float
    reason: str


class QualityEvent(BaseModel):
    event_id: str
    type: str
    timestamp: str
    payload: dict[str, Any]


class QualitySummaryResponse(BaseModel):
    overview: GraphOverview
    recent_relations: list[QualityRelation]
    recent_events: list[QualityEvent]
