from fastapi import APIRouter, Request

from app.api.deps import CurrentUser, DatabaseSession, GraphStoreDep
from app.schemas.growth import (
    GrowthPolicyResponse,
    GrowthPolicyUpdate,
    GrowthStatusResponse,
    GrowthSuppressionResponse,
)
from app.services.graph_service import GraphService
from app.services.growth_service import GrowthService

router = APIRouter(prefix="/growth", tags=["growth"])


def _service(request: Request, db: DatabaseSession, user: CurrentUser, store: GraphStoreDep):
    graph = GraphService(store, db, user, request_id=request.state.request_id)
    return GrowthService(db, graph, user)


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


@router.post("/pause", response_model=GrowthPolicyResponse)
async def pause_growth(
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> GrowthPolicyResponse:
    policy = await _service(request, db, user, graph_store).pause()
    return GrowthPolicyResponse.model_validate(policy.__dict__)


@router.post("/resume", response_model=GrowthPolicyResponse)
async def resume_growth(
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> GrowthPolicyResponse:
    policy = await _service(request, db, user, graph_store).resume()
    return GrowthPolicyResponse.model_validate(policy.__dict__)


@router.get("/suppressed", response_model=list[GrowthSuppressionResponse])
async def suppressed_growth(
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
    limit: int = 100,
    status: str = "suppressed",
) -> list[GrowthSuppressionResponse]:
    service = _service(request, db, user, graph_store)
    await service.archive_expired_suppressions()
    return [
        GrowthSuppressionResponse.model_validate(item, from_attributes=True)
        for item in await service.suppressed(limit=limit, status=status)
    ]
