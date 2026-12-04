from fastapi import APIRouter, Request

from app.api.deps import CurrentUser, DatabaseSession, GraphStoreDep
from app.schemas.growth import (
    GrowthPolicyResponse,
    GrowthPolicyUpdate,
    GrowthStatusResponse,
)
from app.services.graph_service import GraphService
from app.services.growth_service import GrowthService

router = APIRouter(prefix="/growth", tags=["growth"])


def _service(request: Request, db: DatabaseSession, user: CurrentUser, store: GraphStoreDep):
    graph = GraphService(store, db, user, request_id=request.state.request_id)
    return GrowthService(db, graph)


@router.get("/status", response_model=GrowthStatusResponse)
async def growth_status(
    request: Request, db: DatabaseSession, user: CurrentUser, graph_store: GraphStoreDep
) -> GrowthStatusResponse:
    return GrowthStatusResponse.model_validate(
        await _service(request, db, user, graph_store).status()
    )


@router.patch("/policy", response_model=GrowthPolicyResponse)
async def update_growth_policy(
    payload: GrowthPolicyUpdate,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> GrowthPolicyResponse:
    policy = await _service(request, db, user, graph_store).update_policy(
        payload.model_dump(exclude_none=True)
    )
    return GrowthPolicyResponse.model_validate(policy.__dict__)
