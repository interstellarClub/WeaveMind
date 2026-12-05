from fastapi import APIRouter, Request, Response

from app.api.deps import CurrentUser, DatabaseSession, GraphStoreDep
from app.schemas.graph import (
    MergeNodesRequest,
    NodeActivityResponse,
    NodeCreate,
    NodeResponse,
    NodeRollbackRequest,
    NodeUpdate,
    RelationResponse,
    SplitNodeRequest,
)
from app.schemas.task import AITaskCreate, NodeActionCreate, TaskResponse
from app.schemas.topic import NodeTopicAssignment
from app.services.autonomy_service import AutonomyService
from app.services.graph_service import GraphService
from app.services.task_service import TaskService
from app.services.topic_service import TopicService

router = APIRouter(prefix="/nodes", tags=["nodes"])


def _service(
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> GraphService:
    return GraphService(
        graph_store,
        db,
        user,
        request_id=request.state.request_id,
    )


@router.post("", response_model=NodeResponse, status_code=201)
async def create_node(
    payload: NodeCreate,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> NodeResponse:
    graph = _service(request, db, user, graph_store)
    node = await graph.create_node(payload)
    await TopicService(graph).induce_for_node(node)
    await AutonomyService(db, user).activate_node(
        graph,
        node,
        queue_growth=True,
    )
    return await graph.get_node(node.node_id)


@router.get("", response_model=list[NodeResponse])
async def list_nodes(
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
    limit: int = 100,
    include_archived: bool = False,
) -> list[NodeResponse]:
    bounded_limit = min(max(limit, 1), 300)
    return await _service(request, db, user, graph_store).list_nodes(
        limit=bounded_limit,
        include_archived=include_archived,
    )


@router.get("/{node_id}", response_model=NodeResponse)
async def get_node(
    node_id: str,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> NodeResponse:
    return await _service(request, db, user, graph_store).get_node(node_id)


@router.patch("/{node_id}", response_model=NodeResponse)
async def update_node(
    node_id: str,
    payload: NodeUpdate,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> NodeResponse:
    graph = _service(request, db, user, graph_store)
    updated = await graph.update_node(node_id, payload)
    if any(
        value is not None
        for value in (payload.title, payload.content, payload.entity_tags)
    ):
        await TopicService(graph).induce_for_node(updated)
        await AutonomyService(db, user).activate_node(
            graph,
            updated,
            queue_growth=True,
        )
    return await graph.get_node(node_id)


@router.delete("/{node_id}", response_model=NodeResponse)
async def archive_node(
    node_id: str,
    request: Request,
    response: Response,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
    expected_version: int,
) -> NodeResponse:
    response.status_code = 200
    return await _service(request, db, user, graph_store).archive_node(node_id, expected_version)


@router.delete("/{node_id}/permanent", status_code=204)
async def delete_node(
    node_id: str,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
    expected_version: int,
) -> None:
    await _service(request, db, user, graph_store).delete_node(
        node_id, expected_version
    )


@router.get("/{node_id}/relations", response_model=list[RelationResponse])
async def node_relations(
    node_id: str,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> list[RelationResponse]:
    return await _service(request, db, user, graph_store).relations_for_node(node_id)


@router.post("/merge", response_model=NodeResponse)
async def merge_nodes(
    payload: MergeNodesRequest,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> NodeResponse:
    return await _service(request, db, user, graph_store).merge_nodes(payload)


@router.post("/{node_id}/split", response_model=list[NodeResponse], status_code=201)
async def split_node(
    node_id: str,
    payload: SplitNodeRequest,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> list[NodeResponse]:
    return await _service(request, db, user, graph_store).split_node(node_id, payload)


@router.post("/{node_id}/actions", response_model=TaskResponse, status_code=202)
async def node_action(
    node_id: str,
    payload: NodeActionCreate,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> TaskResponse:
    await _service(request, db, user, graph_store).get_node(node_id)
    task = await TaskService(db, user, request_id=request.state.request_id).create(
        AITaskCreate(
            input_text=payload.input_text,
            entrypoint="web",
            task_type=payload.action,
            context={"center_node_ids": [node_id]},
            options=payload.options,
        ),
        idempotency_key=None,
    )
    return task


@router.patch("/{node_id}/topics", response_model=NodeResponse)
async def assign_node_topics(
    node_id: str,
    payload: NodeTopicAssignment,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> NodeResponse:
    graph = _service(request, db, user, graph_store)
    return await TopicService(graph).assign_topics(node_id, payload)


@router.get("/{node_id}/activity", response_model=NodeActivityResponse)
async def node_activity(
    node_id: str,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> NodeActivityResponse:
    return await _service(request, db, user, graph_store).node_activity(node_id)


@router.post("/{node_id}/rollback", response_model=NodeResponse)
async def rollback_node(
    node_id: str,
    payload: NodeRollbackRequest,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> NodeResponse:
    return await _service(request, db, user, graph_store).rollback_node(
        node_id,
        payload,
    )
