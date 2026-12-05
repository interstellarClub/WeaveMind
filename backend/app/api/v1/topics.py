from fastapi import APIRouter, Request

from app.api.deps import CurrentUser, DatabaseSession, GraphStoreDep
from app.domain.nodes import NodeType
from app.schemas.graph import NodeResponse
from app.schemas.topic import (
    TopicDetailResponse,
    TopicMergeRequest,
    TopicResolveRequest,
    TopicResolveResponse,
    TopicUpdateRequest,
)
from app.services.graph_service import GraphService
from app.services.topic_service import TopicService

router = APIRouter(prefix="/topics", tags=["topics"])


@router.get("", response_model=list[NodeResponse])
async def list_topics(
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> list[NodeResponse]:
    graph = GraphService(
        graph_store,
        db,
        user,
        request_id=request.state.request_id,
    )
    return [
        node
        for node in await graph.list_nodes(limit=300)
        if node.type == NodeType.TOPIC_ROOT
    ]


@router.post("/resolve", response_model=TopicResolveResponse)
async def resolve_topic(
    payload: TopicResolveRequest,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> TopicResolveResponse:
    graph = GraphService(
        graph_store,
        db,
        user,
        request_id=request.state.request_id,
    )
    return await TopicService(graph).resolve(
        topic=payload.topic,
        description=payload.description,
        link_existing=payload.link_existing,
        max_links=payload.max_links,
        induction_source=payload.induction_source,
    )


@router.get("/{topic_id}", response_model=TopicDetailResponse)
async def get_topic(
    topic_id: str,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> TopicDetailResponse:
    graph = GraphService(
        graph_store,
        db,
        user,
        request_id=request.state.request_id,
    )
    return await TopicService(graph).detail(topic_id)


@router.patch("/{topic_id}", response_model=NodeResponse)
async def update_topic(
    topic_id: str,
    payload: TopicUpdateRequest,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> NodeResponse:
    graph = GraphService(
        graph_store,
        db,
        user,
        request_id=request.state.request_id,
    )
    return await TopicService(graph).update_topic(topic_id, payload)


@router.post("/{topic_id}/merge", response_model=TopicDetailResponse)
async def merge_topic(
    topic_id: str,
    payload: TopicMergeRequest,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> TopicDetailResponse:
    graph = GraphService(
        graph_store,
        db,
        user,
        request_id=request.state.request_id,
    )
    resolved = payload.model_copy(update={"source_topic_id": topic_id})
    return await TopicService(graph).merge_topics(resolved)
