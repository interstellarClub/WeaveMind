from typing import Annotated

from fastapi import APIRouter, Header, Query, Request

from app.api.deps import CurrentUser, DatabaseSession
from app.schemas.task import AITaskCreate, TaskDetail, TaskResponse
from app.services.task_service import TaskService

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("", response_model=TaskResponse, status_code=202)
async def create_task(
    payload: AITaskCreate,
    request: Request,
    db: DatabaseSession,
    user: CurrentUser,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> TaskResponse:
    return await TaskService(db, user, request_id=request.state.request_id).create(
        payload,
        idempotency_key=idempotency_key,
    )


@router.get("", response_model=list[TaskResponse])
async def list_tasks(
    db: DatabaseSession,
    user: CurrentUser,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[TaskResponse]:
    return await TaskService(db, user).list(limit)


@router.get("/{task_id}", response_model=TaskDetail)
async def get_task(
    task_id: str,
    db: DatabaseSession,
    user: CurrentUser,
) -> TaskDetail:
    return await TaskService(db, user).get(task_id, include_events=True)


@router.post("/{task_id}/cancel", response_model=TaskResponse)
async def cancel_task(
    task_id: str,
    db: DatabaseSession,
    user: CurrentUser,
) -> TaskResponse:
    return await TaskService(db, user).cancel(task_id)


@router.post("/{task_id}/retry", response_model=TaskResponse)
async def retry_task(
    task_id: str,
    db: DatabaseSession,
    user: CurrentUser,
) -> TaskResponse:
    return await TaskService(db, user).retry(task_id)
