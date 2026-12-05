from fastapi import APIRouter, Query, Request
from sqlalchemy import select

from app.api.deps import CurrentUser, DatabaseSession, GraphStoreDep
from app.repositories.sql.models import TaskEvent
from app.schemas.growth import GrowthSuppressionResponse
from app.schemas.quality import (
    QualityEvent,
    QualityRelation,
    QualitySummaryResponse,
)
from app.services.graph_service import GraphService
from app.services.growth_service import GrowthService

router = APIRouter(prefix="/quality", tags=["quality"])


@router.get("/summary", response_model=QualitySummaryResponse)
async def quality_summary(
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
    event_limit: int = Query(default=20, ge=1, le=100),
) -> QualitySummaryResponse:
    graph = GraphService(graph_store, db, user, request_id=request.state.request_id)
    overview = await graph.overview()
    relation_rows = sorted(
        await graph.repository.all_relations(user.id),
        key=lambda item: item["created_at"],
        reverse=True,
    )[:20]
    recent_relations = []
    for row in relation_rows:
        score = await graph.repository.get_relation_score(row["relation_id"], user.id)
        if score is None:
            continue
        recent_relations.append(
            QualityRelation(
                relation_id=row["relation_id"],
                relation_type=row["relation_type"],
                status=row["status"],
                association_score=score["association_score"],
                confidence=score["confidence"],
                semantic_similarity=score["semantic_similarity"],
                evidence_support=score["evidence_support"],
                reason=row["reason"],
            )
        )
    event_rows = (
        await db.scalars(
            select(TaskEvent)
            .where(
                TaskEvent.user_id == user.id,
                TaskEvent.event_type.in_(
                    ["growth.suppressed", "growth.queued", "relation.created", "topic.created"]
                ),
            )
            .order_by(TaskEvent.created_at.desc())
            .limit(event_limit)
        )
    ).all()
    return QualitySummaryResponse(
        overview=overview,
        recent_relations=recent_relations,
        recent_events=[
            QualityEvent(
                event_id=event.id,
                type=event.event_type,
                timestamp=event.created_at.isoformat(),
                payload=event.payload_json,
            )
            for event in event_rows
        ],
    )


@router.get(
    "/suppressed",
    response_model=list[GrowthSuppressionResponse],
)
async def quality_suppressed(
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
    limit: int = Query(default=100, ge=1, le=500),
) -> list[GrowthSuppressionResponse]:
    graph = GraphService(
        graph_store,
        db,
        user,
        request_id=request.state.request_id,
    )
    service = GrowthService(db, graph, user)
    return [
        GrowthSuppressionResponse.model_validate(item, from_attributes=True)
        for item in await service.suppressed(limit=limit)
    ]
