import io
import zipfile
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from app.api.deps import get_graph_store, get_session_factory
from app.core.config import get_settings
from app.main import app
from app.repositories.ladybug.database import GraphStore
from app.repositories.sql.models import Base
from app.repositories.sql.session import get_db
from app.services.auth_service import create_user
from app.services.source_service import (
    _clean_media_reference,
    _dedupe_materialized_refs,
    _materialize_media_refs,
    _prefer_path_filename,
)
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


@pytest.fixture
async def source_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[tuple[AsyncClient, Path]]:
    monkeypatch.setattr(
        get_settings(),
        "source_background_processing_enabled",
        True,
    )
    sqlite_path = tmp_path / "source-api.db"
    graph_path = tmp_path / "source-graph.lbug"
    engine = create_async_engine(f"sqlite+aiosqlite:///{sqlite_path}")
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async with session_factory() as db:
        await create_user(
            db,
            username="source.owner",
            password="source-password",
            display_name="来源用户",
        )

    graph_store = GraphStore(graph_path)
    await graph_store.initialize()

    async def override_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    app.dependency_overrides[get_graph_store] = lambda: graph_store
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        login = await client.post(
            "/api/v1/auth/login",
            json={"username": "source.owner", "password": "source-password"},
        )
        assert login.status_code == 200
        yield client, tmp_path

    app.dependency_overrides.clear()
    graph_store.close()
    await engine.dispose()


async def test_text_ingestion_discovers_candidate_relations(
    source_client: tuple[AsyncClient, Path],
) -> None:
    client, _ = source_client
    first = await client.post(
        "/api/v1/sources",
        headers={"Idempotency-Key": "idea-1"},
        json={
            "text": "知识图谱需要主动发现想法之间的冲突和矛盾，而不只是保存信息。",
            "privacy_level": "L2",
        },
    )
    assert first.status_code == 202, first.text
    first_source_id = first.json()["source"]["id"]

    duplicate = await client.post(
        "/api/v1/sources",
        headers={"Idempotency-Key": "idea-1"},
        json={
            "text": "知识图谱需要主动发现想法之间的冲突和矛盾，而不只是保存信息。",
            "privacy_level": "L2",
        },
    )
    assert duplicate.json()["source"]["id"] == first_source_id

    second = await client.post(
        "/api/v1/sources",
        json={
            "text": "知识管理应该发现观点矛盾与设计风险，并通过证据审核候选关系。",
            "privacy_level": "L1",
        },
    )
    assert second.status_code == 202, second.text

    source = await client.get(f"/api/v1/sources/{first_source_id}")
    assert source.status_code == 200
    assert source.json()["latest_run"]["status"] == "completed"
    assert source.json()["latest_run"]["node_id"]

    nodes = await client.get("/api/v1/nodes")
    assert nodes.status_code == 200
    knowledge_nodes = [node for node in nodes.json() if node["type"] != "TopicRoot"]
    assert len(knowledge_nodes) == 2
    assert knowledge_nodes[0]["source_ids"]
    assert knowledge_nodes[0]["status"] == "active"
    assert knowledge_nodes[0]["content_hash"]

    pending = await client.get("/api/v1/governance/pending")
    assert pending.status_code == 200
    assert len(pending.json()["nodes"]) == 0
    assert len(pending.json()["relations"]) == 0
    relations = await client.get(
        f"/api/v1/nodes/{knowledge_nodes[0]['node_id']}/relations"
    )
    assert relations.json()
    assert all(item["status"] == "active" for item in relations.json())


async def test_document_upload_is_hashed_and_ingested(
    source_client: tuple[AsyncClient, Path],
) -> None:
    client, tmp_path = source_client
    response = await client.post(
        "/api/v1/sources/upload",
        files={"file": ("notes.md", "# 新想法\n\n把碎片知识连接成可追溯的网络。", "text/markdown")},
        data={"privacy_level": "L1"},
        headers={"Idempotency-Key": "upload-1"},
    )
    assert response.status_code == 202, response.text
    source = response.json()["source"]
    assert source["media_refs"][0]["filename"] == "notes.md"
    assert len(source["media_refs"][0]["object_id"]) == 64

    stored = await client.get(f"/api/v1/sources/{source['id']}")
    assert stored.status_code == 200
    assert stored.json()["latest_run"]["status"] == "completed"
    nodes = (await client.get("/api/v1/nodes")).json()
    node = next(
        item
        for item in nodes
        if stored.json()["latest_run"]["node_id"] == item["node_id"]
    )
    assert "把碎片知识连接成可追溯的网络" in node["content"]
    assert "data:image" not in node["content"]
    assert len(node["material_refs"]) == 1
    assert node["material_refs"][0]["url"].startswith("/api/v1/materials/")

    object_root = Path("data/objects").resolve()
    object_id = source["media_refs"][0]["object_id"]
    assert (object_root / object_id[:2] / object_id[2:4] / object_id).is_file()
    assert tmp_path.exists()


