import asyncio
import json
from collections.abc import AsyncIterator
from datetime import UTC
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.sql.models import TaskEvent
from app.schemas.events import EventResponse


class EventBroker:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[EventResponse]] = set()

    def register(self) -> asyncio.Queue[EventResponse]:
        queue: asyncio.Queue[EventResponse] = asyncio.Queue(maxsize=200)
        self._subscribers.add(queue)
        return queue

    def unregister(self, queue: asyncio.Queue[EventResponse]) -> None:
        self._subscribers.discard(queue)

    async def subscribe(self) -> AsyncIterator[EventResponse]:
        queue = self.register()
        try:
            while True:
                yield await queue.get()
        finally:
            self.unregister(queue)

    def publish(self, event: EventResponse) -> None:
        for queue in tuple(self._subscribers):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                # Slow clients can recover from persisted events using their cursor.
                self.unregister(queue)


GLOBAL_EVENT_BROKER = EventBroker()


def event_from_model(event: TaskEvent) -> EventResponse:
    timestamp = event.created_at
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=UTC)
    return EventResponse(
        event_id=event.id,
        sequence=event.sequence,
        type=event.event_type,
        task_id=event.task_id,
        timestamp=timestamp,
        payload=event.payload_json,
    )


class EventService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        user_id: str,
        broker: EventBroker = GLOBAL_EVENT_BROKER,
    ) -> None:
        self.db = db
        self.user_id = user_id
        self.broker = broker

    async def stage(
        self,
        event_type: str,
        payload: dict[str, Any],
        *,
        task_id: str | None = None,
    ) -> EventResponse:
        current = await self.db.scalar(
            select(func.max(TaskEvent.sequence)).where(TaskEvent.user_id == self.user_id)
        )
        event = TaskEvent(
            user_id=self.user_id,
            task_id=task_id,
            sequence=(current or 0) + 1,
            event_type=event_type,
            payload_json=payload,
        )
        self.db.add(event)
        await self.db.flush()
        return event_from_model(event)

    def broadcast(self, event: EventResponse) -> None:
        self.broker.publish(event)

    async def list_after(self, sequence: int, limit: int = 500) -> list[EventResponse]:
        rows = (
            await self.db.scalars(
                select(TaskEvent)
                .where(
                    TaskEvent.user_id == self.user_id,
                    TaskEvent.sequence > sequence,
                )
                .order_by(TaskEvent.sequence)
                .limit(limit)
            )
        ).all()
        return [event_from_model(row) for row in rows]


def encode_sse(event: EventResponse) -> str:
    data = json.dumps(event.model_dump(mode="json"), ensure_ascii=False)
    return f"id: {event.sequence}\ndata: {data}\n\n"
