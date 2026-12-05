from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.deps import CurrentUser, DatabaseSession, GraphStoreDep
from app.schemas.graph import (
    EvolutionFrame,
    GraphCommunities,
    GraphOverview,
    NodeResponse,
    RelationResponse,
    SubgraphResponse,
)
from app.services.event_service import EventService
from app.services.graph_service import GraphService

router = APIRouter(prefix="/graph", tags=["graph"])


def service(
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


@router.get("/overview", response_model=GraphOverview)
async def overview(
    request: Request, db: DatabaseSession, user: CurrentUser, graph_store: GraphStoreDep
) -> GraphOverview:
    return await service(request, db, user, graph_store).overview()


@router.get("/full", response_model=SubgraphResponse)
async def full_graph(
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> SubgraphResponse:
    return await service(request, db, user, graph_store).full_graph()


@router.get("/subgraph", response_model=SubgraphResponse)
async def subgraph(
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
    center_node_id: str,
    depth: Annotated[int, Query(ge=0, le=3)] = 1,
    include_candidates: bool = True,
    relation_types: Annotated[list[str] | None, Query()] = None,
) -> SubgraphResponse:
    return await service(request, db, user, graph_store).subgraph(
        center_node_id,
        depth=depth,
        include_candidates=include_candidates,
        relation_types=set(relation_types) if relation_types else None,
    )


@router.get("/communities", response_model=GraphCommunities)
async def communities(
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> GraphCommunities:
    return await service(request, db, user, graph_store).communities()


@router.get("/evolution", response_model=list[EvolutionFrame])
async def evolution(
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
    limit: int = 500,
) -> list[EvolutionFrame]:
    events = await EventService(db, user_id=user.id).list_after(
        0,
        min(max(limit, 1), 1000),
    )
    graph = service(request, db, user, graph_store)
    initial = await graph.full_graph()
    nodes = {node.node_id: node for node in initial.nodes}
    relations = {relation.relation_id: relation for relation in initial.relations}
    frames: list[EvolutionFrame] = []
    for event in events:
        payload = event.payload
        raw_node = payload.get("node")
        raw_relation = payload.get("relation")
        if isinstance(raw_node, dict):
            node = NodeResponse.model_validate(raw_node)
            if node.status in {"archived", "rejected"}:
                nodes.pop(node.node_id, None)
            else:
                nodes[node.node_id] = node
        elif event.type == "node.deleted":
            nodes.pop(str(payload.get("node_id", "")), None)
        if isinstance(raw_relation, dict):
            relation = RelationResponse.model_validate(raw_relation)
            if relation.status in {"archived", "rejected"}:
                relations.pop(relation.relation_id, None)
            else:
                relations[relation.relation_id] = relation
        if not isinstance(raw_node, dict) and not isinstance(raw_relation, dict):
            continue
        frames.append(
            EvolutionFrame(
                sequence=event.sequence,
                timestamp=event.timestamp,
                event_type=event.type,
                summary=_evolution_summary(event.type, payload),
                nodes=list(nodes.values()),
                relations=list(relations.values()),
            )
        )
    return frames


def _evolution_summary(event_type: str, payload: dict) -> str:
    node = payload.get("node")
    relation = payload.get("relation")
    if isinstance(node, dict):
        return f"{event_type}：{node.get('title', '未命名节点')}"
    if isinstance(relation, dict):
        return f"{event_type}：{relation.get('relation_type', '关系')}"
    return event_type
