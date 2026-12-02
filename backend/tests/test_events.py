import asyncio
from datetime import UTC, datetime

from app.schemas.events import EventResponse
from app.services.event_service import EventBroker, encode_sse


async def test_event_broker_delivers_registered_queue() -> None:
    broker = EventBroker()
    queue = broker.register()
    event = EventResponse(
        event_id="evt_test",
        sequence=3,
        type="node.created",
        timestamp=datetime.now(UTC),
        payload={"node": {"node_id": "node_1"}},
    )

    broker.publish(event)

    assert await asyncio.wait_for(queue.get(), timeout=1) == event
    broker.unregister(queue)


def test_sse_encoding_contains_cursor_and_json_payload() -> None:
    event = EventResponse(
        event_id="evt_test",
        sequence=4,
        type="relation.updated",
        timestamp=datetime.now(UTC),
        payload={"relation": {"relation_id": "rel_1"}},
    )

    encoded = encode_sse(event)

    assert encoded.startswith("id: 4\ndata: ")
    assert '"relation_id": "rel_1"' in encoded
    assert encoded.endswith("\n\n")

