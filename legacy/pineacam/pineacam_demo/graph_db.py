from __future__ import annotations

import hashlib
import json
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import ladybug

from pineacam_demo.local_ai import discover_relations

KNOWLEDGE_KINDS = ("Inspiration", "Idea", "Viewpoint", "Thought", "Reference")
RELATION_TYPES = (
    "similar",
    "complementary",
    "tension",
    "causal",
    "fusible",
    "hypernym",
    "evolves_to",
    "supports",
    "contradicts",
    "derived_from",
    "supersedes",
)

VERTEX_COLUMNS = (
    "id",
    "kind",
    "title",
    "content",
    "summary",
    "tags",
    "privacy_level",
    "source_id",
    "model_id",
    "payload",
    "idempotency_key",
    "created_at",
    "updated_at",
)
VERTEX_SELECT = ", ".join(f"v.{column}" for column in VERTEX_COLUMNS)


def utcnow() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:20]}"


def json_dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def json_load(value: str | None, fallback: Any) -> Any:
    if not value:
        return fallback
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return fallback


def jsonable(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, list):
        return [jsonable(item) for item in value]
    if isinstance(value, dict):
        return {key: jsonable(item) for key, item in value.items()}
    return value


class GraphStore:
    """Single-process LadybugDB store for sources, knowledge vertices and edges."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.graph_path = data_dir / "weavemind.lbug"
        self.object_dir = data_dir / "objects"
        self.sync_dir = data_dir / "sync"
        self.temp_dir = data_dir / "tmp"
        self._lock = threading.RLock()
        for directory in (self.data_dir, self.object_dir, self.sync_dir, self.temp_dir):
            directory.mkdir(parents=True, exist_ok=True)
        self.database = ladybug.Database(str(self.graph_path))
        self.connection = ladybug.Connection(self.database)

    def initialize(self) -> None:
        self._execute(
            """
            CREATE NODE TABLE IF NOT EXISTS Vertex(
                id STRING,
                kind STRING,
                title STRING,
                content STRING,
                summary STRING,
                tags STRING[],
                privacy_level STRING,
                source_id STRING,
                model_id STRING,
                payload STRING,
                idempotency_key STRING,
                created_at TIMESTAMP,
                updated_at TIMESTAMP,
                PRIMARY KEY(id)
            )
            """
        )
        self._execute(
            """
            CREATE REL TABLE IF NOT EXISTS Edge(
                FROM Vertex TO Vertex,
                edge_id STRING,
                edge_type STRING,
                confidence DOUBLE,
                reason STRING,
                created_at TIMESTAMP,
                updated_at TIMESTAMP
            )
            """
        )
        count = int(
            self._query(
                "MATCH (v:Vertex) WHERE v.kind IN $kinds RETURN count(v)",
                {"kinds": list(KNOWLEDGE_KINDS)},
            )[0][0]
        )
        if count == 0:
            self._seed()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self._lock:
            self._execute("BEGIN TRANSACTION")
            try:
                yield
            except Exception:
                with suppress(RuntimeError):
                    self._execute("ROLLBACK")
                raise
            else:
                self._execute("COMMIT")

    def close(self) -> None:
        with self._lock:
            self.connection.close()
            self.database.close()

    def stats(self) -> dict[str, int]:
        node_count = self._query(
            "MATCH (v:Vertex) WHERE v.kind IN $kinds RETURN count(v)",
            {"kinds": list(KNOWLEDGE_KINDS)},
        )[0][0]
        source_count = self._query(
            "MATCH (v:Vertex {kind: 'source'}) RETURN count(v)"
        )[0][0]
        relation_count = self._query(
            """
            MATCH (a:Vertex)-[e:Edge]->(b:Vertex)
            WHERE a.kind IN $kinds AND b.kind IN $kinds
            RETURN count(e)
            """,
            {"kinds": list(KNOWLEDGE_KINDS)},
        )[0][0]
        event_count = self._query(
            "MATCH (v:Vertex {kind: 'event'}) RETURN count(v)"
        )[0][0]
        return {
            "nodes": int(node_count),
            "relations": int(relation_count),
            "sources": int(source_count),
            "events": int(event_count),
        }

    def list_nodes(self, limit: int = 200) -> list[dict[str, Any]]:
        rows = self._query(
            f"""
            MATCH (v:Vertex)
            WHERE v.kind IN $kinds
            RETURN {VERTEX_SELECT}
            ORDER BY v.created_at DESC
            LIMIT $limit
            """,
            {"kinds": list(KNOWLEDGE_KINDS), "limit": limit},
        )
        return [self._vertex(row) for row in rows]

    def get_node(self, node_id: str) -> dict[str, Any] | None:
        rows = self._query(
            f"""
            MATCH (v:Vertex)
            WHERE v.id = $node_id AND v.kind IN $kinds
            RETURN {VERTEX_SELECT}
            """,
            {"node_id": node_id, "kinds": list(KNOWLEDGE_KINDS)},
        )
        return self._vertex(rows[0]) if rows else None

    def list_relations(self) -> list[dict[str, Any]]:
        rows = self._query(
            """
            MATCH (a:Vertex)-[e:Edge]->(b:Vertex)
            WHERE a.kind IN $kinds AND b.kind IN $kinds
            RETURN e.edge_id, e.edge_type, e.confidence, e.reason,
                   a.id, b.id, e.created_at, e.updated_at
            ORDER BY e.created_at DESC
            """,
            {"kinds": list(KNOWLEDGE_KINDS)},
        )
        return [
            {
                "id": row[0],
                "relation_type": row[1],
                "confidence": float(row[2]),
                "reason": row[3],
                "source_node_id": row[4],
                "target_node_id": row[5],
                "created_at": jsonable(row[6]),
                "updated_at": jsonable(row[7]),
            }
            for row in rows
        ]

    def list_sources(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self._query(
            f"""
            MATCH (v:Vertex {{kind: 'source'}})
            RETURN {VERTEX_SELECT}
            ORDER BY v.created_at DESC
            LIMIT $limit
            """,
            {"limit": limit},
        )
        result = []
        for row in rows:
            vertex = self._vertex(row)
            payload = json_load(vertex.pop("payload"), {})
            result.append(
                {
                    **vertex,
                    "input_mode": payload.get("input_mode", ""),
                    "raw_text": vertex["content"],
                    "object_refs": payload.get("object_refs", []),
                    "payload_hash": payload.get("payload_hash", ""),
                }
            )
        return result

    def ingest(
        self,
        *,
        text: str,
        input_mode: str,
        privacy_level: str,
        prepared: dict[str, Any],
        object_refs: list[dict[str, Any]],
        model_id: str,
        idempotency_key: str,
        relation_candidates: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        digest = hashlib.sha256(
            json_dump(
                {
                    "text": text,
                    "input_mode": input_mode,
                    "privacy_level": privacy_level,
                    "objects": object_refs,
                }
            ).encode()
        ).hexdigest()
        with self.transaction():
            existing = self._query(
                """
                MATCH (s:Vertex {kind: 'source'})-[p:Edge]->(n:Vertex)
                WHERE s.idempotency_key = $key AND p.edge_type = 'produces'
                RETURN n.id
                LIMIT 1
                """,
                {"key": idempotency_key},
            )
            if existing:
                return {"duplicate": True, "node": self.get_node(existing[0][0])}

            created = utcnow()
            source_id = new_id("src")
            node_id = new_id("node")
            source_payload = {
                "input_mode": input_mode,
                "object_refs": object_refs,
                "payload_hash": digest,
            }
            self._create_vertex(
                vertex_id=source_id,
                kind="source",
                title=input_mode,
                content=text,
                summary="",
                tags=[],
                privacy_level=privacy_level,
                source_id="",
                model_id="",
                payload=json_dump(source_payload),
                idempotency_key=idempotency_key,
                created_at=created,
                updated_at=created,
            )
            self._create_vertex(
                vertex_id=node_id,
                kind="Inspiration",
                title=prepared["title"],
                content=prepared["content"],
                summary=prepared["summary"],
                tags=prepared["tags"],
                privacy_level=privacy_level,
                source_id=source_id,
                model_id=model_id,
                payload="{}",
                idempotency_key="",
                created_at=created,
                updated_at=created,
            )
            self._create_edge(
                source_id=source_id,
                target_id=node_id,
                edge_type="produces",
                confidence=1.0,
                reason="来源派生知识节点",
                created_at=created,
            )
            existing_nodes = [
                self._vertex(row)
                for row in self._query(
                    f"""
                    MATCH (v:Vertex)
                    WHERE v.kind IN $kinds AND v.id <> $node_id
                    RETURN {VERTEX_SELECT}
                    """,
                    {"kinds": list(KNOWLEDGE_KINDS), "node_id": node_id},
                )
            ]
            candidates = (
                relation_candidates
                if relation_candidates is not None
                else discover_relations(
                    {
                        "id": node_id,
                        "title": prepared["title"],
                        "content": prepared["content"],
                        "tags": prepared["tags"],
                    },
                    existing_nodes,
                )
            )
            relation_ids: list[str] = []
            for candidate in candidates:
                relation_id = self._create_edge(
                    source_id=node_id,
                    target_id=candidate["target_node_id"],
                    edge_type=candidate["relation_type"],
                    confidence=candidate["confidence"],
                    reason=candidate["reason"],
                    created_at=created,
                )
                candidate["id"] = relation_id
                relation_ids.append(relation_id)
            self._event(
                "source.captured",
                source_id,
                {
                    "source_id": source_id,
                    "input_mode": input_mode,
                    "object_count": len(object_refs),
                },
            )
            self._event(
                "node.created",
                node_id,
                {
                    "node_id": node_id,
                    "title": prepared["title"],
                    "relation_ids": relation_ids,
                },
            )
        return {
            "duplicate": False,
            "source": {
                "id": source_id,
                "input_mode": input_mode,
                "privacy_level": privacy_level,
                "object_refs": object_refs,
            },
            "node": self.get_node(node_id),
            "relations_created": candidates,
        }

    def create_expansion(
        self,
        *,
        center_node: dict[str, Any],
        prepared: dict[str, Any],
        model_id: str,
    ) -> dict[str, Any]:
        created = utcnow()
        node_id = new_id("node")
        with self.transaction():
            self._create_vertex(
                vertex_id=node_id,
                kind="Idea",
                title=prepared["title"],
                content=prepared["content"],
                summary=prepared["summary"],
                tags=prepared["tags"],
                privacy_level=center_node["privacy_level"],
                source_id="",
                model_id=model_id,
                payload="{}",
                idempotency_key="",
                created_at=created,
                updated_at=created,
            )
            relation_id = self._create_edge(
                source_id=center_node["id"],
                target_id=node_id,
                edge_type="evolves_to",
                confidence=0.76,
                reason="由中心节点自动生成的深化关系",
                created_at=created,
            )
            self._event(
                "node.proposed",
                node_id,
                {
                    "node_id": node_id,
                    "center_node_id": center_node["id"],
                    "model": model_id,
                    "relation_id": relation_id,
                },
            )
        return {
            "node": self.get_node(node_id),
            "relation_id": relation_id,
            "center_node_id": center_node["id"],
        }

    def update_node(self, node_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        current = self.get_node(node_id)
        if current is None:
            raise KeyError(node_id)
        allowed = {"kind", "title", "content", "summary", "tags", "privacy_level"}
        updates = {key: value for key, value in changes.items() if key in allowed}
        if not updates:
            raise ValueError("没有可修改的节点字段")
        if "kind" in updates and updates["kind"] not in KNOWLEDGE_KINDS:
            raise ValueError("节点类型无效")
        if "privacy_level" in updates and updates["privacy_level"] not in {
            "L0",
            "L1",
            "L2",
            "L3",
        }:
            raise ValueError("隐私等级无效")
        updates["updated_at"] = utcnow()
        assignments = []
        params: dict[str, Any] = {"node_id": node_id}
        for index, (column, value) in enumerate(updates.items()):
            key = f"value_{index}"
            params[key] = value
            if column == "updated_at":
                assignments.append(f"v.{column} = CAST(${key} AS TIMESTAMP)")
            else:
                assignments.append(f"v.{column} = ${key}")
        with self.transaction():
            self._execute(
                f"MATCH (v:Vertex {{id: $node_id}}) SET {', '.join(assignments)}",
                params,
            )
            self._event("node.updated", node_id, {"node_id": node_id, "fields": list(updates)})
        result = self.get_node(node_id)
        if result is None:
            raise RuntimeError("节点更新后无法读取")
        return result

    def create_manual_relation(
        self,
        *,
        source_node_id: str,
        target_node_id: str,
        relation_type: str,
        confidence: float,
        reason: str,
    ) -> dict[str, Any]:
        if relation_type not in RELATION_TYPES:
            raise ValueError("关系类型无效")
        if not 0 <= confidence <= 1:
            raise ValueError("关系置信度必须在 0 到 1 之间")
        if self.get_node(source_node_id) is None or self.get_node(target_node_id) is None:
            raise KeyError("node")
        created = utcnow()
        with self.transaction():
            relation_id = self._create_edge(
                source_id=source_node_id,
                target_id=target_node_id,
                edge_type=relation_type,
                confidence=confidence,
                reason=reason,
                created_at=created,
            )
            self._event(
                "relation.created",
                source_node_id,
                {
                    "relation_id": relation_id,
                    "source_node_id": source_node_id,
                    "target_node_id": target_node_id,
                    "relation_type": relation_type,
                    "manual": True,
                },
            )
        return self.get_relation(relation_id)

    def get_relation(self, relation_id: str) -> dict[str, Any]:
        rows = self._query(
            """
            MATCH (a:Vertex)-[e:Edge]->(b:Vertex)
            WHERE e.edge_id = $relation_id
            RETURN e.edge_id, e.edge_type, e.confidence, e.reason,
                   a.id, b.id, e.created_at, e.updated_at
            """,
            {"relation_id": relation_id},
        )
        if not rows:
            raise KeyError(relation_id)
        row = rows[0]
        return {
            "id": row[0],
            "relation_type": row[1],
            "confidence": float(row[2]),
            "reason": row[3],
            "source_node_id": row[4],
            "target_node_id": row[5],
            "created_at": jsonable(row[6]),
            "updated_at": jsonable(row[7]),
        }

    def update_relation(self, relation_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        current = self.get_relation(relation_id)
        allowed = {"relation_type", "confidence", "reason"}
        updates = {key: value for key, value in changes.items() if key in allowed}
        if not updates:
            raise ValueError("没有可修改的关系字段")
        if "relation_type" in updates and updates["relation_type"] not in RELATION_TYPES:
            raise ValueError("关系类型无效")
        if "confidence" in updates:
            updates["confidence"] = float(updates["confidence"])
            if not 0 <= updates["confidence"] <= 1:
                raise ValueError("关系置信度必须在 0 到 1 之间")
        updates["updated_at"] = utcnow()
        assignments = []
        params: dict[str, Any] = {"relation_id": relation_id}
        for index, (column, value) in enumerate(updates.items()):
            key = f"value_{index}"
            params[key] = value
            if column == "updated_at":
                assignments.append(f"e.{column} = CAST(${key} AS TIMESTAMP)")
            elif column == "relation_type":
                assignments.append(f"e.edge_type = ${key}")
            else:
                assignments.append(f"e.{column} = ${key}")
        with self.transaction():
            self._execute(
                """
                MATCH (a:Vertex)-[e:Edge {edge_id: $relation_id}]->(b:Vertex)
                SET """ + ", ".join(assignments),
                params,
            )
            self._event(
                "relation.updated",
                current["source_node_id"],
                {"relation_id": relation_id, "fields": list(updates), "manual": True},
            )
        return self.get_relation(relation_id)

    def delete_relation(self, relation_id: str) -> None:
        current = self.get_relation(relation_id)
        with self.transaction():
            self._execute(
                """
                MATCH (a:Vertex)-[e:Edge {edge_id: $relation_id}]->(b:Vertex)
                DELETE e
                """,
                {"relation_id": relation_id},
            )
            self._event(
                "relation.deleted",
                current["source_node_id"],
                {"relation_id": relation_id, "manual": True},
            )

    def add_sync_snapshot(
        self,
        *,
        target_kind: str,
        target_ref: str,
        snapshot_name: str,
        snapshot_sha256: str,
        snapshot_size: int,
        verification: str,
    ) -> dict[str, Any]:
        snapshot_id = new_id("sync")
        created = utcnow()
        payload = {
            "id": snapshot_id,
            "target_kind": target_kind,
            "target_ref": target_ref,
            "snapshot_name": snapshot_name,
            "snapshot_sha256": snapshot_sha256,
            "snapshot_size": snapshot_size,
            "verification": verification,
            "created_at": created,
        }
        with self.transaction():
            self._create_vertex(
                vertex_id=snapshot_id,
                kind="sync",
                title=snapshot_name,
                content="",
                summary="",
                tags=[],
                privacy_level="L3",
                source_id="",
                model_id="",
                payload=json_dump(payload),
                idempotency_key="",
                created_at=created,
                updated_at=created,
            )
            self._event("sync.completed", snapshot_id, payload)
        return payload

    def list_sync_snapshots(self, limit: int = 20) -> list[dict[str, Any]]:
        rows = self._query(
            """
            MATCH (v:Vertex {kind: 'sync'})
            RETURN v.payload
            ORDER BY v.created_at DESC
            LIMIT $limit
            """,
            {"limit": limit},
        )
        return [json_load(row[0], {}) for row in rows]

    def write_object(self, content: bytes, extension: str) -> dict[str, Any]:
        digest = hashlib.sha256(content).hexdigest()
        path = self.object_dir / f"{digest}.{extension.lstrip('.') or 'bin'}"
        if not path.exists():
            path.write_bytes(content)
            path.chmod(0o600)
        return {"object_id": digest, "path": str(path), "size": len(content)}

    def export_graph(self) -> dict[str, Any]:
        vertex_rows = self._query(
            f"MATCH (v:Vertex) RETURN {VERTEX_SELECT} ORDER BY v.created_at"
        )
        edge_rows = self._query(
            """
            MATCH (a:Vertex)-[e:Edge]->(b:Vertex)
            RETURN a.id, b.id, e.edge_id, e.edge_type, e.confidence, e.reason,
                   e.created_at, e.updated_at
            ORDER BY e.created_at
            """
        )
        return {
            "format": "weavemind-graph-v1",
            "vertices": [
                {
                    column: jsonable(value)
                    for column, value in zip(VERTEX_COLUMNS, row, strict=True)
                }
                for row in vertex_rows
            ],
            "edges": [
                {
                    "source_id": row[0],
                    "target_id": row[1],
                    "id": row[2],
                    "relation_type": row[3],
                    "confidence": float(row[4]),
                    "reason": row[5],
                    "created_at": jsonable(row[6]),
                    "updated_at": jsonable(row[7]),
                }
                for row in edge_rows
            ],
        }

    def _seed(self) -> None:
        created = utcnow()
        source_id = "src_seed"
        with self.transaction():
            self._create_vertex(
                vertex_id=source_id,
                kind="source",
                title="system",
                content="演示种子：知识管理与矛盾发现",
                summary="",
                tags=[],
                privacy_level="L1",
                source_id="",
                model_id="",
                payload=json_dump({"input_mode": "system", "object_refs": []}),
                idempotency_key="seed",
                created_at=created,
                updated_at=created,
            )
            seeds = [
                (
                    "node_seed_1",
                    "个人知识管理不应该只做分类，还应主动发现想法之间的矛盾和融合机会。",
                    ["知识管理", "矛盾", "融合"],
                ),
                (
                    "node_seed_2",
                    "分类和检索能降低找回灵感的成本，但无法替代对关系质量的判断。",
                    ["检索", "关系", "治理"],
                ),
            ]
            for node_id, content, node_tags in seeds:
                self._create_vertex(
                    vertex_id=node_id,
                    kind="Inspiration",
                    title=content[:36],
                    content=content,
                    summary=content,
                    tags=node_tags,
                    privacy_level="L1",
                    source_id=source_id,
                    model_id="seed",
                    payload="{}",
                    idempotency_key="",
                    created_at=created,
                    updated_at=created,
                )
                self._create_edge(
                    source_id=source_id,
                    target_id=node_id,
                    edge_type="produces",
                    confidence=1.0,
                    reason="种子来源派生知识节点",
                    created_at=created,
                )
            self._create_edge(
                source_id="node_seed_1",
                target_id="node_seed_2",
                edge_type="complementary",
                confidence=0.83,
                reason="一个强调主动发现，另一个强调检索与治理的边界",
                created_at=created,
            )
            self._event(
                "demo.seeded",
                "node_seed_1",
                {"message": "松果CAM 图数据库 DEMO 已初始化", "node_count": 2},
            )

    def _create_vertex(
        self,
        *,
        vertex_id: str,
        kind: str,
        title: str,
        content: str,
        summary: str,
        tags: list[str],
        privacy_level: str,
        source_id: str,
        model_id: str,
        payload: str,
        idempotency_key: str,
        created_at: str,
        updated_at: str,
    ) -> None:
        self._execute(
            """
            CREATE (:Vertex {
                id: $id,
                kind: $kind,
                title: $title,
                content: $content,
                summary: $summary,
                tags: $tags,
                privacy_level: $privacy_level,
                source_id: $source_id,
                model_id: $model_id,
                payload: $payload,
                idempotency_key: $idempotency_key,
                created_at: CAST($created_at AS TIMESTAMP),
                updated_at: CAST($updated_at AS TIMESTAMP)
            })
            """,
            {
                "id": vertex_id,
                "kind": kind,
                "title": title,
                "content": content,
                "summary": summary,
                "tags": tags,
                "privacy_level": privacy_level,
                "source_id": source_id,
                "model_id": model_id,
                "payload": payload,
                "idempotency_key": idempotency_key,
                "created_at": created_at,
                "updated_at": updated_at,
            },
        )

    def _create_edge(
        self,
        *,
        source_id: str,
        target_id: str,
        edge_type: str,
        confidence: float,
        reason: str,
        created_at: str,
    ) -> str:
        edge_id = new_id("edge")
        self._execute(
            """
            MATCH (a:Vertex {id: $source_id}), (b:Vertex {id: $target_id})
            CREATE (a)-[:Edge {
                edge_id: $edge_id,
                edge_type: $edge_type,
                confidence: $confidence,
                reason: $reason,
                created_at: CAST($created_at AS TIMESTAMP),
                updated_at: CAST($created_at AS TIMESTAMP)
            }]->(b)
            """,
            {
                "source_id": source_id,
                "target_id": target_id,
                "edge_id": edge_id,
                "edge_type": edge_type,
                "confidence": confidence,
                "reason": reason,
                "created_at": created_at,
            },
        )
        return edge_id

    def _event(self, event_type: str, target_id: str, payload: dict[str, Any]) -> str:
        event_id = new_id("event")
        created = utcnow()
        self._create_vertex(
            vertex_id=event_id,
            kind="event",
            title=event_type,
            content="",
            summary="",
            tags=[],
            privacy_level="L3",
            source_id="",
            model_id="",
            payload=json_dump(payload),
            idempotency_key="",
            created_at=created,
            updated_at=created,
        )
        if target_id:
            self._create_edge(
                source_id=event_id,
                target_id=target_id,
                edge_type="records",
                confidence=1.0,
                reason="事件关联实体",
                created_at=created,
            )
        return event_id

    @staticmethod
    def _vertex(row: list[Any]) -> dict[str, Any]:
        vertex = {
            column: jsonable(value)
            for column, value in zip(VERTEX_COLUMNS, row, strict=True)
        }
        vertex["tags"] = list(vertex.get("tags") or [])
        return vertex

    def _execute(self, query: str, params: dict[str, Any] | None = None) -> None:
        self._query(query, params)

    def _query(
        self,
        query: str,
        params: dict[str, Any] | None = None,
    ) -> list[list[Any]]:
        with self._lock:
            result = self.connection.execute(query, params or {})
            if isinstance(result, list):
                return [list(row) for item in result for row in item.get_all()]
            try:
                return result.get_all()
            finally:
                result.close()
