import sqlite3
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from app.api.deps import get_graph_store
from app.main import app
from app.repositories.ladybug.database import GraphStore
from app.repositories.sql.models import Base
from app.repositories.sql.session import get_db
from app.services.auth_service import create_user
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


@pytest.fixture
async def graph_client(
    tmp_path: Path,
) -> AsyncIterator[tuple[AsyncClient, GraphStore, Path, Path]]:
    sqlite_path = tmp_path / "graph-api.db"
    graph_path = tmp_path / "graph.lbug"
    engine = create_async_engine(f"sqlite+aiosqlite:///{sqlite_path}")
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async with session_factory() as db:
        await create_user(
            db,
            username="graph.owner",
            password="graph-password",
            display_name="图谱用户",
        )

    graph_store = GraphStore(graph_path)
    await graph_store.initialize()

    async def override_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_graph_store] = lambda: graph_store
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        login = await client.post(
            "/api/v1/auth/login",
            json={"username": "graph.owner", "password": "graph-password"},
        )
        assert login.status_code == 200
        yield client, graph_store, graph_path, sqlite_path

    app.dependency_overrides.clear()
    graph_store.close()
    await engine.dispose()


async def test_graph_crud_governance_and_subgraph(
    graph_client: tuple[AsyncClient, GraphStore, Path, Path],
) -> None:
    client, _, _, sqlite_path = graph_client
    first = await client.post(
        "/api/v1/nodes",
        json={
            "type": "Inspiration",
            "title": "个人知识管理系统",
            "content": "知识管理应该主动发现想法之间的冲突。",
            "entity_tags": ["知识管理"],
        },
    )
    assert first.status_code == 201, first.text
    first_node = first.json()

    second = await client.post(
        "/api/v1/nodes",
        json={
            "type": "Viewpoint",
            "title": "分类不等于理解",
            "content": "只做分类无法帮助用户发现知识之间的关系。",
            "status": "staged",
            "privacy_level": "L2",
        },
    )
    assert second.status_code == 201, second.text
    second_node = second.json()

    relation = await client.post(
        "/api/v1/relations",
        json={
            "source_node_id": first_node["node_id"],
            "target_node_id": second_node["node_id"],
            "relation_type": "complementary",
            "reason": "分类提供结构，关系发现补充理解。",
            "evidence_refs": ["evidence-1"],
            "confidence": 0.84,
        },
    )
    assert relation.status_code == 201, relation.text
    relation_data = relation.json()
    assert relation_data["status"] == "active"
    assert relation_data["association_score"] > 0
    assert relation_data["confidence"] > 0

    subgraph = await client.get(
        "/api/v1/graph/subgraph",
        params={"center_node_id": first_node["node_id"], "depth": 1},
    )
    assert subgraph.status_code == 200, subgraph.text
    assert len(subgraph.json()["nodes"]) == 2
    assert len(subgraph.json()["relations"]) == 1

    overview = await client.get("/api/v1/graph/overview")
    assert overview.status_code == 200, overview.text
    assert overview.json()["node_count"] == 4
    assert overview.json()["relation_count"] == 1
    assert overview.json()["pending_nodes"] == 1
    assert overview.json()["pending_relations"] == 0

    nodes = await client.get("/api/v1/nodes")
    assert nodes.status_code == 200
    assert len([node for node in nodes.json() if node["type"] != "TopicRoot"]) == 2

    events = await client.get("/api/v1/events")
    assert events.status_code == 200
    assert {event["type"] for event in events.json()} >= {
        "node.created",
        "relation.created",
    }

    pending = await client.get("/api/v1/governance/pending")
    assert pending.status_code == 200
    assert len(pending.json()["nodes"]) == 1
    assert len(pending.json()["relations"]) == 0

    decision = await client.patch(
        f"/api/v1/relations/{relation_data['relation_id']}",
        json={"reason": "人工补充关系依据", "expected_version": 1},
    )
    assert decision.status_code == 200, decision.text
    assert decision.json()["status"] == "active"
    assert decision.json()["version"] == 2

    reversed_relation = await client.patch(
        f"/api/v1/relations/{relation_data['relation_id']}",
        json={
            "source_node_id": second_node["node_id"],
            "target_node_id": first_node["node_id"],
            "expected_version": 2,
        },
    )
    assert reversed_relation.status_code == 200, reversed_relation.text
    assert reversed_relation.json()["source_node_id"] == second_node["node_id"]

    communities = await client.get("/api/v1/graph/communities")
    assert communities.status_code == 200
    assert any(
        set(item["node_ids"]) == {first_node["node_id"], second_node["node_id"]}
        for item in communities.json()["communities"]
    )

    update = await client.patch(
        f"/api/v1/nodes/{first_node['node_id']}",
        json={
            "title": "个人知识关系系统",
            "expected_version": 1,
            "change_reason": "明确系统目标",
        },
    )
    assert update.status_code == 200, update.text
    assert update.json()["version"] == 2

    stale = await client.patch(
        f"/api/v1/nodes/{first_node['node_id']}",
        json={"content": "过期写入", "expected_version": 1},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "version_conflict"

    archived = await client.delete(
        f"/api/v1/nodes/{first_node['node_id']}",
        params={"expected_version": 2},
    )
    assert archived.status_code == 200
    assert archived.json()["status"] == "archived"
    with sqlite3.connect(sqlite_path) as connection:
        node_version_count = connection.execute(
            "SELECT COUNT(*) FROM node_versions WHERE node_id = ?",
            (first_node["node_id"],),
        ).fetchone()[0]
        relation_version_count = connection.execute(
            "SELECT COUNT(*) FROM relation_versions WHERE relation_id = ?",
            (relation_data["relation_id"],),
        ).fetchone()[0]
        audit_count = connection.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0]
    assert node_version_count >= 3
    assert relation_version_count == 3
    assert audit_count >= 6


