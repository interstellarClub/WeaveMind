from datetime import UTC, datetime
from typing import Any

from app.repositories.ladybug.database import GraphStore


def _node_from_row(row: list[Any]) -> dict[str, Any]:
    values = dict(zip(_NODE_QUERY_COLUMNS, row, strict=True))
    for key in ("created_at", "updated_at"):
        value = values[key]
        if isinstance(value, datetime) and value.tzinfo is None:
            values[key] = value.replace(tzinfo=UTC)
    return values


def _relation_from_row(row: list[Any]) -> dict[str, Any]:
    values = dict(zip(_RELATION_QUERY_COLUMNS, row, strict=True))
    for key in ("created_at", "updated_at"):
        value = values[key]
        if isinstance(value, datetime) and value.tzinfo is None:
            values[key] = value.replace(tzinfo=UTC)
    return values


_NODE_QUERY_COLUMNS = (
    "node_id",
    "owner_id",
    "type",
    "title",
    "content",
    "content_summary",
    "entity_tags",
    "status",
    "privacy_level",
    "source_ids",
    "embedding_model",
    "created_at",
    "updated_at",
    "version",
    "created_by",
    "layout_x",
    "layout_y",
)
_NODE_SELECT = ", ".join(f"n.{column}" for column in _NODE_QUERY_COLUMNS)

_RELATION_QUERY_COLUMNS = (
    "relation_id",
    "relation_type",
    "status",
    "confidence",
    "activity_weight",
    "evidence_refs",
    "reason",
    "created_by",
    "created_at",
    "updated_at",
    "version",
    "source_node_id",
    "target_node_id",
)
_RELATION_SELECT = (
    "r.relation_id, r.relation_type, r.status, r.confidence, r.activity_weight, "
    "r.evidence_refs, r.reason, r.created_by, r.created_at, r.updated_at, "
    "r.version, a.node_id, b.node_id"
)


