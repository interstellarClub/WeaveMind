from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from app.api.deps import get_graph_store, get_session_factory
from app.core.config import get_settings
from app.main import app
from app.repositories.ladybug.database import GraphStore
from app.repositories.sql.models import Base
from app.repositories.sql.session import get_db
from app.services.auth_service import create_user
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


@pytest.fixture
async def integration_client(
    tmp_path: Path,
) -> AsyncIterator[AsyncClient]:
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'integration.db'}")
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with factory() as db:
        await create_user(
            db,
            username="qq.owner",
            password="qq-password",
            display_name="QQ 用户",
        )
    graph_store = GraphStore(tmp_path / "integration-graph.lbug")
    await graph_store.initialize()

    async def override_db() -> AsyncIterator[AsyncSession]:
        async with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_session_factory] = lambda: factory
    app.dependency_overrides[get_graph_store] = lambda: graph_store
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        login = await client.post(
            "/api/v1/auth/login",
            json={"username": "qq.owner", "password": "qq-password"},
        )
        assert login.status_code == 200
        yield client
    app.dependency_overrides.clear()
    graph_store.close()
    await engine.dispose()


def qq_event(
    *,
    event_id: str,
    text: str,
    attachments: list[dict] | None = None,
) -> dict:
    return {
        "provider": "qqbot",
        "account_id": "qq-main",
        "event_id": event_id,
        "sender_open_id": "qq-open-user",
        "conversation_id": "qq-c2c-1",
        "conversation_type": "c2c",
        "message_type": "mixed" if attachments else "text",
        "text": text,
        "attachments": attachments or [],
        "received_at": datetime.now(UTC).isoformat(),
    }


async def test_qq_pairing_ingestion_outbox_and_revoke(
    integration_client: AsyncClient,
) -> None:
    client = integration_client
    pairing = await client.post(
        "/api/v1/integrations/qq/pairing-code",
        json={},
    )
    assert pairing.status_code == 201
    code = pairing.json()["code"]
    headers = {"X-Internal-Token": get_settings().internal_api_token}
    unauthorized = await client.post(
        "/internal/v1/channel-events/qq",
        headers={"X-Internal-Token": "wrong-token"},
        json=qq_event(event_id="qq-unauthorized", text="ignored"),
    )
    assert unauthorized.status_code == 401

    bound = await client.post(
        "/internal/v1/channel-events/qq",
        headers=headers,
        json=qq_event(event_id="qq-pair-1", text=code),
    )
    assert bound.status_code == 200
    assert bound.json()["paired"] is True

    accepted = await client.post(
        "/internal/v1/channel-events/qq",
        headers=headers,
        json=qq_event(
            event_id="qq-message-1",
            text="记录一个想法：知识管理应当主动发现观点冲突。",
        ),
    )
    assert accepted.status_code == 200
    accepted_data = accepted.json()
    assert accepted_data["accepted"] is True
    assert accepted_data["source_id"]

    duplicate = await client.post(
        "/internal/v1/channel-events/qq",
        headers=headers,
        json=qq_event(
            event_id="qq-message-1",
            text="记录一个想法：知识管理应当主动发现观点冲突。",
        ),
    )
    assert duplicate.json()["source_id"] == accepted_data["source_id"]

    outbox = await client.get(
        "/internal/v1/outbox/claim",
        headers=headers,
        params={"worker_id": "bridge-test"},
    )
    assert outbox.status_code == 200
    messages = outbox.json()
    assert {message["payload"]["type"] for message in messages} >= {
        "paired",
        "accepted",
        "ingestion.completed",
    }
    ack = await client.post(
        f"/internal/v1/outbox/{messages[0]['id']}/ack",
        headers=headers,
        json={"success": True},
    )
    assert ack.json() == {"ok": True}

    status = await client.get("/api/v1/integrations/qq/status")
    assert status.json()["bound"] is True
    binding_id = status.json()["accounts"][0]["binding_id"]
    revoked = await client.delete(f"/api/v1/integrations/qq/{binding_id}")
    assert revoked.status_code == 204


async def test_qq_media_waits_for_next_text_label(
    integration_client: AsyncClient,
) -> None:
    client = integration_client
    pairing = await client.post("/api/v1/integrations/qq/pairing-code", json={})
    code = pairing.json()["code"]
    headers = {"X-Internal-Token": get_settings().internal_api_token}
    await client.post(
        "/internal/v1/channel-events/qq",
        headers=headers,
        json=qq_event(event_id="qq-pair-media", text=code),
    )
    media = await client.post(
        "/internal/v1/channel-events/qq",
        headers=headers,
        json=qq_event(
            event_id="qq-media-1",
            text="",
            attachments=[
                {
                    "media_id": "media-1",
                    "media_type": "image",
                    "filename": "poster.png",
                    "mime_type": "image/png",
                    "temporary_ref": "/private/tmp/nonexistent-poster.png",
                }
            ],
        ),
    )
    assert media.status_code == 200
    assert media.json()["awaiting_label"] is True

    labeled = await client.post(
        "/internal/v1/channel-events/qq",
        headers=headers,
        json=qq_event(event_id="qq-label-1", text="产品海报"),
    )
    assert labeled.status_code == 200
    source_id = labeled.json()["source_id"]
    source = await client.get(f"/api/v1/sources/{source_id}")
    assert source.status_code == 200
    assert source.json()["raw_text"] == "产品海报"
    assert len(source.json()["media_refs"]) == 1


async def test_qq_command_creates_ai_task(
    integration_client: AsyncClient,
) -> None:
    client = integration_client
    node = (
        await client.post(
            "/api/v1/nodes",
            json={
                "type": "Inspiration",
                "title": "关系质量研究",
                "content": "研究关系评分和证据支持。",
                "entity_tags": ["关系质量"],
            },
        )
    ).json()
    pairing = await client.post("/api/v1/integrations/qq/pairing-code", json={})
    code = pairing.json()["code"]
    headers = {"X-Internal-Token": get_settings().internal_api_token}
    await client.post(
        "/internal/v1/channel-events/qq",
        headers=headers,
        json=qq_event(event_id="qq-pair-command", text=code),
    )

    response = await client.post(
        "/internal/v1/commands/qq",
        headers=headers,
        json={
            "event_id": "qq-command-1",
            "account_id": "qq-main",
            "sender_open_id": "qq-open-user",
            "conversation_id": "qq-c2c-1",
            "action": "deepen",
            "targets": ["关系质量研究"],
            "original_text": "::深化 关系质量研究",
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["accepted"] is True
    assert response.json()["node_ids"] == [node["node_id"]]
    assert response.json()["task_id"]


async def test_commitments_crud(integration_client: AsyncClient) -> None:
    client = integration_client
    created = await client.post(
        "/api/v1/commitments",
        json={"description": "完成最小验证样本"},
    )
    assert created.status_code == 201
    commitment_id = created.json()["id"]

    updated = await client.patch(
        f"/api/v1/commitments/{commitment_id}",
        json={"status": "completed"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "completed"
    listed = await client.get("/api/v1/commitments")
    assert listed.json()[0]["id"] == commitment_id
