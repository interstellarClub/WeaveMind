from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from app.repositories.sql.models import Base
from app.repositories.sql.session import SessionLocal
from app.schemas.task import AITaskCreate
from app.services.auth_service import create_user
from app.services.task_service import TaskService
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


@pytest.fixture
async def task_session_factory(
    tmp_path: Path,
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'tasks.db'}")
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    await engine.dispose()
    yield factory


async def test_task_service_idempotency_events_and_retry(
    task_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with task_session_factory() as db:
        user = await create_user(
            db,
            username="task.owner",
            password="task-password",
            display_name="任务用户",
        )
        service = TaskService(db, user)
        payload = AITaskCreate(
            task_type="expand",
            input_text="围绕知识矛盾继续发散",
            context={"center_node_ids": ["node-center"]},
        )
        first = await service.create(payload, idempotency_key="task-request-1")
        duplicate = await service.create(payload, idempotency_key="task-request-1")

        assert duplicate.id == first.id
        detail = await service.get(first.id, include_events=True)
        assert detail.status == "queued"
        assert [event.type for event in detail.events] == ["task.created"]

        cancelled = await service.cancel(first.id)
        assert cancelled.status == "cancelled"
        retried = await service.retry(first.id)
        assert retried.status == "queued"
        assert retried.retry_count == 1


def test_default_session_factory_is_exposed() -> None:
    assert SessionLocal is not None
