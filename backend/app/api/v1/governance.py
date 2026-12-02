from fastapi import APIRouter, Request

from app.api.deps import CurrentUser, DatabaseSession, GraphStoreDep
from app.schemas.graph import (
    GovernanceDecision,
    GovernancePending,
    NodeResponse,
    RelationResponse,
)
from app.services.graph_service import GraphService

router = APIRouter(prefix="/governance", tags=["governance"])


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


@router.get("/pending", response_model=GovernancePending)
async def pending(
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> GovernancePending:
    return await _service(request, db, user, graph_store).pending()


@router.post("/nodes/{node_id}/decision", response_model=NodeResponse)
async def decide_node(
    node_id: str,
    payload: GovernanceDecision,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> NodeResponse:
    return await _service(request, db, user, graph_store).decide_node(
        node_id,
        decision=payload.decision,
        expected_version=payload.expected_version,
        reason=payload.reason,
    )


@router.post("/relations/{relation_id}/decision", response_model=RelationResponse)
async def decide_relation(
    relation_id: str,
    payload: GovernanceDecision,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> RelationResponse:
    return await _service(request, db, user, graph_store).decide_relation(
        relation_id,
        decision=payload.decision,
        expected_version=payload.expected_version,
        reason=payload.reason,
    )