async def test_graph_persists_after_store_restart(
    graph_client: tuple[AsyncClient, GraphStore, Path, Path],
) -> None:
    client, original_store, graph_path, _ = graph_client
    created = await client.post(
        "/api/v1/nodes",
        json={
            "type": "Thought",
            "title": "持久化验证",
            "content": "关闭图库后仍应保留此节点。",
        },
    )
    node_id = created.json()["node_id"]

    overrides = app.dependency_overrides
    original_store.close()
    reopened = GraphStore(graph_path)
    await reopened.initialize()
    overrides[get_graph_store] = lambda: reopened
    try:
        response = await client.get(f"/api/v1/nodes/{node_id}")
        assert response.status_code == 200
        assert response.json()["title"] == "持久化验证"
    finally:
        reopened.close()


async def test_node_creation_auto_links_and_queues_growth(
    graph_client: tuple[AsyncClient, GraphStore, Path, Path],
) -> None:
    client, _, _, _ = graph_client
    first = (
        await client.post(
            "/api/v1/nodes",
            json={
                "type": "Idea",
                "title": "知识管理自动关联",
                "content": "知识节点应该自动发现相关观点并建立关系。",
                "entity_tags": ["知识管理"],
            },
        )
    ).json()
    second = (
        await client.post(
            "/api/v1/nodes",
            json={
                "type": "Thought",
                "title": "知识管理关系自动发现",
                "content": "知识节点之间需要自动发现语义关系。",
                "entity_tags": ["知识管理"],
            },
        )
    ).json()

    relations = (await client.get(f"/api/v1/nodes/{second['node_id']}/relations")).json()
    assert any(
        relation["status"] == "active"
        and {
            relation["source_node_id"],
            relation["target_node_id"],
        }
        == {first["node_id"], second["node_id"]}
        for relation in relations
    )
    tasks = (await client.get("/api/v1/tasks")).json()
    assert any(
        task["payload_json"].get("options", {}).get("auto_grow") is True
        for task in tasks
    )


async def test_topic_is_induced_from_full_content_not_first_tag(
    graph_client: tuple[AsyncClient, GraphStore, Path, Path],
) -> None:
    client, _, _, _ = graph_client
    node = (
        await client.post(
            "/api/v1/nodes",
            json={
                "type": "Viewpoint",
                "title": "知识管理的失效边界",
                "content": "当组织只追求分类而不追踪证据时，知识管理无法解释观点之间的冲突。",
                "entity_tags": ["分类", "证据", "知识管理"],
            },
        )
    ).json()
    topics = (await client.get("/api/v1/topics")).json()
    assert any(topic["title"] == "知识管理的失效边界" for topic in topics)
    full = (await client.get("/api/v1/graph/full")).json()
    assert any(
        relation["relation_type"] == "topic_membership"
        and relation["source_node_id"] == node["node_id"]
        for relation in full["relations"]
    )


