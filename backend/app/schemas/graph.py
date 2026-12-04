from datetime import datetime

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
    status: NodeStatus = NodeStatus.PROMOTED
    privacy_level: PrivacyLevel = PrivacyLevel.L1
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
    privacy_level: PrivacyLevel | None = None
    layout_x: float | None = None
    layout_y: float | None = None
    expected_version: int = Field(ge=1)
    change_reason: str | None = Field(default=None, max_length=1000)


class NodeResponse(BaseModel):
    node_id: str
    owner_id: str
    type: NodeType
    title: str
    content: str
    content_summary: str
    entity_tags: list[str]
    status: NodeStatus
    privacy_level: PrivacyLevel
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
    layout_x: float | None = None
    layout_y: float | None = None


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
    score_version: str = "relation-score-v1"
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
    relation_type: RelationType | None = None
    reason: str | None = Field(default=None, max_length=4000)
    evidence_refs: list[str] | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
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
    score_version: str = "relation-score-v1"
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
