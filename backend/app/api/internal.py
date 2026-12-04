import hmac
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.api.deps import DatabaseSession, GraphStoreDep, SessionFactoryDep
from app.core.config import get_settings
from app.integrations.openclaw.protocol import QQChannelEvent
from app.repositories.sql.models import Job, User
from app.schemas.graph import (
    NodeCreate,
    NodeResponse,
    RelationCreate,
    RelationResponse,
    SubgraphResponse,
)
from app.services.graph_service import GraphService
from app.services.integration_service import IntegrationService
from app.services.source_service import process_pending_source
from app.services.topic_service import TopicService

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


class OutboxAckRequest(BaseModel):
    success: bool
    error: str | None = None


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
        node = await service.create_node(NodeCreate.model_validate(body.payload))
        await TopicService(service).resolve(
            topic=node.entity_tags[0] if node.entity_tags else node.title,
            link_existing=True,
        )
        return node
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


@router.post(
    "/channel-events/qq",
    dependencies=[Depends(require_internal_token)],
)
async def qq_channel_event(
    event: QQChannelEvent,
    background_tasks: BackgroundTasks,
    db: DatabaseSession,
    graph_store: GraphStoreDep,
    session_factory: SessionFactoryDep,
) -> dict[str, Any]:
    result = await IntegrationService(db).handle_qq_event(event)
    if result.paired:
        return {"accepted": True, "paired": True, "user_id": result.user.id}
    if result.source is None or result.run is None:
        raise HTTPException(status_code=500, detail="QQ 事件未生成来源")
    background_tasks.add_task(
        process_pending_source,
        result.source.id,
        result.user.id,
        graph_store,
        session_factory,
    )
    return {
        "accepted": True,
        "paired": False,
        "source_id": result.source.id,
        "task_id": result.run.id,
        "task_url": f"http://127.0.0.1:8000/api/v1/tasks/{result.run.id}",
    }


@router.get(
    "/outbox/claim",
    dependencies=[Depends(require_internal_token)],
)
async def claim_outbox(
    db: DatabaseSession,
    worker_id: str,
    limit: int = Query(default=20, ge=1, le=100),
) -> list[dict[str, Any]]:
    messages = await IntegrationService(db).claim_outbox(
        worker_id=worker_id,
        limit=limit,
    )
    return [IntegrationService.outbox_payload(message) for message in messages]


@router.post(
    "/outbox/{message_id}/ack",
    dependencies=[Depends(require_internal_token)],
)
async def acknowledge_outbox(
    message_id: str,
    body: OutboxAckRequest,
    db: DatabaseSession,
) -> dict[str, bool]:
    await IntegrationService(db).acknowledge_outbox(
        message_id,
        success=body.success,
        error=body.error,
    )
    return {"ok": True}
