from datetime import datetime

from pydantic import BaseModel, Field


class GrowthPolicyResponse(BaseModel):
    max_nodes_per_run: int = Field(ge=1, le=3)
    max_relations_per_run: int = Field(ge=0, le=5)
    max_autonomous_depth: int = Field(ge=0, le=1)
    max_user_depth: int = Field(ge=1, le=2)
    min_association_score: float = Field(ge=0, le=1)
    min_value_score: float = Field(ge=0, le=1)
    max_redundancy: float = Field(ge=0, le=1)
    daily_node_limit: int = Field(ge=1, le=100)
    daily_topic_node_limit: int = Field(ge=1, le=30)
    node_cooldown_hours: int = Field(ge=1, le=168)
    topic_cooldown_hours: int = Field(ge=1, le=72)
    max_direct_children: int = Field(ge=1, le=20)
    quality_pause_threshold: float = Field(ge=0, le=1)
    inactive_archive_days: int = Field(ge=1, le=365)


class GrowthPolicyUpdate(BaseModel):
    max_nodes_per_run: int | None = Field(default=None, ge=1, le=3)
    max_relations_per_run: int | None = Field(default=None, ge=0, le=5)
    max_autonomous_depth: int | None = Field(default=None, ge=0, le=1)
    max_user_depth: int | None = Field(default=None, ge=1, le=2)
    min_association_score: float | None = Field(default=None, ge=0, le=1)
    min_value_score: float | None = Field(default=None, ge=0, le=1)
    max_redundancy: float | None = Field(default=None, ge=0, le=1)
    daily_node_limit: int | None = Field(default=None, ge=1, le=100)
    daily_topic_node_limit: int | None = Field(default=None, ge=1, le=30)
    node_cooldown_hours: int | None = Field(default=None, ge=1, le=168)
    topic_cooldown_hours: int | None = Field(default=None, ge=1, le=72)
    max_direct_children: int | None = Field(default=None, ge=1, le=20)
    quality_pause_threshold: float | None = Field(default=None, ge=0, le=1)
    inactive_archive_days: int | None = Field(default=None, ge=1, le=365)


class GrowthStatusResponse(BaseModel):
    policy: GrowthPolicyResponse
    node_count: int
    topic_count: int
    relation_count: int
    queued_tasks: int
    paused: bool


class GrowthSuppressionResponse(BaseModel):
    id: str
    task_id: str | None
    center_node_id: str
    topic_id: str | None
    title: str
    content: str
    content_hash: str | None
    reason: str
    association_score: float
    confidence: float
    value_score: float
    contradiction_penalty: float
    score_version: str
    calibration_version: str
    model_versions: dict
    prompt_version: str | None
    status: str
    created_at: datetime
