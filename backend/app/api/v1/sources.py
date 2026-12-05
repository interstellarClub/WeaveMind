from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, File, Form, Header, Query, Request, UploadFile

from app.api.deps import CurrentUser, DatabaseSession, GraphStoreDep, SessionFactoryDep
from app.core.config import get_settings
from app.domain.privacy import PrivacyLevel
from app.schemas.source import (
    IngestionAccepted,
    SourceCreateRequest,
    SourceResponse,
)
from app.services.source_service import (
    SourceService,
    enqueue_source_processing,
    process_pending_source,
)

router = APIRouter(prefix="/sources", tags=["sources"])


@router.post("", response_model=IngestionAccepted, status_code=202)
async def submit_text(
    payload: SourceCreateRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
    session_factory: SessionFactoryDep,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> IngestionAccepted:
    source = await SourceService(
        db,
        user,
        request_id=request.state.request_id,
    ).create_text(
        text=payload.text,
        privacy_level=payload.privacy_level,
        metadata=payload.metadata,
        idempotency_key=idempotency_key,
    )
    run_id = source.latest_run.id if source.latest_run else source.id
    await enqueue_source_processing(
        db,
        user_id=user.id,
        source_id=source.id,
        run_id=run_id,
    )
    if get_settings().source_background_processing_enabled:
        background_tasks.add_task(
            process_pending_source,
            source.id,
            user.id,
            graph_store,
            session_factory,
        )
    return IngestionAccepted(source=source)


@router.post("/upload", response_model=IngestionAccepted, status_code=202)
async def upload_file(
    background_tasks: BackgroundTasks,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
    session_factory: SessionFactoryDep,
    file: Annotated[UploadFile, File()],
    note: Annotated[str, Form()] = "",
    privacy_level: Annotated[PrivacyLevel, Form()] = PrivacyLevel.L1,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> IngestionAccepted:
    source = await SourceService(
        db,
        user,
        request_id=request.state.request_id,
    ).create_upload(
        file=file,
        note=note,
        privacy_level=privacy_level,
        idempotency_key=idempotency_key,
    )
    run_id = source.latest_run.id if source.latest_run else source.id
    await enqueue_source_processing(
        db,
        user_id=user.id,
        source_id=source.id,
        run_id=run_id,
    )
    if get_settings().source_background_processing_enabled:
        background_tasks.add_task(
            process_pending_source,
            source.id,
            user.id,
            graph_store,
            session_factory,
        )
    return IngestionAccepted(source=source)


@router.get("", response_model=list[SourceResponse])
async def list_sources(
    db: DatabaseSession,
    user: CurrentUser,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[SourceResponse]:
    return await SourceService(db, user).list_sources(limit)


@router.get("/{source_id}", response_model=SourceResponse)
async def get_source(
    source_id: str,
    db: DatabaseSession,
    user: CurrentUser,
) -> SourceResponse:
    return await SourceService(db, user).get(source_id)


@router.post("/{source_id}/reprocess", response_model=SourceResponse, status_code=202)
async def reprocess_source(
    source_id: str,
    background_tasks: BackgroundTasks,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    graph_store: GraphStoreDep,
    session_factory: SessionFactoryDep,
) -> SourceResponse:
    source = await SourceService(
        db,
        user,
        request_id=request.state.request_id,
    ).reprocess(source_id)
    run_id = source.latest_run.id if source.latest_run else source.id
    await enqueue_source_processing(
        db,
        user_id=user.id,
        source_id=source.id,
        run_id=run_id,
    )
    if get_settings().source_background_processing_enabled:
        background_tasks.add_task(
            process_pending_source,
            source.id,
            user.id,
            graph_store,
            session_factory,
        )
    return source
