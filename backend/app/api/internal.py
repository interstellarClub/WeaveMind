import difflib
import hmac
import time
from collections import defaultdict, deque
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.ai.command_router import interpret_qq_command
from app.api.deps import DatabaseSession, GraphStoreDep, SessionFactoryDep
from app.core.config import get_settings
from app.integrations.openclaw.protocol import QQChannelEvent
from app.repositories.sql.models import ChannelAccount, Job, User
from app.schemas.command import QQCommandRequest, QQCommandResponse
from app.schemas.graph import (
    NodeCreate,
    NodeResponse,
    RelationCreate,
    RelationResponse,
    SubgraphResponse,
)
from app.schemas.task import AITaskCreate
from app.services.graph_service import GraphService
from app.services.integration_service import IntegrationService
from app.services.model_audit_service import record_model_invocations
from app.services.source_service import process_pending_source
from app.services.task_service import TaskService
from app.services.topic_service import TopicService

router = APIRouter()
_RATE_WINDOW_SECONDS = 60
_RATE_LIMIT = 300
_request_windows: dict[str, deque[float]] = defaultdict(deque)


def require_internal_token(
    request: Request,
    x_internal_token: str = Header(default="", alias="X-Internal-Token"),
) -> None:
    expected = get_settings().internal_api_token
    if not hmac.compare_digest(x_internal_token, expected):
        raise HTTPException(status_code=401, detail="内部服务凭据无效")
    key = f"{request.client.host if request.client else 'local'}:{x_internal_token[:8]}"
    now = time.monotonic()
    window = _request_windows[key]
    while window and now - window[0] >= _RATE_WINDOW_SECONDS:
        window.popleft()
    if len(window) >= _RATE_LIMIT:
        raise HTTPException(status_code=429, detail="内部接口请求过于频繁")
    window.append(now)


class GraphCommandRequest(BaseModel):
    user_id: str
    command: Literal["create_node", "create_relation"]
    payload: dict[str, Any]


class TaskHeartbeatRequest(BaseModel):
    worker_id: str


class OutboxAckRequest(BaseModel):
    success: bool
    error: str | None = None


def _resolve_target(target: str, nodes: list[NodeResponse]) -> NodeResponse | None:
    normalized = target.strip().casefold()
    if not normalized:
        return None
    exact = sorted(
        (node for node in nodes if node.title.casefold() == normalized),
        key=lambda node: node.type.value == "TopicRoot",
    )
    if exact:
        return exact[0]
    ranked = sorted(
        nodes,
        key=lambda node: max(
            difflib.SequenceMatcher(None, normalized, node.title.casefold()).ratio(),
            1.0 if normalized in node.title.casefold() else 0.0,
        ),
        reverse=True,
    )
    if not ranked:
        return None
    score = max(
        difflib.SequenceMatcher(None, normalized, ranked[0].title.casefold()).ratio(),
        1.0 if normalized in ranked[0].title.casefold() else 0.0,
    )
    return ranked[0] if score >= 0.45 else None


@router.post(
    "/commands/qq",
    response_model=QQCommandResponse,
    dependencies=[Depends(require_internal_token)],
)
async def qq_command(
    body: QQCommandRequest,
    request: Request,
    db: DatabaseSession,
    graph_store: GraphStoreDep,
) -> QQCommandResponse:
    account = await db.scalar(
        select(ChannelAccount).where(
            ChannelAccount.channel == "qq",
            ChannelAccount.account_id == body.account_id,
            ChannelAccount.external_user_id == body.sender_open_id,
            ChannelAccount.status == "active",
        )
    )
    if account is None:
        return QQCommandResponse(
            accepted=False,
            reply="当前 QQ 尚未绑定 WeaveMind，请先在 Web 设置中生成绑定码。",
        )
    user = await db.scalar(select(User).where(User.id == account.user_id))
    if user is None or user.status != "active":
        return QQCommandResponse(accepted=False, reply="绑定的 WeaveMind 用户当前不可用。")
    graph = GraphService(
        graph_store,
        db,
        user,
        request_id=request.state.request_id,
    )
    nodes = await graph.list_nodes(limit=300)
    if body.action == "interpret":
        interpretation = await interpret_qq_command(
            body.original_text,
            [node.model_dump(mode="json") for node in nodes],
        )
        if interpretation.model_output is not None:
            await record_model_invocations(
                db,
                user_id=user.id,
                task_id=None,
                purpose="QQCommandRouter",
                privacy_level="L1",
                output=interpretation.model_output,
                prompt_version="qq-command-prompt-v2",
            )
            await db.commit()
        if not interpretation.understood or interpretation.action is None:
            return QQCommandResponse(
                accepted=False,
                reply=interpretation.reply or "无法理解该指令。",
            )
        action = interpretation.action
        target_texts = interpretation.targets
    else:
        action = body.action
        target_texts = body.targets
    resolved = []
    for target in target_texts:
        node = _resolve_target(target, nodes)
        if node is not None and all(item.node_id != node.node_id for item in resolved):
            resolved.append(node)
    minimum = 2 if action == "fusion" else 1
    if len(resolved) < minimum:
        return QQCommandResponse(
            accepted=False,
            reply="没有找到匹配的节点，请使用更完整的节点标题。",
        )
    task = await TaskService(db, user, request_id=request.state.request_id).create(
        AITaskCreate(
            input_text=body.original_text,
            entrypoint="qq",
            task_type=action,
            context={
                "center_node_ids": [node.node_id for node in resolved],
                "qq_recipient": body.sender_open_id,
                "qq_conversation_id": body.conversation_id,
            },
            options={"auto_grow": True, "generation_depth": 0, "max_depth": 1},
        ),
        idempotency_key=f"qq-command-{body.event_id}",
    )
    labels = {
        "expand": "发散",
        "deepen": "深化",
        "critique": "批判",
        "fusion": "融合",
        "research": "研究",
    }
    return QQCommandResponse(
        accepted=True,
        reply=f"已启动{labels[action]}任务：{'、'.join(node.title for node in resolved)}",
        action=action,
        task_id=task.id,
        node_ids=[node.node_id for node in resolved],
    )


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
        await TopicService(service).induce_for_node(node)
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
    if result.run.status == "awaiting_label":
        return {
            "accepted": True,
            "awaiting_label": True,
            "source_id": result.source.id,
        }
    if get_settings().source_background_processing_enabled:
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


@router.post(
    "/sources/process",
    dependencies=[Depends(require_internal_token)],
)
async def process_source_job(
    user_id: str,
    source_id: str,
    graph_store: GraphStoreDep,
    session_factory: SessionFactoryDep,
) -> dict[str, Any]:
    await process_pending_source(
        source_id,
        user_id,
        graph_store,
        session_factory,
    )
    return {"ok": True, "source_id": source_id}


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