async def test_node_change_replaces_inappropriate_topics(
    graph_client: tuple[AsyncClient, GraphStore, Path, Path],
) -> None:
    client, _, _, _ = graph_client
    node = (
        await client.post(
            "/api/v1/nodes",
            json={
                "type": "Idea",
                "title": "知识管理的失效边界",
                "content": "分类无法解释知识之间的冲突。",
                "entity_tags": ["知识管理"],
            },
        )
    ).json()
    first_topics = (await client.get("/api/v1/topics")).json()
    old_topic = next(
        topic for topic in first_topics if topic["title"] == "知识管理的失效边界"
    )

    updated = await client.patch(
        f"/api/v1/nodes/{node['node_id']}",
        json={
            "title": "员工工作餐体验",
            "content": "员工希望工作餐增加更多蔬菜和低油选择。",
            "entity_tags": ["餐饮", "员工体验"],
            "expected_version": node["version"],
            "change_reason": "节点内容发生变化",
        },
    )
    assert updated.status_code == 200, updated.text

    full = (await client.get("/api/v1/graph/full")).json()
    memberships = [
        relation
        for relation in full["relations"]
        if relation["relation_type"] == "topic_membership"
        and relation["source_node_id"] == node["node_id"]
    ]
    topic_titles = {
        item["title"]
        for item in full["nodes"]
        if item["node_id"] in {relation["target_node_id"] for relation in memberships}
    }
    assert "员工工作餐体验" in topic_titles
    assert "知识管理的失效边界" not in topic_titles
    assert old_topic["node_id"] not in {item["node_id"] for item in full["nodes"]}


async def test_topic_resolution_reuses_existing_root(
    graph_client: tuple[AsyncClient, GraphStore, Path, Path],
) -> None:
    client, _, _, _ = graph_client
    await client.post(
        "/api/v1/nodes",
        json={
            "type": "Idea",
            "title": "知识管理自动化",
            "content": "用知识图谱自动发现矛盾与互补关系。",
            "entity_tags": ["知识管理"],
        },
    )

    first = await client.post(
        "/api/v1/topics/resolve",
        json={"topic": "知识管理", "link_existing": True},
    )
    second = await client.post(
        "/api/v1/topics/resolve",
        json={"topic": "知识管理", "link_existing": True},
    )

    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert first.json()["topic"]["type"] == "TopicRoot"
    assert second.json()["reused"] is True
    assert second.json()["topic"]["node_id"] == first.json()["topic"]["node_id"]
    full = await client.get("/api/v1/graph/full")
    assert full.status_code == 200
    assert any(
        relation["relation_type"] == "topic_membership"
        for relation in full.json()["relations"]
    )


