from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.domain.nodes import NodeStatus, NodeType
from app.domain.privacy import PrivacyLevel
from app.domain.relations import RelationStatus, RelationType
from app.schemas.material import MaterialReference


class NodeCreate(BaseModel):
    type: NodeType
    title: str = Field(min_length=1, max_length=300)
    content: str = Field(min_length=1)
    content_summary: str = Field(default="", max_length=2000)
    entity_tags: list[str] = Field(default_factory=list)
    language: str = Field(default="zh", min_length=2, max_length=32)
    status: NodeStatus = NodeStatus.PROMOTED
    origin: str = Field(default="user", max_length=40)
    generation_depth: int = Field(default=0, ge=0, le=20)
    privacy_level: PrivacyLevel = PrivacyLevel.L1
    quality_score: float = Field(default=0.5, ge=0, le=1)
    value_score: float = Field(default=0.5, ge=0, le=1)
    novelty_score: float = Field(default=0.5, ge=0, le=1)
    topic_fit_score: float = Field(default=0.5, ge=0, le=1)
    manual_override: bool = False
    status_reason: str = Field(default="", max_length=1000)
    evidence_count: int = Field(default=0, ge=0)
    attributes: dict[str, Any] = Field(default_factory=dict)
    topic_key: str | None = Field(default=None, max_length=160)
    topic_aliases: list[str] = Field(default_factory=list)
    topic_stability: float = Field(default=0.5, ge=0, le=1)
    induction_source: str | None = Field(default=None, max_length=40)
    display_color: str | None = Field(default=None, max_length=32)
    display_pinned: bool = False
    source_ids: list[str] = Field(default_factory=list)
    material_ids: list[str] = Field(default_factory=list)
    layout_x: float | None = None
    layout_y: float | None = None

    @model_validator(mode="after")
    def validate_manual_status(self) -> "NodeCreate":
        if self.status not in {NodeStatus.ACTIVE, NodeStatus.STAGED, NodeStatus.PROMOTED}:
            raise ValueError("user-created nodes may only start as active, staged or promoted")
        return self


class NodeUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    content: str | None = Field(default=None, min_length=1)
    content_summary: str | None = Field(default=None, max_length=2000)
    type: NodeType | None = None
    entity_tags: list[str] | None = None
    language: str | None = Field(default=None, min_length=2, max_length=32)
    origin: str | None = Field(default=None, max_length=40)
    generation_depth: int | None = Field(default=None, ge=0, le=20)
    privacy_level: PrivacyLevel | None = None
    quality_score: float | None = Field(default=None, ge=0, le=1)
    value_score: float | None = Field(default=None, ge=0, le=1)
    novelty_score: float | None = Field(default=None, ge=0, le=1)
    topic_fit_score: float | None = Field(default=None, ge=0, le=1)
    manual_override: bool | None = None
    status_reason: str | None = Field(default=None, max_length=1000)
    evidence_count: int | None = Field(default=None, ge=0)
    attributes: dict[str, Any] | None = None
    topic_key: str | None = Field(default=None, max_length=160)
    topic_aliases: list[str] | None = None
    member_count: int | None = Field(default=None, ge=0)
    topic_stability: float | None = Field(default=None, ge=0, le=1)
    induction_source: str | None = Field(default=None, max_length=40)
    display_color: str | None = Field(default=None, max_length=32)
    display_pinned: bool | None = None
    layout_x: float | None = None
    layout_y: float | None = None
    expected_version: int = Field(ge=1)
    change_reason: str | None = Field(default=None, max_length=1000)


class NodeResponse(BaseModel):
    node_id: str
    owner_id: str
    schema_version: int = 2
    type: NodeType
    language: str = "zh"
    title: str
    content: str
    content_summary: str
    entity_tags: list[str]
    status: NodeStatus
    origin: str = "user"
    generation_depth: int = 0
    privacy_level: PrivacyLevel
    quality_score: float = 0.5
    value_score: float = 0.5
    novelty_score: float = 0.5
    topic_fit_score: float = 0.5
    manual_override: bool = False
    status_reason: str = ""
    primary_source_id: str | None = None
    source_count: int = 0
    evidence_count: int = 0
    source_ids: list[str]
    material_refs: list[MaterialReference] = Field(default_factory=list)
    embedding_model: str
    content_hash: str | None = None
    simhash64: int | None = None
    fingerprint_version: str | None = None
    created_at: datetime
    updated_at: datetime
    version: int
    created_by: str
    updated_by: str | None = None
    last_manual_edit_at: datetime | None = None
    manual_edit_count: int = 0
    attributes: dict[str, Any] = Field(default_factory=dict)
    topic_key: str | None = None
    topic_aliases: list[str] = Field(default_factory=list)
    member_count: int = 0
    topic_stability: float = 0.5
    induction_source: str | None = None
    layout_x: float | None = None
    layout_y: float | None = None
    display_color: str | None = None
    display_pinned: bool = False


