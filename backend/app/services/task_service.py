from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.repositories.sql.models import Job, TaskEvent, TaskStep, User
from app.schemas.events import EventResponse
from app.schemas.task import AITaskCreate, TaskDetail, TaskResponse, TaskStepResponse
from app.services.event_service import EventService, event_from_model

TERMINAL_STATUSES = {
    "succeeded",
    "failed",
    "cancelled",
    "dead_letter",
    "expired",
}


def task_response(
    job: Job,
    steps: list[TaskStep] | None = None,
) -> TaskResponse:
    return TaskResponse(
        id=job.id,
        type=job.type,
        status=job.status,
        priority=job.priority,
        payload_json=job.payload_json,
        result_json=job.result_json,
        retry_count=job.retry_count,
        max_retries=job.max_retries,
        created_at=job.created_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
        last_error_code=job.last_error_code,
        last_error_summary=job.last_error_summary,
        steps=[
            TaskStepResponse(
                id=step.id,
                step_key=step.step_key,
                agent_role=step.agent_role,
                status=step.status,
                output_ref=step.output_ref,
                retry_count=step.retry_count,
                started_at=step.started_at,
                finished_at=step.finished_at,
                error_summary=step.error_summary,
            )
            for step in steps or []
        ],
    )


class TaskService:
    def __init__(
        self,
        db: AsyncSession,
        user: User,
        *,
        request_id: str | None = None,
    ) -> None:
        self.db = db
        self.user = user
        self.request_id = request_id

    async def create(
        self,
        payload: AITaskCreate,
        *,
        idempotency_key: str | None,
    ) -> TaskResponse:
        if idempotency_key:
            existing = await self.db.scalar(
                select(Job).where(
                    Job.user_id == self.user.id,
                    Job.idempotency_key == idempotency_key,
                )
            )
            if existing is not None:
                return task_response(existing)
        job = Job(
            user_id=self.user.id,
            type=payload.task_type,
            status="queued",
            payload_json=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
        )
        self.db.add(job)
        await self.db.flush()
        await self._event(
            job.id,
            "task.created",
            {"task": task_response(job).model_dump(mode="json")},
        )
        await self.db.commit()
        return task_response(job)

    async def get(self, task_id: str, *, include_events: bool = False) -> TaskDetail:
        job = await self.db.scalar(
            select(Job).where(Job.id == task_id, Job.user_id == self.user.id)
        )
        if job is None:
            raise AppError(404, "task_not_found", "任务不存在")
        steps = (
            await self.db.scalars(
                select(TaskStep).where(TaskStep.task_id == task_id).order_by(TaskStep.created_at)
            )
        ).all()
        events = []
        if include_events:
            rows = (
                await self.db.scalars(
                    select(TaskEvent)
                    .where(
                        TaskEvent.task_id == task_id,
                        TaskEvent.user_id == self.user.id,
                    )
                    .order_by(TaskEvent.sequence)
                )
            ).all()
            events = [event_from_model(row) for row in rows]
        base = task_response(job, list(steps))
        return TaskDetail(**base.model_dump(), events=events)

    async def list(self, limit: int = 50) -> list[TaskResponse]:
        jobs = (
            await self.db.scalars(
                select(Job)
                .where(Job.user_id == self.user.id)
                .order_by(Job.created_at.desc())
                .limit(min(max(limit, 1), 200))
            )
        ).all()
        return [task_response(job) for job in jobs]

    async def cancel(self, task_id: str) -> TaskResponse:
        job = await self._owned_job(task_id)
        if job.status in TERMINAL_STATUSES:
            raise AppError(409, "task_terminal", "该任务已经结束")
        job.status = "cancelled"
        job.completed_at = datetime.now(UTC)
        await self._event(task_id, "task.cancelled", {"task_id": task_id})
        await self.db.commit()
        return task_response(job)

    async def retry(self, task_id: str) -> TaskResponse:
        job = await self._owned_job(task_id)
        if job.status not in {"failed", "cancelled", "dead_letter"}:
            raise AppError(409, "task_not_retryable", "只有失败或取消的任务可以重试")
        job.status = "queued"
        job.retry_count += 1
        job.lease_owner = None
        job.lease_until = None
        job.started_at = None
        job.completed_at = None
        job.next_attempt_at = None
        job.last_error_code = None
        job.last_error_summary = None
        await self._event(task_id, "task.retry_requested", {"task_id": task_id})
        await self.db.commit()
        return task_response(job)

    async def _owned_job(self, task_id: str) -> Job:
        job = await self.db.scalar(
            select(Job).where(Job.id == task_id, Job.user_id == self.user.id)
        )
        if job is None:
            raise AppError(404, "task_not_found", "任务不存在")
        return job

    async def _event(
        self,
        task_id: str,
        event_type: str,
        payload: dict[str, Any],
    ) -> EventResponse:
        service = EventService(self.db, user_id=self.user.id)
        event = await service.stage(event_type, payload, task_id=task_id)
        service.broadcast(event)
        return event
