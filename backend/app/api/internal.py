import hmac
from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.api.deps import DatabaseSession, GraphStoreDep
from app.core.config import get_settings
from app.repositories.sql.models import Job, User
from app.schemas.graph import (
    NodeCreate,
    NodeResponse,
    RelationCreate,
    RelationResponse,
    SubgraphResponse,
)
from app.services.graph_service import GraphService

router = APIRouter()


def require_internal_token(
    x_internal_token: str = Header(default="", alias="X-Internal-Token"),
) -> None:
    expected = get_settings().internal_api_token
    if not hmac.compare_digest(x_internal_token, expected):
        raise HTTPException(status_code=401, detail="内部服务凭据无效")


class GraphCommandRequest(BaseModel):
    user_id: str
    command: Literal["create_node", "create_relation"]
    payload: dict[str, Any]


class TaskHeartbeatRequest(BaseModel):
    worker_id: str


async def _get_user(db: DatabaseSession, user_id: str) -> User:
    user = await db.scalar(select(User).where(User.id == user_id, User.status == "active"))
    if user is None:
        raise HTTPException(status_code=404, detail="任务所属用户不存在")
    return user


@router.post(
    "/graph/commands",
    response_model=NodeResponse | RelationResponse,
    dependencies=[Depends(require_internal_token)],
)
async def graph_command(
    body: GraphCommandRequest,
    request: Request,
    db: DatabaseSession,
    graph_store: GraphStoreDep,
) -> NodeResponse | RelationResponse:
    user = await _get_user(db, body.user_id)
    service = GraphService(
        graph_store,
        db,
        user,
        request_id=request.state.request_id,
    )
    if body.command == "create_node":
        return await service.create_node(NodeCreate.model_validate(body.payload))
    return await service.create_relation(RelationCreate.model_validate(body.payload))


@router.get(
    "/graph/context",
    response_model=SubgraphResponse,
    dependencies=[Depends(require_internal_token)],
)
async def graph_context(
    request: Request,
    db: DatabaseSession,
    graph_store: GraphStoreDep,
    user_id: str,
    node_id: str,
    depth: int = Query(default=1, ge=0, le=2),
) -> SubgraphResponse:
    user = await _get_user(db, user_id)
    return await GraphService(
        graph_store,
        db,
        user,
        request_id=request.state.request_id,
    ).subgraph(node_id, depth=depth, include_candidates=True)


@router.post(
    "/tasks/{task_id}/heartbeat",
    dependencies=[Depends(require_internal_token)],
)
async def task_heartbeat(
    task_id: str,
    body: TaskHeartbeatRequest,
    db: DatabaseSession,
) -> dict[str, bool]:
    job = await db.scalar(select(Job).where(Job.id == task_id))
    if job is None or job.lease_owner != body.worker_id:
        raise HTTPException(status_code=409, detail="任务租约不属于该 Worker")
    from datetime import UTC, datetime, timedelta

    now = datetime.now(UTC)
    job.heartbeat_at = now
    job.lease_until = now + timedelta(seconds=60)
    await db.commit()
    return {"ok": True}
