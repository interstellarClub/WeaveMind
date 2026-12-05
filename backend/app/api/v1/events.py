import asyncio
from collections.abc import AsyncIterator

from fastapi import APIRouter, Header, Query
from fastapi.responses import StreamingResponse

from app.api.deps import CurrentUser, DatabaseSession
from app.schemas.events import EventResponse
from app.services.event_service import GLOBAL_EVENT_BROKER, EventService, encode_sse

router = APIRouter(prefix="/events", tags=["events"])


@router.get("/stream")
async def stream_events(
    db: DatabaseSession,
    user: CurrentUser,
    after: int = Query(default=0, ge=0),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
) -> StreamingResponse:
    service = EventService(
        db,
        user_id=user.id,
        broker=GLOBAL_EVENT_BROKER,
    )

    async def generate() -> AsyncIterator[str]:
        try:
            header_sequence = int(last_event_id or 0)
        except ValueError:
            header_sequence = 0
        last_sequence = max(after, header_sequence)
        queue = GLOBAL_EVENT_BROKER.register()
        try:
            for event in await service.list_after(last_sequence):
                last_sequence = event.sequence
                yield encode_sse(event)
            heartbeat_ticks = 0
            while True:
                try:
                    event = await asyncio.wait_for(
                        queue.get(),
                        timeout=1,
                    )
                except TimeoutError:
                    persisted = await service.list_after(last_sequence)
                    for persisted_event in persisted:
                        last_sequence = persisted_event.sequence
                        yield encode_sse(persisted_event)
                    heartbeat_ticks += 1
                    if heartbeat_ticks >= 15:
                        heartbeat_ticks = 0
                        yield ": heartbeat\n\n"
                    continue
                if event.sequence > last_sequence:
                    last_sequence = event.sequence
                    yield encode_sse(event)
        finally:
            GLOBAL_EVENT_BROKER.unregister(queue)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("", response_model=list[EventResponse])
async def event_history(
    db: DatabaseSession,
    user: CurrentUser,
    after: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[EventResponse]:
    return await EventService(db, user_id=user.id).list_after(after, limit)