class GraphRepository:
    def __init__(self, store: GraphStore) -> None:
        self.store = store

    async def create_node(self, node: dict[str, Any]) -> dict[str, Any]:
        query = """CREATE (:KnowledgeNode {
            node_id: $node_id,
            owner_id: $owner_id,
            type: $type,
            title: $title,
            content: $content,
            content_summary: $content_summary,
            entity_tags: $entity_tags,
            status: $status,
            privacy_level: $privacy_level,
            source_ids: $source_ids,
            embedding: [],
            embedding_model: $embedding_model,
            created_at: CAST($created_at AS TIMESTAMP),
            updated_at: CAST($updated_at AS TIMESTAMP),
            version: $version,
            created_by: $created_by,
            layout_x: $layout_x,
            layout_y: $layout_y
        })"""
        params = {
            **node,
            "created_at": node["created_at"].isoformat(),
            "updated_at": node["updated_at"].isoformat(),
        }
        await self.store.write([(query, params)])
        result = await self.get_node(node["node_id"], node["owner_id"])
        if result is None:
            raise RuntimeError("newly written node could not be read back")
        return result

    async def get_node(self, node_id: str, owner_id: str) -> dict[str, Any] | None:
        rows = await self.store.read(
            f"""MATCH (n:KnowledgeNode {{node_id: $node_id, owner_id: $owner_id}})
            RETURN {_NODE_SELECT}""",
            {"node_id": node_id, "owner_id": owner_id},
        )
        return _node_from_row(rows[0]) if rows else None

    async def list_pending_nodes(self, owner_id: str) -> list[dict[str, Any]]:
        rows = await self.store.read(
            f"""MATCH (n:KnowledgeNode {{owner_id: $owner_id}})
            WHERE n.status IN ['staged', 'quarantined']
            RETURN {_NODE_SELECT}
            ORDER BY n.created_at""",
            {"owner_id": owner_id},
        )
        return [_node_from_row(row) for row in rows]

    async def list_nodes(
        self,
        owner_id: str,
        *,
        limit: int,
        include_archived: bool,
    ) -> list[dict[str, Any]]:
        status_filter = (
            "" if include_archived else "WHERE n.status <> 'archived' AND n.status <> 'rejected'"
        )
        rows = await self.store.read(
            f"""MATCH (n:KnowledgeNode {{owner_id: $owner_id}})
            {status_filter}
            RETURN {_NODE_SELECT}
            ORDER BY n.updated_at DESC
            LIMIT $limit""",
            {"owner_id": owner_id, "limit": limit},
        )
        return [_node_from_row(row) for row in rows]

    async def update_node(
        self,
        node_id: str,
        owner_id: str,
        changes: dict[str, Any],
    ) -> dict[str, Any] | None:
        assignments = []
        params: dict[str, Any] = {"node_id": node_id, "owner_id": owner_id}
        for index, (column, value) in enumerate(changes.items()):
            key = f"value_{index}"
            if column in {"created_at", "updated_at"}:
                assignments.append(f"n.{column} = CAST(${key} AS TIMESTAMP)")
                params[key] = value.isoformat()
            else:
                assignments.append(f"n.{column} = ${key}")
                params[key] = value
        query = f"""MATCH (n:KnowledgeNode {{node_id: $node_id, owner_id: $owner_id}})
            SET {", ".join(assignments)}"""
        await self.store.write([(query, params)])
        return await self.get_node(node_id, owner_id)

    async def get_relation(
        self,
        relation_id: str,
        owner_id: str,
    ) -> dict[str, Any] | None:
        rows = await self.store.read(
            f"""MATCH (a:KnowledgeNode)-[r:KnowledgeRelation]->(b:KnowledgeNode)
            WHERE r.relation_id = $relation_id AND a.owner_id = $owner_id
            RETURN {_RELATION_SELECT}""",
            {"relation_id": relation_id, "owner_id": owner_id},
        )
        return _relation_from_row(rows[0]) if rows else None

    async def create_relation(self, relation: dict[str, Any]) -> dict[str, Any]:
        query = """MATCH (a:KnowledgeNode {node_id: $source_node_id, owner_id: $owner_id}),
                       (b:KnowledgeNode {node_id: $target_node_id, owner_id: $owner_id})
            CREATE (a)-[:KnowledgeRelation {
                relation_id: $relation_id,
                relation_type: $relation_type,
                status: $status,
                confidence: $confidence,
                activity_weight: $activity_weight,
                evidence_refs: $evidence_refs,
                reason: $reason,
                created_by: $created_by,
                created_at: CAST($created_at AS TIMESTAMP),
                updated_at: CAST($updated_at AS TIMESTAMP),
                version: $version
            }]->(b)"""
        params = {
            **relation,
            "created_at": relation["created_at"].isoformat(),
            "updated_at": relation["updated_at"].isoformat(),
        }
        await self.store.write([(query, params)])
        result = await self.get_relation(relation["relation_id"], relation["owner_id"])
        if result is None:
            raise RuntimeError("newly written relation could not be read back")
        return result

    async def update_relation(
        self,
        relation_id: str,
        owner_id: str,
        changes: dict[str, Any],
    ) -> dict[str, Any] | None:
        assignments = []
        params: dict[str, Any] = {
            "relation_id": relation_id,
            "owner_id": owner_id,
        }
        for index, (column, value) in enumerate(changes.items()):
            key = f"value_{index}"
            if column in {"created_at", "updated_at"}:
                assignments.append(f"r.{column} = CAST(${key} AS TIMESTAMP)")
                params[key] = value.isoformat()
            else:
                assignments.append(f"r.{column} = ${key}")
                params[key] = value
        query = f"""MATCH (a:KnowledgeNode)-[r:KnowledgeRelation]->(b:KnowledgeNode)
            WHERE r.relation_id = $relation_id AND a.owner_id = $owner_id
            SET {", ".join(assignments)}"""
        await self.store.write([(query, params)])
        return await self.get_relation(relation_id, owner_id)

    async def list_relations_for_node(self, node_id: str, owner_id: str) -> list[dict[str, Any]]:
        rows = await self.store.read(
            f"""MATCH (a:KnowledgeNode)-[r:KnowledgeRelation]-(b:KnowledgeNode)
            WHERE a.owner_id = $owner_id AND (a.node_id = $node_id OR b.node_id = $node_id)
            RETURN {_RELATION_SELECT}""",
            {"node_id": node_id, "owner_id": owner_id},
        )
        return [_relation_from_row(row) for row in rows]

    async def list_pending_relations(self, owner_id: str) -> list[dict[str, Any]]:
        rows = await self.store.read(
            f"""MATCH (a:KnowledgeNode)-[r:KnowledgeRelation]->(b:KnowledgeNode)
            WHERE a.owner_id = $owner_id AND r.status IN ['staged', 'quarantined']
            RETURN {_RELATION_SELECT}
            ORDER BY r.created_at""",
            {"owner_id": owner_id},
        )
        return [_relation_from_row(row) for row in rows]

    async def outgoing_relations(self, node_ids: list[str], owner_id: str) -> list[dict[str, Any]]:
        if not node_ids:
            return []
        rows = await self.store.read(
            f"""MATCH (a:KnowledgeNode)-[r:KnowledgeRelation]->(b:KnowledgeNode)
            WHERE a.owner_id = $owner_id AND a.node_id IN $node_ids
            RETURN {_RELATION_SELECT}""",
            {"node_ids": node_ids, "owner_id": owner_id},
        )
        return [_relation_from_row(row) for row in rows]

    async def overview(self, owner_id: str) -> dict[str, int]:
        node_rows = await self.store.read(
            """MATCH (n:KnowledgeNode {owner_id: $owner_id})
            RETURN count(n) AS total,
                   count(CASE WHEN n.status IN ['staged', 'quarantined'] THEN 1 END) AS pending""",
            {"owner_id": owner_id},
        )
        relation_rows = await self.store.read(
            """MATCH (a:KnowledgeNode)-[r:KnowledgeRelation]->(b:KnowledgeNode)
            WHERE a.owner_id = $owner_id
            RETURN count(r) AS total,
                   count(CASE WHEN r.status IN ['staged', 'quarantined'] THEN 1 END) AS pending""",
            {"owner_id": owner_id},
        )
        return {
            "node_count": int(node_rows[0][0]),
            "pending_nodes": int(node_rows[0][1]),
            "relation_count": int(relation_rows[0][0]),
            "pending_relations": int(relation_rows[0][1]),
        }

    async def all_relations(self, owner_id: str) -> list[dict[str, Any]]:
        rows = await self.store.read(
            f"""MATCH (a:KnowledgeNode)-[r:KnowledgeRelation]->(b:KnowledgeNode)
            WHERE a.owner_id = $owner_id
            RETURN {_RELATION_SELECT}""",
            {"owner_id": owner_id},
        )
        return [_relation_from_row(row) for row in rows]

    async def all_topic_memberships(self, owner_id: str) -> list[dict[str, Any]]:
        rows = await self.store.read(
            """MATCH (n:KnowledgeNode {owner_id: $owner_id})
                     -[r:TopicMembership]->(t:KnowledgeNode)
            RETURN r.membership_id, r.membership_role, r.association_score,
                   r.confidence, r.assigned_by, r.created_at, r.updated_at,
                   n.node_id, t.node_id""",
            {"owner_id": owner_id},
        )
        result = []
        for row in rows:
            created_at = row[5]
            updated_at = row[6]
            if isinstance(created_at, datetime) and created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=UTC)
            if isinstance(updated_at, datetime) and updated_at.tzinfo is None:
                updated_at = updated_at.replace(tzinfo=UTC)
            result.append(
                {
                    "relation_id": str(row[0]),
                    "membership_role": str(row[1]),
                    "association_score": float(row[2]),
                    "confidence": float(row[3]),
                    "assigned_by": str(row[4]),
                    "created_at": created_at,
                    "updated_at": updated_at,
                    "source_node_id": str(row[7]),
                    "target_node_id": str(row[8]),
                }
            )
        return result

    async def delete_topic_memberships_for_node(
        self,
        node_id: str,
        owner_id: str,
    ) -> None:
        await self.store.write(
            [
                (
                    """MATCH (n:KnowledgeNode {node_id: $node_id, owner_id: $owner_id})
                    -[r:TopicMembership]->()
                    DELETE r""",
                    {"node_id": node_id, "owner_id": owner_id},
                )
            ]
        )

    async def count_topic_memberships_for_node(
        self,
        node_id: str,
        owner_id: str,
    ) -> int:
        rows = await self.store.read(
            """MATCH (n:KnowledgeNode {node_id: $node_id, owner_id: $owner_id})
            -[r:TopicMembership]->()
            RETURN count(r)""",
            {"node_id": node_id, "owner_id": owner_id},
        )
        return int(rows[0][0]) if rows else 0

    async def topic_memberships_for_node(
        self,
        node_id: str,
        owner_id: str,
    ) -> list[dict[str, str]]:
        rows = await self.store.read(
            """MATCH (n:KnowledgeNode {node_id: $node_id, owner_id: $owner_id})
            -[r:TopicMembership]->(t:KnowledgeNode)
            RETURN r.membership_id, t.node_id""",
            {"node_id": node_id, "owner_id": owner_id},
        )
        return [
            {
                "membership_id": str(row[0]),
                "topic_id": str(row[1]),
            }
            for row in rows
        ]

    async def delete_topic_membership(
        self,
        membership_id: str,
        owner_id: str,
    ) -> None:
        await self.store.write(
            [
                (
                    """MATCH (n:KnowledgeNode {owner_id: $owner_id})
                    -[r:TopicMembership {membership_id: $membership_id}]->()
                    DELETE r""",
                    {"membership_id": membership_id, "owner_id": owner_id},
                )
            ]
        )

    async def count_topic_root_members(
        self,
        topic_id: str,
        owner_id: str,
    ) -> int:
        rows = await self.store.read(
            """MATCH ()-[r:TopicMembership]->(t:KnowledgeNode {
                node_id: $topic_id,
                owner_id: $owner_id
            })
            RETURN count(r)""",
            {"topic_id": topic_id, "owner_id": owner_id},
        )
        return int(rows[0][0]) if rows else 0

    async def store_fingerprint(
        self,
        *,
        node_id: str,
        owner_id: str,
        content_hash: str,
        simhash64: int,
        embedding: list[float],
        embedding_model: str,
        embedding_dimension: int,
        fingerprint_version: str,
        updated_at: datetime,
    ) -> None:
        timestamp = updated_at.isoformat()
        await self.store.write(
            [
                (
                    """CREATE (:NodeFingerprint {
                        node_id: $node_id,
                        owner_id: $owner_id,
                        content_hash: $content_hash,
                        simhash64: $simhash64,
                        embedding: $embedding,
                        embedding_model: $embedding_model,
                        embedding_dimension: $embedding_dimension,
                        fingerprint_version: $fingerprint_version,
                        created_at: CAST($timestamp AS TIMESTAMP),
                        updated_at: CAST($timestamp AS TIMESTAMP)
                    })""",
                    {
                        "node_id": node_id,
                        "owner_id": owner_id,
                        "content_hash": content_hash,
                        "simhash64": simhash64,
                        "embedding": embedding,
                        "embedding_model": embedding_model,
                        "embedding_dimension": embedding_dimension,
                        "fingerprint_version": fingerprint_version,
                        "timestamp": timestamp,
                    },
                ),
                (
                    """MATCH (n:KnowledgeNode {node_id: $node_id, owner_id: $owner_id}),
                             (f:NodeFingerprint {node_id: $node_id, owner_id: $owner_id})
                    CREATE (n)-[:HasFingerprint {
                        created_at: CAST($timestamp AS TIMESTAMP)
                    }]->(f)""",
                    {"node_id": node_id, "owner_id": owner_id, "timestamp": timestamp},
                ),
            ]
        )

    async def get_fingerprint(self, node_id: str, owner_id: str) -> dict[str, Any] | None:
        rows = await self.store.read(
            """MATCH (f:NodeFingerprint {node_id: $node_id, owner_id: $owner_id})
            RETURN f.content_hash, f.simhash64, f.embedding, f.embedding_model,
                   f.embedding_dimension, f.fingerprint_version""",
            {"node_id": node_id, "owner_id": owner_id},
        )
        if not rows:
            return None
        keys = (
            "content_hash",
            "simhash64",
            "embedding",
            "embedding_model",
            "embedding_dimension",
            "fingerprint_version",
        )
        return dict(zip(keys, rows[0], strict=True))

    async def find_node_by_content_hash(
        self,
        owner_id: str,
        content_hash: str,
    ) -> dict[str, Any] | None:
        rows = await self.store.read(
            f"""MATCH (n:KnowledgeNode {{owner_id: $owner_id}})-[:HasFingerprint]->
                      (f:NodeFingerprint {{content_hash: $content_hash}})
            RETURN {_NODE_SELECT}
            LIMIT 1""",
            {"owner_id": owner_id, "content_hash": content_hash},
        )
        return _node_from_row(rows[0]) if rows else None

    async def store_relation_score(
        self,
        *,
        relation_id: str,
        owner_id: str,
        scores: dict[str, Any],
        updated_at: datetime,
    ) -> None:
        await self.store.write(
            [
                (
                    """CREATE (:RelationScore {
                        relation_id: $relation_id,
                        owner_id: $owner_id,
                        association_score: $association_score,
                        confidence: $confidence,
                        semantic_similarity: $semantic_similarity,
                        lexical_similarity: $lexical_similarity,
                        topic_cohesion: $topic_cohesion,
                        evidence_support: $evidence_support,
                        graph_support: $graph_support,
                        model_confidence: $model_confidence,
                        score_version: $score_version,
                        updated_at: CAST($updated_at AS TIMESTAMP)
                    })""",
                    {
                        "relation_id": relation_id,
                        "owner_id": owner_id,
                        **scores,
                        "updated_at": updated_at.isoformat(),
                    },
                )
            ]
        )

    async def get_relation_score(
        self,
        relation_id: str,
        owner_id: str,
    ) -> dict[str, Any] | None:
        keys = (
            "association_score",
            "confidence",
            "semantic_similarity",
            "lexical_similarity",
            "topic_cohesion",
            "evidence_support",
            "graph_support",
            "model_confidence",
            "score_version",
        )
        rows = await self.store.read(
            """MATCH (s:RelationScore {relation_id: $relation_id, owner_id: $owner_id})
            RETURN s.association_score, s.confidence, s.semantic_similarity,
                   s.lexical_similarity, s.topic_cohesion, s.evidence_support,
                   s.graph_support, s.model_confidence, s.score_version""",
            {"relation_id": relation_id, "owner_id": owner_id},
        )
        return dict(zip(keys, rows[0], strict=True)) if rows else None

    async def create_topic_membership(
        self,
        *,
        membership_id: str,
        node_id: str,
        topic_id: str,
        owner_id: str,
        membership_role: str,
        association_score: float,
        confidence: float,
        assigned_by: str,
        created_at: datetime,
    ) -> None:
        timestamp = created_at.isoformat()
        await self.store.write(
            [
                (
                    """MATCH (n:KnowledgeNode {node_id: $node_id, owner_id: $owner_id}),
                             (t:KnowledgeNode {node_id: $topic_id, owner_id: $owner_id})
                    CREATE (n)-[:TopicMembership {
                        membership_id: $membership_id,
                        membership_role: $membership_role,
                        association_score: $association_score,
                        confidence: $confidence,
                        assigned_by: $assigned_by,
                        manual_override: false,
                        created_at: CAST($created_at AS TIMESTAMP),
                        updated_at: CAST($created_at AS TIMESTAMP)
                    }]->(t)""",
                    {
                        "membership_id": membership_id,
                        "node_id": node_id,
                        "topic_id": topic_id,
                        "owner_id": owner_id,
                        "membership_role": membership_role,
                        "association_score": association_score,
                        "confidence": confidence,
                        "assigned_by": assigned_by,
                        "created_at": timestamp,
                    },
                )
            ]
        )

    async def topic_ids_for_node(self, node_id: str, owner_id: str) -> list[str]:
        rows = await self.store.read(
            """MATCH (n:KnowledgeNode {node_id: $node_id, owner_id: $owner_id})
                     -[:TopicMembership]->(t:KnowledgeNode)
            RETURN t.node_id""",
            {"node_id": node_id, "owner_id": owner_id},
        )
        return [str(row[0]) for row in rows]

    async def delete_node(self, node_id: str, owner_id: str) -> bool:
        node = await self.get_node(node_id, owner_id)
        if node is None:
            return False
        relation_ids = [
            row["relation_id"]
            for row in await self.list_relations_for_node(node_id, owner_id)
        ]
        statements: list[tuple[str, dict[str, Any] | None]] = [
            (
                """MATCH (s:RelationScore {relation_id: $relation_id, owner_id: $owner_id})
                DELETE s""",
                {"relation_id": relation_id, "owner_id": owner_id},
            )
            for relation_id in relation_ids
        ]
        statements.extend(
            [
                (
                    """MATCH (n:KnowledgeNode {node_id: $node_id, owner_id: $owner_id})
                    -[r:KnowledgeRelation]->()
                    DELETE r""",
                    {"node_id": node_id, "owner_id": owner_id},
                ),
                (
                    """MATCH (n:KnowledgeNode {node_id: $node_id, owner_id: $owner_id})
                    -[r:TopicMembership]->()
                    DELETE r""",
                    {"node_id": node_id, "owner_id": owner_id},
                ),
                (
                    """MATCH ()-[r:KnowledgeRelation]->
                    (n:KnowledgeNode {node_id: $node_id, owner_id: $owner_id})
                    DELETE r""",
                    {"node_id": node_id, "owner_id": owner_id},
                ),
                (
                    """MATCH ()-[r:TopicMembership]->
                    (n:KnowledgeNode {node_id: $node_id, owner_id: $owner_id})
                    DELETE r""",
                    {"node_id": node_id, "owner_id": owner_id},
                ),
                (
                    """MATCH (n:KnowledgeNode {node_id: $node_id, owner_id: $owner_id})
                    -[r:HasFingerprint]->(f:NodeFingerprint)
                    DELETE r, f""",
                    {"node_id": node_id, "owner_id": owner_id},
                ),
                (
                    """MATCH (n:KnowledgeNode {node_id: $node_id, owner_id: $owner_id})
                    DELETE n""",
                    {"node_id": node_id, "owner_id": owner_id},
                ),
            ]
        )
        await self.store.write(statements)
        return True

    async def has_topic_membership(
        self,
        node_id: str,
        topic_id: str,
        owner_id: str,
    ) -> bool:
        rows = await self.store.read(
            """MATCH (n:KnowledgeNode {node_id: $node_id, owner_id: $owner_id})
                     -[:TopicMembership]->(t:KnowledgeNode {node_id: $topic_id})
            RETURN count(*)""",
            {"node_id": node_id, "topic_id": topic_id, "owner_id": owner_id},
        )
        return bool(rows and int(rows[0][0]) > 0)