class RelationCreate(BaseModel):
    source_node_id: str
    target_node_id: str
    relation_type: RelationType
    reason: str = Field(default="", max_length=4000)
    evidence_refs: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.5, ge=0, le=1)
    association_score: float = Field(default=0.5, ge=0, le=1)
    semantic_similarity: float = Field(default=0.0, ge=0, le=1)
    lexical_similarity: float = Field(default=0.0, ge=0, le=1)
    topic_cohesion: float = Field(default=0.0, ge=0, le=1)
    evidence_support: float = Field(default=0.0, ge=0, le=1)
    graph_support: float = Field(default=0.0, ge=0, le=1)
    model_confidence: float = Field(default=0.0, ge=0, le=1)
    contradiction_penalty: float = Field(default=0.0, ge=0, le=1)
    score_version: str = "relation-score-v2"
    calibration_version: str = "heuristic-v1"
    origin: str = Field(default="manual", max_length=40)
    manual_override: bool = False
    status: RelationStatus = RelationStatus.ACTIVE

    @model_validator(mode="after")
    def nodes_must_differ(self) -> "RelationCreate":
        if self.source_node_id == self.target_node_id:
            raise ValueError("a relation must connect two different nodes")
        if self.status not in {
            RelationStatus.ACTIVE,
            RelationStatus.STAGED,
            RelationStatus.QUARANTINED,
        }:
            raise ValueError("new relations must start as active, staged or quarantined")
        return self


class RelationUpdate(BaseModel):
    source_node_id: str | None = None
    target_node_id: str | None = None
    relation_type: RelationType | None = None
    reason: str | None = Field(default=None, max_length=4000)
    evidence_refs: list[str] | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    manual_override: bool | None = None
    origin: str | None = Field(default=None, max_length=40)
    expected_version: int = Field(ge=1)
    change_reason: str | None = Field(default=None, max_length=1000)


class RelationResponse(BaseModel):
    relation_id: str
    source_node_id: str
    target_node_id: str
    relation_type: RelationType
    status: RelationStatus
    confidence: float
    association_score: float = 0.0
    semantic_similarity: float = 0.0
    lexical_similarity: float = 0.0
    topic_cohesion: float = 0.0
    evidence_support: float = 0.0
    graph_support: float = 0.0
    model_confidence: float = 0.0
    contradiction_penalty: float = 0.0
    score_version: str = "relation-score-v2"
    calibration_version: str = "heuristic-v1"
    origin: str = "automatic"
    manual_override: bool = False
    activity_weight: float
    evidence_refs: list[str]
    reason: str
    created_by: str
    created_at: datetime
    updated_at: datetime
    version: int


class MergeNodesRequest(BaseModel):
    primary_node_id: str
    duplicate_node_ids: list[str] = Field(min_length=1)
    title: str | None = Field(default=None, min_length=1, max_length=300)
    content: str | None = Field(default=None, min_length=1)
    reason: str = Field(default="合并重复节点", max_length=1000)


class SplitNodePart(BaseModel):
    type: NodeType
    title: str = Field(min_length=1, max_length=300)
    content: str = Field(min_length=1)
    content_summary: str = Field(default="", max_length=2000)
    entity_tags: list[str] = Field(default_factory=list)
    privacy_level: PrivacyLevel = PrivacyLevel.L1


class SplitNodeRequest(BaseModel):
    parts: list[SplitNodePart] = Field(min_length=2)
    reason: str = Field(default="拆分复合观点", max_length=1000)


class SubgraphResponse(BaseModel):
    nodes: list[NodeResponse]
    relations: list[RelationResponse]
    depth: int


class GraphOverview(BaseModel):
    node_count: int
    relation_count: int
    pending_nodes: int
    pending_relations: int


class GraphCommunity(BaseModel):
    community_id: str
    node_ids: list[str]
    size: int
    top_tags: list[str]


class GraphCommunities(BaseModel):
    communities: list[GraphCommunity]


class GovernanceDecision(BaseModel):
    decision: str
    reason: str | None = Field(default=None, max_length=1000)
    expected_version: int = Field(ge=1)


class GovernancePending(BaseModel):
    nodes: list[NodeResponse]
    relations: list[RelationResponse]


class NodeVersionResponse(BaseModel):
    version_id: str
    version: int
    snapshot: dict[str, Any]
    change_reason: str | None
    created_by: str
    created_at: datetime


class NodeActivityResponse(BaseModel):
    versions: list[NodeVersionResponse]
    sources: list[dict[str, Any]]
    tasks: list[dict[str, Any]]
    reports: list[dict[str, Any]]


class NodeRollbackRequest(BaseModel):
    version_id: str
    expected_version: int = Field(ge=1)
    reason: str = Field(default="回滚节点版本", max_length=1000)


class RelationVersionResponse(BaseModel):
    version_id: str
    version: int
    snapshot: dict[str, Any]
    change_reason: str | None
    created_by: str
    created_at: datetime


class EvolutionFrame(BaseModel):
    sequence: int
    timestamp: datetime
    event_type: str
    summary: str
    nodes: list[NodeResponse]
    relations: list[RelationResponse]