async def test_binary_upload_is_preserved_without_fake_understanding(
    source_client: tuple[AsyncClient, Path],
) -> None:
    client, _ = source_client
    response = await client.post(
        "/api/v1/sources/upload",
        files={"file": ("voice.ogg", b"OggS-not-real-audio", "audio/ogg")},
    )
    assert response.status_code == 202
    source_id = response.json()["source"]["id"]
    stored = await client.get(f"/api/v1/sources/{source_id}")

    assert stored.json()["latest_run"]["status"] == "material_only"
    assert stored.json()["latest_run"]["node_id"] is None
    assert stored.json()["media_refs"][0]["mime_type"] == "audio/ogg"
    assert stored.json()["media_refs"][0]["media_type"] == "audio"

    materials = await client.get("/api/v1/materials")
    assert materials.status_code == 200
    asset = next(item for item in materials.json() if item["source_id"] == source_id)
    assert asset["media_type"] == "audio"
    downloaded = await client.get(asset["url"])
    assert downloaded.status_code == 200
    assert downloaded.content == b"OggS-not-real-audio"


async def test_docx_text_ingestion_and_material_reference(
    source_client: tuple[AsyncClient, Path],
) -> None:
    client, _ = source_client
    document = io.BytesIO()
    with zipfile.ZipFile(document, "w") as archive:
        archive.writestr(
            "word/document.xml",
            (
                '<w:document xmlns:w="http://schemas.openxmlformats.org/'
                'wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>'
                "文档中的观点应该转成文本节点"
                "</w:t></w:r></w:p></w:body></w:document>"
            ),
        )

    response = await client.post(
        "/api/v1/sources/upload",
        files={
            "file": (
                "idea.docx",
                document.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert response.status_code == 202, response.text
    source = response.json()["source"]
    stored = await client.get(f"/api/v1/sources/{source['id']}")
    assert stored.json()["latest_run"]["status"] == "completed"

    nodes = (await client.get("/api/v1/nodes")).json()
    node = next(
        item
        for item in nodes
        if item["node_id"] == stored.json()["latest_run"]["node_id"]
    )
    assert node["content"] == "文档中的观点应该转成文本节点"
    assert len(node["material_refs"]) == 1


async def test_image_note_becomes_text_node_with_material_link(
    source_client: tuple[AsyncClient, Path],
) -> None:
    client, _ = source_client
    response = await client.post(
        "/api/v1/sources/upload",
        files={"file": ("poster.png", b"\x89PNG\r\n\x1a\nimage", "image/png")},
        data={"note": "产品海报概念"},
    )
    assert response.status_code == 202, response.text
    stored = await client.get(f"/api/v1/sources/{response.json()['source']['id']}")
    assert stored.json()["latest_run"]["status"] == "completed"

    nodes = (await client.get("/api/v1/nodes")).json()
    node = next(
        item
        for item in nodes
        if item["node_id"] == stored.json()["latest_run"]["node_id"]
    )
    assert node["content"] == "产品海报概念"
    assert "image" not in node["content"]
    assert node["material_refs"][0]["media_type"] == "image"
    assert node["material_refs"][0]["filename"] == "poster.png"


async def test_qq_local_media_path_is_imported(
    tmp_path: Path,
) -> None:
    media_root = tmp_path / "openclaw-media"
    media_root.mkdir()
    video_path = media_root / "demo.mp4"
    video_path.write_bytes(b"\x00\x00\x00\x18ftypmp42demo-video")

    refs = await _materialize_media_refs(
        [
            {
                "media_id": "video-1",
                "media_type": "video",
                "filename": "demo.mp4",
                "mime_type": "video/mp4",
                "temporary_ref": str(video_path),
            }
        ],
        allowed_root=media_root,
    )

    assert len(refs[0]["object_id"]) == 64
    assert refs[0]["media_type"] == "video"
    assert refs[0]["mime_type"] == "video/mp4"


async def test_qq_staged_attachment_with_mime_suffix_is_imported(
    tmp_path: Path,
) -> None:
    media_root = tmp_path / ".openclaw" / "workspace" / "media"
    media_root.mkdir(parents=True)
    image_path = media_root / "input-photo.jpg"
    image_path.write_bytes(b"\xff\xd8\xff" + b"image")
    reference = f"{image_path} (image/jpeg)"

    assert _clean_media_reference(reference) == str(image_path)
    refs = await _materialize_media_refs(
        [
            {
                "media_id": "photo-1",
                "media_type": "image",
                "filename": "photo.jpg",
                "mime_type": "image/jpeg",
                "temporary_ref": reference,
            }
        ],
        allowed_root=media_root,
    )

    assert len(refs[0]["object_id"]) == 64
    assert refs[0]["filename"] == "photo.jpg"
    assert refs[0]["media_type"] == "image"


def test_materialized_duplicate_prefers_complete_filename_and_type() -> None:
    refs = _dedupe_materialized_refs(
        [
            {
                "object_id": "a" * 64,
                "filename": "photo.jpg",
                "mime_type": "image/jpeg",
                "media_type": "image",
            },
            {
                "object_id": "a" * 64,
                "filename": "jpeg)",
                "mime_type": "application/octet-stream",
                "media_type": "document",
            },
        ]
    )

    assert len(refs) == 1
    assert refs[0]["filename"] == "photo.jpg"
    assert refs[0]["media_type"] == "image"
    assert _prefer_path_filename("jpeg)", "photo.jpg") == "photo.jpg"
