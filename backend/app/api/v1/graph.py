from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.deps import CurrentUser, DatabaseSession, GraphStoreDep
from app.schemas.graph import GraphCommunities, GraphOverview, SubgraphResponse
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
