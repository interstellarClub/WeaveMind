import json
from datetime import UTC, datetime
from typing import Any

from app.repositories.ladybug.database import GraphStore
from app.repositories.ladybug.schema import NODE_COLUMNS


def _node_from_row(row: list[Any]) -> dict[str, Any]:
    values = dict(zip(_NODE_QUERY_COLUMNS, row, strict=True))
    for key in ("created_at", "updated_at", "last_manual_edit_at"):
        value = values[key]
        if isinstance(value, datetime) and value.tzinfo is None:
            values[key] = value.replace(tzinfo=UTC)
    values.update(
        {
            "schema_version": int(values["schema_version"] or 2),
            "language": str(values["language"] or "zh"),
            "origin": str(values["origin"] or "user"),
            "generation_depth": int(values["generation_depth"] or 0),
            "quality_score": float(values["quality_score"] or 0.5),
            "value_score": float(values["value_score"] or 0.5),
            "novelty_score": float(values["novelty_score"] or 0.5),
            "topic_fit_score": float(values["topic_fit_score"] or 0.5),
            "manual_override": bool(values["manual_override"] or False),
            "status_reason": str(values["status_reason"] or ""),
            "source_count": int(values["source_count"] or len(values["source_ids"] or [])),
            "evidence_count": int(values["evidence_count"] or 0),
            "updated_by": values["updated_by"] or values["created_by"],
            "manual_edit_count": int(values["manual_edit_count"] or 0),
            "topic_aliases": list(values["topic_aliases"] or []),
            "member_count": int(values["member_count"] or 0),
            "topic_stability": float(values["topic_stability"] or 0.5),
            "display_pinned": bool(values["display_pinned"] or False),
        }
    )
    raw_attributes = values.pop("attributes_json", None)
    try:
        values["attributes"] = json.loads(raw_attributes) if raw_attributes else {}
    except (TypeError, json.JSONDecodeError):
        values["attributes"] = {}
    return values


def _relation_from_row(row: list[Any]) -> dict[str, Any]:
    values = dict(zip(_RELATION_QUERY_COLUMNS, row, strict=True))
    for key in ("created_at", "updated_at"):
        value = values[key]
        if isinstance(value, datetime) and value.tzinfo is None:
            values[key] = value.replace(tzinfo=UTC)
    values["origin"] = str(values.get("origin") or "automatic")
    values["manual_override"] = bool(values.get("manual_override") or False)
    return values


_NODE_QUERY_COLUMNS = NODE_COLUMNS
_NODE_SELECT = ", ".join(f"n.{column}" for column in _NODE_QUERY_COLUMNS)

_RELATION_QUERY_COLUMNS = (
    "relation_id",
    "relation_type",
    "status",
    "confidence",
    "activity_weight",
    "evidence_refs",
    "reason",
    "origin",
    "manual_override",
    "created_by",
    "created_at",
    "updated_at",
    "version",
    "source_node_id",
    "target_node_id",
)
_RELATION_SELECT = (
    "r.relation_id, r.relation_type, r.status, r.confidence, r.activity_weight, "
    "r.evidence_refs, r.reason, r.origin, r.manual_override, r.created_by, "
    "r.created_at, r.updated_at, r.version, a.node_id, b.node_id"
)


