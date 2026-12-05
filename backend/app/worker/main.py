import asyncio
from contextlib import suppress
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.repositories.sql.models import Job
from app.repositories.sql.session import SessionLocal
from app.worker.client import InternalAPIClient
from app.worker.processor import process_job


async def recover_expired_jobs(
    session_factory: async_sessionmaker[AsyncSession] = SessionLocal,
) -> None:
    async with session_factory() as session:
        now = datetime.now(UTC)
        expiry_cutoff = now - timedelta(hours=get_settings().task_expiry_hours)
        expired = (
            await session.scalars(
                select(Job).where(
                    Job.status.in_(["queued", "retry_waiting", "awaiting_user"]),
                    Job.created_at < expiry_cutoff,
                )
            )
        ).all()
        for job in expired:
            job.status = "expired"
            job.completed_at = now
        jobs = (
            await session.scalars(
                select(Job).where(
                    Job.status.in_(["claimed", "running"]),
                    or_(Job.lease_until.is_(None), Job.lease_until < now),
                )
            )
        ).all()
        for job in jobs:
            job.status = "queued"
            job.lease_owner = None
            job.lease_until = None
        await session.commit()


async def claim_job(
    worker_id: str,
    session_factory: async_sessionmaker[AsyncSession] = SessionLocal,
) -> Job | None:
    async with session_factory() as session:
        job = await session.scalar(
            select(Job)
            .where(Job.status.in_(["queued", "retry_waiting"]))
            .where(
                or_(
                    Job.next_attempt_at.is_(None),
                    Job.next_attempt_at <= datetime.now(UTC),
                )
            )
            .order_by(Job.priority.desc(), Job.created_at)
            .limit(1)
        )
        if job is None:
            return None
        job.status = "claimed"
        job.lease_owner = worker_id
        job.lease_until = datetime.now(UTC) + timedelta(seconds=60)
        await session.commit()
        await session.refresh(job)
        return job


async def run_worker() -> None:
    settings = get_settings()
    worker_id = settings.worker_id
    client = InternalAPIClient(
        settings.worker_api_base_url,
        settings.internal_api_token,
    )
    try:
        while True:
            await recover_expired_jobs()
            job = await claim_job(worker_id)
            if job is None:
                await asyncio.sleep(settings.worker_poll_seconds)
                continue
            await process_job(job.id, worker_id=worker_id, client=client)
    finally:
        await client.close()


if __name__ == "__main__":
    with suppress(KeyboardInterrupt):
        asyncio.run(run_worker())
