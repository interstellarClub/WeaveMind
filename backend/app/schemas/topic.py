from pydantic import BaseModel, Field

from app.schemas.graph import NodeResponse


class TopicResolveRequest(BaseModel):
    topic: str = Field(min_length=1, max_length=300)
    description: str = Field(default="", max_length=4000)
    link_existing: bool = True
    max_links: int = Field(default=10, ge=0, le=50)
    induction_source: str = Field(default="user", max_length=40)


class TopicResolveResponse(BaseModel):
    topic: NodeResponse
    reused: bool
    linked_node_ids: list[str]


class TopicMemberResponse(BaseModel):
    node: NodeResponse
    membership_role: str
    association_score: float
    confidence: float
    assigned_by: str


class TopicDetailResponse(BaseModel):
    topic: NodeResponse
    members: list[TopicMemberResponse]


class TopicUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=4000)
    aliases: list[str] | None = None
    quality_score: float | None = Field(default=None, ge=0, le=1)
    expected_version: int = Field(ge=1)
    reason: str = Field(default="人工调整主题", max_length=1000)


class TopicMergeRequest(BaseModel):
    source_topic_id: str
    target_topic_id: str
    reason: str = Field(default="合并相似主题", max_length=1000)


class NodeTopicAssignment(BaseModel):
    topic_ids: list[str] = Field(default_factory=list, max_length=3)
    expected_version: int = Field(ge=1)
    reason: str = Field(default="人工调整节点主题", max_length=1000)