async def test_growth_and_quality_endpoints(
    graph_client: tuple[AsyncClient, GraphStore, Path, Path],
) -> None:
    client, _, _, _ = graph_client
    status = await client.get("/api/v1/growth/status")
    assert status.status_code == 200, status.text
    assert status.json()["policy"]["max_nodes_per_run"] == 3

    updated = await client.patch(
        "/api/v1/growth/policy",
        json={"max_nodes_per_run": 2, "min_value_score": 0.6},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["max_nodes_per_run"] == 2

    quality = await client.get("/api/v1/quality/summary")
    assert quality.status_code == 200, quality.text
    assert "overview" in quality.json()


async def test_permanent_delete_removes_connected_edges(
    graph_client: tuple[AsyncClient, GraphStore, Path, Path],
) -> None:
    client, _, _, _ = graph_client
    first = (
        await client.post(
            "/api/v1/nodes",
            json={
                "type": "Idea",
                "title": "待删除节点",
                "content": "删除时应当清理全部连接关系。",
            },
        )
    ).json()
    second = (
        await client.post(
            "/api/v1/nodes",
            json={
                "type": "Thought",
                "title": "保留节点",
                "content": "删除另一个节点后仍应存在。",
            },
        )
    ).json()
    await client.post(
        "/api/v1/relations",
        json={
            "source_node_id": first["node_id"],
            "target_node_id": second["node_id"],
            "relation_type": "similar",
        },
    )

    deleted = await client.delete(
        f"/api/v1/nodes/{first['node_id']}/permanent",
        params={"expected_version": first["version"]},
    )
    assert deleted.status_code == 204
    assert (await client.get(f"/api/v1/nodes/{first['node_id']}")).status_code == 404
    remaining_relations = await client.get(
        f"/api/v1/nodes/{second['node_id']}/relations"
    )
    assert remaining_relations.json() == []


async def test_topic_root_cannot_be_deleted(
    graph_client: tuple[AsyncClient, GraphStore, Path, Path],
) -> None:
    client, _, _, _ = graph_client
    topic = (
        await client.post(
            "/api/v1/topics/resolve",
            json={"topic": "受保护主题", "link_existing": False},
        )
    ).json()["topic"]
    deleted = await client.delete(
        f"/api/v1/nodes/{topic['node_id']}/permanent",
        params={"expected_version": topic["version"]},
    )
    assert deleted.status_code == 409
    assert deleted.json()["error"]["code"] == "topic_root_protected"


async def test_fingerprint_cascade_suppresses_exact_duplicate(
    graph_client: tuple[AsyncClient, GraphStore, Path, Path],
) -> None:
    client, _, _, _ = graph_client
    payload = {
        "type": "Idea",
        "title": "指纹去重验证",
        "content": "完全相同的知识内容不应重复创建节点。",
        "entity_tags": ["指纹"],
        "source_ids": ["source-a"],
    }
    first = await client.post("/api/v1/nodes", json=payload)
    second = await client.post(
        "/api/v1/nodes",
        json={**payload, "source_ids": ["source-b"]},
    )

    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    assert second.json()["node_id"] == first.json()["node_id"]
    assert set(second.json()["source_ids"]) == {"source-a", "source-b"}
    events = (await client.get("/api/v1/events")).json()
    assert any(event["type"] == "node.duplicate_suppressed" for event in events)


async def test_content_update_recomputes_fingerprint(
    graph_client: tuple[AsyncClient, GraphStore, Path, Path],
) -> None:
    client, _, _, _ = graph_client
    node = (
        await client.post(
            "/api/v1/nodes",
            json={
                "type": "Thought",
                "title": "原始指纹",
                "content": "这是一段原始内容。",
            },
        )
    ).json()
    before = node["content_hash"]
    updated = await client.patch(
        f"/api/v1/nodes/{node['node_id']}",
        json={
            "content": "内容已经发生实质变化。",
            "expected_version": node["version"],
        },
    )

    assert updated.status_code == 200, updated.text
    assert updated.json()["content_hash"] != before
    fetched = await client.get(f"/api/v1/nodes/{node['node_id']}")
    assert fetched.json()["content_hash"] == updated.json()["content_hash"]


async def test_merge_and_split_preserve_history(
    graph_client: tuple[AsyncClient, GraphStore, Path, Path],
) -> None:
    client, _, _, _ = graph_client
    primary = (
        await client.post(
            "/api/v1/nodes",
            json={
                "type": "Idea",
                "title": "图谱式知识管理",
                "content": "用关系组织灵感。",
                "entity_tags": ["知识"],
                "source_ids": ["source-a"],
            },
        )
    ).json()
    duplicate = (
        await client.post(
            "/api/v1/nodes",
            json={
                "type": "Idea",
                "title": "关系化知识库",
                "content": "让想法形成网络。",
                "entity_tags": ["图谱"],
                "source_ids": ["source-b"],
            },
        )
    ).json()

    merged = await client.post(
        "/api/v1/nodes/merge",
        json={
            "primary_node_id": primary["node_id"],
            "duplicate_node_ids": [duplicate["node_id"]],
            "title": "图谱式知识管理系统",
            "reason": "两节点表达同一方向",
        },
    )
    assert merged.status_code == 200, merged.text
    assert set(merged.json()["source_ids"]) == {"source-a", "source-b"}
    duplicate_after = await client.get(f"/api/v1/nodes/{duplicate['node_id']}")
    assert duplicate_after.json()["status"] == "archived"

    split = await client.post(
        f"/api/v1/nodes/{primary['node_id']}/split",
        json={
            "parts": [
                {
                    "type": "Idea",
                    "title": "关系发现",
                    "content": "主动发现知识之间的关系。",
                },
                {
                    "type": "Idea",
                    "title": "知识演化",
                    "content": "记录知识如何被修正和取代。",
                },
            ],
            "reason": "拆分两个独立方向",
        },
    )
    assert split.status_code == 201, split.text
    assert len(split.json()) == 2
    original = await client.get(f"/api/v1/nodes/{primary['node_id']}")
    assert original.json()["status"] == "archived"


async def test_topic_governance_and_node_topic_assignment(
    graph_client: tuple[AsyncClient, GraphStore, Path, Path],
) -> None:
    client, _, _, _ = graph_client
    node = (
        await client.post(
            "/api/v1/nodes",
            json={
                "type": "Idea",
                "title": "主题治理",
                "content": "节点需要支持人工调整主题归属。",
            },
        )
    ).json()
    first = (
        await client.post(
            "/api/v1/topics/resolve",
            json={"topic": "主题治理", "link_existing": False},
        )
    ).json()["topic"]
    second = (
        await client.post(
            "/api/v1/topics/resolve",
            json={"topic": "员工餐饮体验", "link_existing": False},
        )
    ).json()["topic"]

    assigned = await client.patch(
        f"/api/v1/nodes/{node['node_id']}/topics",
        json={
            "topic_ids": [first["node_id"], second["node_id"]],
            "expected_version": node["version"],
        },
    )
    assert assigned.status_code == 200, assigned.text
    detail = await client.get(f"/api/v1/topics/{first['node_id']}")
    assert detail.status_code == 200, detail.text
    assert any(
        member["node"]["node_id"] == node["node_id"]
        for member in detail.json()["members"]
    )
    second_current = (await client.get(f"/api/v1/topics/{second['node_id']}")).json()["topic"]

    updated = await client.patch(
        f"/api/v1/topics/{second['node_id']}",
        json={
            "title": "餐饮体验治理",
            "aliases": ["餐饮体验"],
            "quality_score": 0.8,
            "expected_version": second_current["version"],
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["title"] == "餐饮体验治理"


async def test_growth_pause_and_suppression_endpoints(
    graph_client: tuple[AsyncClient, GraphStore, Path, Path],
) -> None:
    client, _, _, _ = graph_client
    paused = await client.post("/api/v1/growth/pause")
    assert paused.status_code == 200, paused.text
    status = await client.get("/api/v1/growth/status")
    assert status.json()["paused"] is True
    resumed = await client.post("/api/v1/growth/resume")
    assert resumed.status_code == 200, resumed.text
    suppressed = await client.get("/api/v1/growth/suppressed")
    assert suppressed.status_code == 200, suppressed.text
    quality_suppressed = await client.get("/api/v1/quality/suppressed")
    assert quality_suppressed.status_code == 200, quality_suppressed.text


async def test_node_activity_and_rollback(
    graph_client: tuple[AsyncClient, GraphStore, Path, Path],
) -> None:
    client, _, _, _ = graph_client
    created = (
        await client.post(
            "/api/v1/nodes",
            json={
                "type": "Thought",
                "title": "可回滚节点",
                "content": "初始内容。",
            },
        )
    ).json()
    updated = (
        await client.patch(
            f"/api/v1/nodes/{created['node_id']}",
            json={
                "content": "更新后的内容。",
                "expected_version": created["version"],
            },
        )
    ).json()
    activity = await client.get(f"/api/v1/nodes/{created['node_id']}/activity")
    assert activity.status_code == 200, activity.text
    assert len(activity.json()["versions"]) >= 2
    initial_version = next(
        item
        for item in activity.json()["versions"]
        if item["snapshot"]["content"] == "初始内容。"
    )
    rolled_back = await client.post(
        f"/api/v1/nodes/{created['node_id']}/rollback",
        json={
            "version_id": initial_version["version_id"],
            "expected_version": updated["version"],
        },
    )
    assert rolled_back.status_code == 200, rolled_back.text
    assert rolled_back.json()["content"] == "初始内容。"
