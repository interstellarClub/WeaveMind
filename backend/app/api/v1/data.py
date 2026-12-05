from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Query, Request
from sqlalchemy import delete, func, select

from app.api.deps import CurrentUser, DatabaseSession, GraphStoreDep
from app.core.config import get_settings
from app.core.errors import AppError
from app.repositories.sql.models import (
    AuditLog,
    ChannelAccount,
    Commitment,
    EvidenceSnapshot,
    GrowthSuppression,
    IngestionRun,
    Job,
    MaterialAsset,
    ModelInvocation,
    NodeMaterial,
    NodeVersion,
    OutboxMessage,
    RelationVersion,
    Report,
    ReportCitation,
    SourceRecord,
    TaskEvent,
    TaskStep,
    User,
    UserSession,
)
from app.services.graph_service import GraphService
from app.services.object_store import ObjectStore

router = APIRouter(prefix="/data", tags=["data"])


@router.get("/export")
async def export_user_data(
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
) -> dict[str, Any]:
    graph = GraphService(
        graph_store,
        db,
        user,
        request_id=request.state.request_id,
    )
    nodes = await graph.list_nodes(limit=300, include_archived=True)
    jobs = list(
        (
            await db.scalars(
                select(Job).where(Job.user_id == user.id)
            )
        ).all()
    )
    job_ids = [job.id for job in jobs]
    sources = list(
        (
            await db.scalars(
                select(SourceRecord).where(SourceRecord.user_id == user.id)
            )
        ).all()
    )
    reports = (
        list(
            (
                await db.scalars(
                    select(Report).where(Report.task_id.in_(job_ids))
                )
            ).all()
        )
        if job_ids
        else []
    )
    return {
        "exported_at": datetime.now(UTC).isoformat(),
        "schema_version": 2,
        "user": {
            "id": user.id,
            "username": user.username,
            "display_name": user.display_name,
        },
        "graph": {
            "nodes": [node.model_dump(mode="json") for node in nodes],
            "relations": [
                relation.model_dump(mode="json")
                for node in nodes
                for relation in await graph.relations_for_node(node.node_id)
            ],
        },
        "sources": [
            {
                "id": source.id,
                "channel": source.channel,
                "event_id": source.event_id,
                "payload_hash": source.payload_hash,
                "raw_text": source.raw_text,
                "channel_metadata": source.channel_metadata,
                "received_at": source.received_at,
            }
            for source in sources
        ],
        "tasks": [
            {
                "id": job.id,
                "type": job.type,
                "status": job.status,
                "payload": job.payload_json,
                "result": job.result_json,
                "created_at": job.created_at,
            }
            for job in jobs
        ],
        "reports": [
            {
                "id": report.id,
                "task_id": report.task_id,
                "title": report.title,
                "format": report.format,
                "created_at": report.created_at,
            }
            for report in reports
        ],
    }


@router.post("/anonymize")
async def anonymize_user_data(
    db: DatabaseSession,
    user: CurrentUser,
) -> dict[str, Any]:
    suffix = user.id[-8:]
    user.username = f"anonymized-{suffix}"
    user.display_name = "已匿名化用户"
    sources = (
        await db.scalars(
            select(SourceRecord).where(SourceRecord.user_id == user.id)
        )
    ).all()
    for source in sources:
        source.raw_text = "[已匿名化]"
        source.channel_metadata = {
            "privacy_level": source.channel_metadata.get("privacy_level", "L1"),
            "anonymized": True,
        }
    await db.commit()
    return {"ok": True, "anonymized_sources": len(sources)}


@router.delete("")
async def delete_user_data(
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
    confirm: str = Query(),
) -> dict[str, Any]:
    if confirm != f"DELETE:{user.id}":
        raise AppError(
            400,
            "delete_confirmation_required",
            "确认字符串不正确，未删除任何数据",
        )
    graph = GraphService(
        graph_store,
        db,
        user,
        request_id=request.state.request_id,
    )
    nodes = await graph.list_nodes(limit=300, include_archived=True)
    for node in nodes:
        await graph.repository.delete_node(node.node_id, user.id)
    jobs = (
        await db.scalars(select(Job).where(Job.user_id == user.id))
    ).all()
    job_ids = [job.id for job in jobs]
    source_ids = (
        await db.scalars(
            select(SourceRecord.id).where(SourceRecord.user_id == user.id)
        )
    ).all()
    material_object_ids = (
        await db.scalars(
            select(MaterialAsset.object_id).where(MaterialAsset.user_id == user.id)
        )
    ).all()
    shared_material_objects = {
        row[0]
        for row in (
            await db.execute(
                select(MaterialAsset.object_id).group_by(MaterialAsset.object_id)
                .having(func.count(MaterialAsset.id) > 1)
            )
        ).all()
    }
    report_ids = (
        await db.scalars(select(Report.id).where(Report.task_id.in_(job_ids)))
    ).all() if job_ids else []
    report_object_ids = (
        await db.scalars(select(Report.object_ref).where(Report.id.in_(report_ids)))
    ).all() if report_ids else []
    if report_ids:
        await db.execute(
            delete(ReportCitation).where(ReportCitation.report_id.in_(report_ids))
        )
        await db.execute(delete(Report).where(Report.id.in_(report_ids)))
    if job_ids:
        await db.execute(delete(TaskStep).where(TaskStep.task_id.in_(job_ids)))
        await db.execute(delete(TaskEvent).where(TaskEvent.task_id.in_(job_ids)))
        await db.execute(
            delete(EvidenceSnapshot).where(EvidenceSnapshot.task_id.in_(job_ids))
        )
        await db.execute(
            delete(ModelInvocation).where(ModelInvocation.task_id.in_(job_ids))
        )
        await db.execute(delete(Job).where(Job.id.in_(job_ids)))
    await db.execute(delete(NodeMaterial).where(NodeMaterial.user_id == user.id))
    await db.execute(
        delete(MaterialAsset).where(MaterialAsset.user_id == user.id)
    )
    if source_ids:
        await db.execute(
            delete(IngestionRun).where(IngestionRun.source_id.in_(source_ids))
        )
    await db.execute(delete(SourceRecord).where(SourceRecord.user_id == user.id))
    await db.execute(delete(NodeVersion).where(NodeVersion.created_by == user.id))
    await db.execute(
        delete(RelationVersion).where(RelationVersion.created_by == user.id)
    )
    await db.execute(delete(Commitment).where(Commitment.user_id == user.id))
    await db.execute(
        delete(GrowthSuppression).where(GrowthSuppression.user_id == user.id)
    )
    await db.execute(delete(OutboxMessage).where(OutboxMessage.recipient.in_([
        account.external_user_id
        for account in (
            await db.scalars(
                select(ChannelAccount).where(ChannelAccount.user_id == user.id)
            )
        ).all()
    ])))
    await db.execute(delete(ChannelAccount).where(ChannelAccount.user_id == user.id))
    await db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    await db.execute(delete(AuditLog).where(AuditLog.actor_id == user.id))
    await db.execute(delete(ModelInvocation).where(ModelInvocation.user_id == user.id))
    await db.execute(delete(User).where(User.id == user.id))
    await db.commit()
    objects = ObjectStore(get_settings().object_store_path)
    reports_store = ObjectStore(get_settings().report_store_path)
    for object_id in material_object_ids:
        if object_id in shared_material_objects:
            continue
        path = objects.path_for(object_id)
        if path.is_file():
            path.unlink()
    for object_id in report_object_ids:
        path = reports_store.path_for(object_id)
        if path.is_file():
            path.unlink()
    return {"ok": True, "deleted_nodes": len(nodes), "deleted_user_id": user.id}
