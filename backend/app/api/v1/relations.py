from fastapi import APIRouter, Request

from app.api.deps import CurrentUser, DatabaseSession, GraphStoreDep
from app.schemas.graph import (
    RelationCreate,
    RelationResponse,
    RelationUpdate,
    RelationVersionResponse,
)
from app.services.graph_service import GraphService

router = APIRouter(prefix="/relations", tags=["relations"])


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


@router.post("", response_model=RelationResponse, status_code=201)
async def create_relation(
    payload: RelationCreate,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> RelationResponse:
    return await _service(request, db, user, graph_store).create_relation(payload)


@router.get("/{relation_id}", response_model=RelationResponse)
async def get_relation(
    relation_id: str,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> RelationResponse:
    return await _service(request, db, user, graph_store).get_relation(relation_id)


@router.patch("/{relation_id}", response_model=RelationResponse)
async def update_relation(
    relation_id: str,
    payload: RelationUpdate,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> RelationResponse:
    return await _service(request, db, user, graph_store).update_relation(relation_id, payload)


@router.delete("/{relation_id}", response_model=RelationResponse)
async def reject_relation(
    relation_id: str,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
    expected_version: int,
) -> RelationResponse:
    return await _service(request, db, user, graph_store).reject_relation(
        relation_id, expected_version
    )


@router.get(
    "/{relation_id}/history",
    response_model=list[RelationVersionResponse],
)
async def relation_history(
    relation_id: str,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> list[RelationVersionResponse]:
    return await _service(request, db, user, graph_store).relation_history(
        relation_id
    )
