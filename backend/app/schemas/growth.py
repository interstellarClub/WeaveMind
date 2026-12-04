from pydantic import BaseModel, Field


class GrowthPolicyResponse(BaseModel):
    max_nodes_per_run: int = Field(ge=1, le=3)
    max_relations_per_run: int = Field(ge=0, le=5)
    max_autonomous_depth: int = Field(ge=0, le=1)
    max_user_depth: int = Field(ge=1, le=2)
    min_association_score: float = Field(ge=0, le=1)
    min_value_score: float = Field(ge=0, le=1)
    max_redundancy: float = Field(ge=0, le=1)


class GrowthPolicyUpdate(BaseModel):
    max_nodes_per_run: int | None = Field(default=None, ge=1, le=3)
    max_relations_per_run: int | None = Field(default=None, ge=0, le=5)
    max_autonomous_depth: int | None = Field(default=None, ge=0, le=1)
    max_user_depth: int | None = Field(default=None, ge=1, le=2)
    min_association_score: float | None = Field(default=None, ge=0, le=1)
    min_value_score: float | None = Field(default=None, ge=0, le=1)
    max_redundancy: float | None = Field(default=None, ge=0, le=1)


class GrowthStatusResponse(BaseModel):
    policy: GrowthPolicyResponse
    node_count: int
    topic_count: int
    relation_count: int
    queued_tasks: int
