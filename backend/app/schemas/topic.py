from pydantic import BaseModel, Field

from app.schemas.graph import NodeResponse


class TopicResolveRequest(BaseModel):
    topic: str = Field(min_length=1, max_length=300)
    description: str = Field(default="", max_length=4000)
    link_existing: bool = True
    max_links: int = Field(default=10, ge=0, le=50)


class TopicResolveResponse(BaseModel):
    topic: NodeResponse
    reused: bool
    linked_node_ids: list[str]