class GraphRepository:
    def __init__(self, store: GraphStore) -> None:
        self.store = store

    async def create_node(self, node: dict[str, Any]) -> dict[str, Any]:
        params: dict[str, Any] = {}
        properties: list[str] = []
        for column in NODE_COLUMNS:
            property_name = "attributes_json" if column == "attributes" else column
            value = node.get(column)
            if column == "embedding":
                value = []
            if column == "attributes":
                value = json.dumps(value or {}, ensure_ascii=False)
            if column in {"created_at", "updated_at", "last_manual_edit_at"}:
                if value is None:
                    properties.append(f"{property_name}: null")
                    continue
                value = value.isoformat()
            params[column] = value
            properties.append(f"{property_name}: ${column}")
        query = f"""CREATE (:KnowledgeNode {{{", ".join(properties)}}})"""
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
            WHERE n.status IN ['staged', 'quarantined'] AND n.type <> 'TopicRoot'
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
            elif column == "last_manual_edit_at":
                assignments.append(f"n.{column} = CAST(${key} AS TIMESTAMP)")
                params[key] = value.isoformat() if value is not None else None
            elif column == "attributes":
                assignments.append(f"n.attributes_json = ${key}")
                params[key] = json.dumps(value or {}, ensure_ascii=False)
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
                origin: $origin,
                manual_override: $manual_override,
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

    async def replace_relation_endpoints(
        self,
        *,
        relation_id: str,
        owner_id: str,
        source_node_id: str,
        target_node_id: str,
        updated_at: datetime,
        version: int,
    ) -> dict[str, Any] | None:
        await self.store.write(
            [
                (
                    """MATCH (old_source:KnowledgeNode)-[r:KnowledgeRelation]->
                             (old_target:KnowledgeNode),
                             (new_source:KnowledgeNode {
                                 node_id: $source_node_id,
                                 owner_id: $owner_id
                             }),
                             (new_target:KnowledgeNode {
                                 node_id: $target_node_id,
                                 owner_id: $owner_id
                             })
                    WHERE r.relation_id = $relation_id
                      AND old_source.owner_id = $owner_id
                    CREATE (new_source)-[:KnowledgeRelation {
                        relation_id: r.relation_id,
                        relation_type: r.relation_type,
                        status: r.status,
                        confidence: r.confidence,
                        activity_weight: r.activity_weight,
                        evidence_refs: r.evidence_refs,
                        reason: r.reason,
                        origin: 'manual',
                        manual_override: true,
                        created_by: r.created_by,
                        created_at: r.created_at,
                        updated_at: CAST($updated_at AS TIMESTAMP),
                        version: $version
                    }]->(new_target)
                    DELETE r""",
                    {
                        "relation_id": relation_id,
                        "owner_id": owner_id,
                        "source_node_id": source_node_id,
                        "target_node_id": target_node_id,
                        "updated_at": updated_at.isoformat(),
                        "version": version,
                    },
                )
            ]
        )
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

    async def count_direct_children(self, node_id: str, owner_id: str) -> int:
        rows = await self.store.read(
            """MATCH (parent:KnowledgeNode {node_id: $node_id, owner_id: $owner_id})
                     -[:KnowledgeRelation]->(child:KnowledgeNode)
            WHERE child.generation_depth > parent.generation_depth
            RETURN count(DISTINCT child)""",
            {"node_id": node_id, "owner_id": owner_id},
        )
        return int(rows[0][0]) if rows else 0

    async def overview(self, owner_id: str) -> dict[str, int]:
        node_rows = await self.store.read(
            """MATCH (n:KnowledgeNode {owner_id: $owner_id})
            RETURN count(n) AS total,
                   count(CASE WHEN n.status IN ['staged', 'quarantined']
                                   AND n.type <> 'TopicRoot'
                              THEN 1 END) AS pending""",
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
                    """MATCH (n:KnowledgeNode {node_id: $node_id, owner_id: $owner_id})
                    -[r:HasFingerprint]->(existing:NodeFingerprint)
                    DELETE r, existing""",
                    {"node_id": node_id, "owner_id": owner_id},
                ),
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

    async def list_fingerprint_candidates(
        self,
        owner_id: str,
    ) -> list[dict[str, Any]]:
        rows = await self.store.read(
            f"""MATCH (n:KnowledgeNode {{owner_id: $owner_id}})
                      -[:HasFingerprint]->(f:NodeFingerprint)
            WHERE n.status <> 'archived' AND n.status <> 'rejected'
            RETURN {_NODE_SELECT}, f.content_hash, f.simhash64, f.embedding,
                   f.embedding_model, f.embedding_dimension, f.fingerprint_version""",
            {"owner_id": owner_id},
        )
        offset = len(_NODE_QUERY_COLUMNS)
        result: list[dict[str, Any]] = []
        for row in rows:
            node = _node_from_row(row[:offset])
            result.append(
                {
                    "node": node,
                    "content_hash": str(row[offset]),
                    "simhash64": int(row[offset + 1]),
                    "embedding": [float(value) for value in row[offset + 2]],
                    "embedding_model": str(row[offset + 3]),
                    "embedding_dimension": int(row[offset + 4]),
                    "fingerprint_version": str(row[offset + 5]),
                }
            )
        return result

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
                    """MATCH (s:RelationScore {
                        relation_id: $relation_id,
                        owner_id: $owner_id
                    }) DELETE s""",
                    {"relation_id": relation_id, "owner_id": owner_id},
                ),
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
                        contradiction_penalty: $contradiction_penalty,
                        score_version: $score_version,
                        calibration_version: $calibration_version,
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
            "contradiction_penalty",
            "score_version",
            "calibration_version",
        )
        rows = await self.store.read(
            """MATCH (s:RelationScore {relation_id: $relation_id, owner_id: $owner_id})
            RETURN s.association_score, s.confidence, s.semantic_similarity,
                   s.lexical_similarity, s.topic_cohesion, s.evidence_support,
                   s.graph_support, s.model_confidence, s.contradiction_penalty,
                   s.score_version, s.calibration_version""",
            {"relation_id": relation_id, "owner_id": owner_id},
        )
        if not rows:
            return None
        values = dict(zip(keys, rows[0], strict=True))
        values["contradiction_penalty"] = float(values["contradiction_penalty"] or 0.0)
        values["score_version"] = str(values["score_version"] or "relation-score-v2")
        values["calibration_version"] = str(
            values["calibration_version"] or "heuristic-v1"
        )
        return values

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
        manual_override: bool = False,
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
                        manual_override: $manual_override,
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
                        "manual_override": manual_override,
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

    async def topic_members(
        self,
        topic_id: str,
        owner_id: str,
    ) -> list[dict[str, Any]]:
        rows = await self.store.read(
            f"""MATCH (n:KnowledgeNode {{owner_id: $owner_id}})
                      -[r:TopicMembership]->(t:KnowledgeNode {{node_id: $topic_id}})
            RETURN {_NODE_SELECT}, r.membership_role, r.association_score,
                   r.confidence, r.assigned_by
            ORDER BY r.association_score DESC""",
            {"topic_id": topic_id, "owner_id": owner_id},
        )
        offset = len(_NODE_QUERY_COLUMNS)
        return [
            {
                "node": _node_from_row(row[:offset]),
                "membership_role": str(row[offset]),
                "association_score": float(row[offset + 1]),
                "confidence": float(row[offset + 2]),
                "assigned_by": str(row[offset + 3]),
            }
            for row in rows
        ]

    async def replace_node_topics(
        self,
        *,
        node_id: str,
        owner_id: str,
        memberships: list[dict[str, Any]],
    ) -> None:
        statements: list[tuple[str, dict[str, Any] | None]] = [
            (
                """MATCH (n:KnowledgeNode {node_id: $node_id, owner_id: $owner_id})
                -[r:TopicMembership]->()
                DELETE r""",
                {"node_id": node_id, "owner_id": owner_id},
            )
        ]
        for membership in memberships:
            statements.append(
                (
                    """MATCH (n:KnowledgeNode {node_id: $node_id, owner_id: $owner_id}),
                             (t:KnowledgeNode {node_id: $topic_id, owner_id: $owner_id})
                    CREATE (n)-[:TopicMembership {
                        membership_id: $membership_id,
                        membership_role: $membership_role,
                        association_score: $association_score,
                        confidence: $confidence,
                        assigned_by: $assigned_by,
                        manual_override: true,
                        created_at: CAST($created_at AS TIMESTAMP),
                        updated_at: CAST($created_at AS TIMESTAMP)
                    }]->(t)""",
                    {
                        **membership,
                        "node_id": node_id,
                        "owner_id": owner_id,
                    },
                )
            )
        await self.store.write(statements)

    async def merge_topic_memberships(
        self,
        *,
        source_topic_id: str,
        target_topic_id: str,
        owner_id: str,
        updated_at: datetime,
    ) -> None:
        await self.store.write(
            [
                (
                    """MATCH (n:KnowledgeNode {owner_id: $owner_id})
                             -[r:TopicMembership]->(source:KnowledgeNode {
                                 node_id: $source_topic_id
                             }),
                             (target:KnowledgeNode {
                                 node_id: $target_topic_id,
                                 owner_id: $owner_id
                             })
                    CREATE (n)-[:TopicMembership {
                        membership_id: r.membership_id,
                        membership_role: r.membership_role,
                        association_score: r.association_score,
                        confidence: r.confidence,
                        assigned_by: r.assigned_by,
                        manual_override: true,
                        created_at: r.created_at,
                        updated_at: CAST($updated_at AS TIMESTAMP)
                    }]->(target)
                    DELETE r""",
                    {
                        "source_topic_id": source_topic_id,
                        "target_topic_id": target_topic_id,
                        "owner_id": owner_id,
                        "updated_at": updated_at.isoformat(),
                    },
                )
            ]
        )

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
