from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.ids import new_id
from app.domain.nodes import NodeStatus, NodeType, validate_node_transition
from app.domain.privacy import PrivacyLevel
from app.domain.relations import RelationStatus, validate_relation_transition
from app.repositories.ladybug.database import GraphStore
from app.repositories.ladybug.graph_repository import GraphRepository
from app.repositories.sql.models import (
    Job,
    NodeMaterial,
    NodeVersion,
    RelationVersion,
    Report,
    SourceRecord,
    User,
)
from app.schemas.graph import (
    GovernancePending,
    GraphCommunities,
    GraphCommunity,
    GraphOverview,
    MergeNodesRequest,
    NodeActivityResponse,
    NodeCreate,
    NodeResponse,
    NodeRollbackRequest,
    NodeUpdate,
    NodeVersionResponse,
    RelationCreate,
    RelationResponse,
    RelationUpdate,
    RelationVersionResponse,
    SplitNodeRequest,
    SubgraphResponse,
)
from app.services.audit_service import write_audit
from app.services.embedding_service import cosine_similarity
from app.services.event_service import EventService
from app.services.fingerprint_service import (
    FINGERPRINT_VERSION,
    NodeFingerprint,
    build_node_fingerprint_with_provider,
    simhash_distance,
)
from app.services.material_service import MaterialService
from app.services.object_store import ObjectStore


def _snapshot(payload: NodeResponse | RelationResponse) -> dict[str, Any]:
    return payload.model_dump(mode="json")


@dataclass(frozen=True)
class DuplicateMatch:
    node: dict[str, Any]
    kind: str
    similarity: float
    simhash_distance: int | None = None


class GraphService:
    def __init__(
        self,
        graph_store: GraphStore,
        db: AsyncSession,
        user: User,
        *,
        request_id: str | None = None,
    ) -> None:
        self.repository = GraphRepository(graph_store)
        self.db = db
        self.user = user
        self.request_id = request_id
        self.settings = get_settings()
        self.materials = MaterialService(
            db,
            user,
            ObjectStore(self.settings.object_store_path),
        )

    async def create_node(self, payload: NodeCreate) -> NodeResponse:
        await self.materials.validate_material_ids(payload.material_ids)
        fingerprint = await build_node_fingerprint_with_provider(
            self.settings,
            title=payload.title,
            content=payload.content,
            tags=payload.entity_tags,
            privacy_level=PrivacyLevel(payload.privacy_level),
        )
        duplicate = await self._find_duplicate(fingerprint)
        if duplicate is not None:
            existing = duplicate.node
            merged_sources = list(
                dict.fromkeys(
                    [*existing.get("source_ids", []), *payload.source_ids]
                )
            )
            if merged_sources != existing.get("source_ids", []):
                existing = await self.repository.update_node(
                    existing["node_id"],
                    self.user.id,
                    {
                        "source_ids": merged_sources,
                        "updated_at": datetime.now(UTC),
                        "version": int(existing["version"]) + 1,
                    },
                )
            await self.materials.link_materials_to_node(
                node_id=existing["node_id"],
                material_ids=payload.material_ids,
            )
            await write_audit(
                self.db,
                actor_id=self.user.id,
                action="node.duplicate_suppressed",
                entity_type="node",
                entity_id=existing["node_id"],
                after_ref={
                    "match_kind": duplicate.kind,
                    "similarity": round(duplicate.similarity, 6),
                    "simhash_distance": duplicate.simhash_distance,
                    "incoming_title": payload.title,
                    "merged_source_ids": merged_sources,
                },
                request_id=self.request_id,
            )
            event_service = EventService(self.db, user_id=self.user.id)
            event = await event_service.stage(
                "node.duplicate_suppressed",
                {
                    "node_id": existing["node_id"],
                    "match_kind": duplicate.kind,
                    "similarity": round(duplicate.similarity, 6),
                },
            )
            await self.db.commit()
            event_service.broadcast(event)
            return await self.get_node(existing["node_id"])
        now = datetime.now(UTC)
        data = payload.model_dump(mode="json", exclude={"material_ids"})
        node = {
            **data,
            "node_id": new_id("node"),
            "owner_id": self.user.id,
            "schema_version": 2,
            "primary_source_id": payload.source_ids[0] if payload.source_ids else None,
            "source_count": len(payload.source_ids),
            "created_by": self.user.id,
            "updated_by": self.user.id,
            "manual_edit_count": 0,
            "embedding_model": fingerprint.embedding_model,
            "created_at": now,
            "updated_at": now,
            "version": 1,
        }
        result = NodeResponse.model_validate(await self.repository.create_node(node))
        await self.repository.store_fingerprint(
            node_id=result.node_id,
            owner_id=self.user.id,
            content_hash=fingerprint.content_hash,
            simhash64=fingerprint.simhash64,
            embedding=fingerprint.embedding,
            embedding_model=fingerprint.embedding_model,
            embedding_dimension=fingerprint.embedding_dimension,
            fingerprint_version=fingerprint.fingerprint_version,
            updated_at=now,
        )
        result = result.model_copy(
            update={
                "content_hash": fingerprint.content_hash,
                "simhash64": fingerprint.simhash64,
                "fingerprint_version": FINGERPRINT_VERSION,
            }
        )
        await self.materials.link_materials_to_node(
            node_id=result.node_id,
            material_ids=payload.material_ids,
        )
        result = await self._with_material_refs(result)
        await self._record_node_version(result, "创建节点")
        await write_audit(
            self.db,
            actor_id=self.user.id,
            action="node.created",
            entity_type="node",
            entity_id=result.node_id,
            after_ref=_snapshot(result),
            request_id=self.request_id,
        )
        event_service = EventService(self.db, user_id=self.user.id)
        event = await event_service.stage(
            "node.created",
            {"node": _snapshot(result)},
        )
        await self.db.commit()
        event_service.broadcast(event)
        return result

    async def get_node(self, node_id: str) -> NodeResponse:
        node = await self.repository.get_node(node_id, self.user.id)
        if node is None:
            raise AppError(404, "node_not_found", "节点不存在")
        result = NodeResponse.model_validate(node)
        fingerprint = await self.repository.get_fingerprint(node_id, self.user.id)
        if fingerprint is None:
            return await self._with_material_refs(result)
        return await self._with_material_refs(
            result.model_copy(
                update={
                    "content_hash": fingerprint["content_hash"],
                    "simhash64": fingerprint["simhash64"],
                    "fingerprint_version": fingerprint["fingerprint_version"],
                }
            )
        )

    async def list_nodes(
        self,
        *,
        limit: int = 100,
        include_archived: bool = False,
    ) -> list[NodeResponse]:
        rows = await self.repository.list_nodes(
            self.user.id,
            limit=limit,
            include_archived=include_archived,
        )
        return [await self.get_node(row["node_id"]) for row in rows]

    async def update_node(
        self,
        node_id: str,
        payload: NodeUpdate,
        *,
        action: str = "node.updated",
    ) -> NodeResponse:
        current = await self.get_node(node_id)
        if current.version != payload.expected_version:
            raise AppError(
                409,
                "version_conflict",
                "节点已被其他操作修改，请刷新后重试",
                {"current_version": current.version},
            )
        changes = payload.model_dump(
            mode="json",
            exclude={"expected_version", "change_reason"},
            exclude_none=True,
        )
        if not changes:
            raise AppError(400, "empty_update", "没有可更新的字段")
        changes.update(
            {
                "updated_at": datetime.now(UTC),
                "version": current.version + 1,
                "updated_by": self.user.id,
            }
        )
        manual_fields = {
            "title",
            "content",
            "content_summary",
            "type",
            "entity_tags",
            "privacy_level",
            "attributes",
        }
        if manual_fields & set(changes):
            changes.update(
                {
                    "last_manual_edit_at": datetime.now(UTC),
                    "manual_edit_count": current.manual_edit_count + 1,
                    "manual_override": True,
                }
            )
        updated = await self.repository.update_node(node_id, self.user.id, changes)
        if updated is None:
            raise AppError(404, "node_not_found", "节点不存在")
        fingerprint: NodeFingerprint | None = None
        if any(key in changes for key in ("title", "content", "entity_tags")):
            fingerprint = await build_node_fingerprint_with_provider(
                self.settings,
                title=str(updated["title"]),
                content=str(updated["content"]),
                tags=list(updated["entity_tags"]),
                privacy_level=PrivacyLevel(str(updated["privacy_level"])),
            )
            await self.repository.store_fingerprint(
                node_id=node_id,
                owner_id=self.user.id,
                content_hash=fingerprint.content_hash,
                simhash64=fingerprint.simhash64,
                embedding=fingerprint.embedding,
                embedding_model=fingerprint.embedding_model,
                embedding_dimension=fingerprint.embedding_dimension,
                fingerprint_version=fingerprint.fingerprint_version,
                updated_at=datetime.now(UTC),
            )
            updated["embedding_model"] = fingerprint.embedding_model
        result = await self._with_material_refs(NodeResponse.model_validate(updated))
        if fingerprint is not None:
            result = result.model_copy(
                update={
                    "content_hash": fingerprint.content_hash,
                    "simhash64": fingerprint.simhash64,
                    "fingerprint_version": fingerprint.fingerprint_version,
                }
            )
        await self._record_node_version(
            result,
            payload.change_reason or "更新节点",
        )
        await write_audit(
            self.db,
            actor_id=self.user.id,
            action=action,
            entity_type="node",
            entity_id=node_id,
            before_ref=_snapshot(current),
            after_ref=_snapshot(result),
            request_id=self.request_id,
        )
        event_service = EventService(self.db, user_id=self.user.id)
        event = await event_service.stage(
            "node.updated",
            {"node": _snapshot(result)},
        )
        await self.db.commit()
        event_service.broadcast(event)
        return result

    async def archive_node(self, node_id: str, expected_version: int) -> NodeResponse:
        current = await self.get_node(node_id)
        return await self._transition_node(
            current,
            NodeStatus.ARCHIVED,
            "归档节点",
            "node.archived",
            expected_version,
        )

    async def delete_node(self, node_id: str, expected_version: int) -> None:
        current = await self.get_node(node_id)
        if current.type == NodeType.TOPIC_ROOT:
            raise AppError(409, "topic_root_protected", "主题根节点不可删除")
        if current.version != expected_version:
            raise AppError(
                409,
                "version_conflict",
                "节点已被其他操作修改，请刷新后重试",
                {"current_version": current.version},
            )
        await write_audit(
            self.db,
            actor_id=self.user.id,
            action="node.deleted",
            entity_type="node",
            entity_id=node_id,
            before_ref=_snapshot(current),
            request_id=self.request_id,
        )
        await self.db.execute(
            delete(NodeMaterial).where(
                NodeMaterial.user_id == self.user.id,
                NodeMaterial.node_id == node_id,
            )
        )
        await self.db.commit()
        if not await self.repository.delete_node(node_id, self.user.id):
            raise AppError(404, "node_not_found", "节点不存在")
        event_service = EventService(self.db, user_id=self.user.id)
        event = await event_service.stage(
            "node.deleted",
            {"node_id": node_id},
        )
        await self.db.commit()
        event_service.broadcast(event)

    async def node_activity(self, node_id: str) -> NodeActivityResponse:
        current = await self.get_node(node_id)
        versions = (
            await self.db.scalars(
                select(NodeVersion)
                .where(NodeVersion.node_id == node_id)
                .order_by(NodeVersion.created_at.desc())
            )
        ).all()
        sources = []
        if current.source_ids:
            sources = [
                {
                    "id": source.id,
                    "channel": source.channel,
                    "received_at": source.received_at,
                    "raw_text": source.raw_text,
                }
                for source in (
                    await self.db.scalars(
                        select(SourceRecord).where(
                            SourceRecord.id.in_(current.source_ids)
                        )
                    )
                ).all()
            ]
        jobs = []
        for job in (
            await self.db.scalars(
                select(Job)
                .where(Job.user_id == self.user.id)
                .order_by(Job.created_at.desc())
                .limit(200)
            )
        ).all():
            center_ids = job.payload_json.get("context", {}).get(
                "center_node_ids",
                [],
            )
            if node_id in center_ids:
                jobs.append(
                    {
                        "id": job.id,
                        "type": job.type,
                        "status": job.status,
                        "created_at": job.created_at,
                    }
                )
        reports = []
        if jobs:
            reports = (
                await self.db.scalars(
                    select(Report)
                    .where(Report.task_id.in_([item["id"] for item in jobs]))
                    .order_by(Report.created_at.desc())
                )
            ).all()
        return NodeActivityResponse(
            versions=[
                NodeVersionResponse(
                    version_id=item.id,
                    version=item.version,
                    snapshot=item.snapshot_json,
                    change_reason=item.change_reason,
                    created_by=item.created_by,
                    created_at=item.created_at,
                )
                for item in versions
            ],
            sources=sources,
            tasks=jobs,
            reports=[
                {
                    "id": item.id,
                    "title": item.title,
                    "format": item.format,
                    "created_at": item.created_at,
                }
                for item in reports
            ],
        )

    async def rollback_node(
        self,
        node_id: str,
        payload: NodeRollbackRequest,
    ) -> NodeResponse:
        await self.get_node(node_id)
        target = await self.db.scalar(
            select(NodeVersion).where(
                NodeVersion.id == payload.version_id,
                NodeVersion.node_id == node_id,
            )
        )
        if target is None:
            raise AppError(404, "node_version_not_found", "节点版本不存在")
        snapshot = target.snapshot_json
        return await self.update_node(
            node_id,
            NodeUpdate(
                title=snapshot.get("title"),
                content=snapshot.get("content"),
                content_summary=snapshot.get("content_summary"),
                type=snapshot.get("type"),
                entity_tags=snapshot.get("entity_tags"),
                privacy_level=snapshot.get("privacy_level"),
                attributes=snapshot.get("attributes"),
                expected_version=payload.expected_version,
                change_reason=payload.reason,
            ),
            action="node.rolled_back",
        )

    async def relation_history(
        self,
        relation_id: str,
    ) -> list[RelationVersionResponse]:
        await self.get_relation(relation_id)
        rows = (
            await self.db.scalars(
                select(RelationVersion)
                .where(RelationVersion.relation_id == relation_id)
                .order_by(RelationVersion.created_at.desc())
            )
        ).all()
        return [
            RelationVersionResponse(
                version_id=item.id,
                version=item.version,
                snapshot=item.snapshot_json,
                change_reason=item.change_reason,
                created_by=item.created_by,
                created_at=item.created_at,
            )
            for item in rows
        ]

    async def create_relation(self, payload: RelationCreate) -> RelationResponse:
        await self.get_node(payload.source_node_id)
        await self.get_node(payload.target_node_id)
        now = datetime.now(UTC)
        relation = {
            **payload.model_dump(mode="json"),
            "relation_id": new_id("rel"),
            "owner_id": self.user.id,
            "activity_weight": 0.0,
            "created_by": self.user.id,
            "created_at": now,
            "updated_at": now,
            "version": 1,
        }
        result = RelationResponse.model_validate(await self.repository.create_relation(relation))
        score_payload = {
            "association_score": payload.association_score,
            "confidence": payload.confidence,
            "semantic_similarity": payload.semantic_similarity,
            "lexical_similarity": payload.lexical_similarity,
            "topic_cohesion": payload.topic_cohesion,
            "evidence_support": payload.evidence_support,
            "graph_support": payload.graph_support,
            "model_confidence": payload.model_confidence,
            "contradiction_penalty": payload.contradiction_penalty,
            "score_version": payload.score_version,
            "calibration_version": payload.calibration_version,
        }
        await self.repository.store_relation_score(
            relation_id=result.relation_id,
            owner_id=self.user.id,
            scores=score_payload,
            updated_at=now,
        )
        result = result.model_copy(update=score_payload)
        await self._record_relation_version(result, "创建候选关系")
        await write_audit(
            self.db,
            actor_id=self.user.id,
            action="relation.created",
            entity_type="relation",
            entity_id=result.relation_id,
            after_ref=_snapshot(result),
            request_id=self.request_id,
        )
        event_service = EventService(self.db, user_id=self.user.id)
        event = await event_service.stage(
            "relation.created",
            {"relation": _snapshot(result)},
        )
        await self.db.commit()
        event_service.broadcast(event)
        return result

    async def get_relation(self, relation_id: str) -> RelationResponse:
        relation = await self.repository.get_relation(relation_id, self.user.id)
        if relation is None:
            raise AppError(404, "relation_not_found", "关系不存在")
        result = RelationResponse.model_validate(relation)
        score = await self.repository.get_relation_score(relation_id, self.user.id)
        return result.model_copy(update=score or {})

    async def update_relation(
        self,
        relation_id: str,
        payload: RelationUpdate,
    ) -> RelationResponse:
        current = await self.get_relation(relation_id)
        if current.version != payload.expected_version:
            raise AppError(
                409,
                "version_conflict",
                "关系已被其他操作修改，请刷新后重试",
                {"current_version": current.version},
            )
        changes = payload.model_dump(
            mode="json",
            exclude={"expected_version", "change_reason"},
            exclude_none=True,
        )
        if not changes:
            raise AppError(400, "empty_update", "没有可更新的字段")
        direction = {
            key: changes.pop(key)
            for key in ("source_node_id", "target_node_id")
            if key in changes
        }
        changes.update(
            {
                "updated_at": datetime.now(UTC),
                "version": current.version + 1,
            }
        )
        if direction:
            source_id = str(
                direction.get("source_node_id")
                or current.source_node_id
            )
            target_id = str(
                direction.get("target_node_id")
                or current.target_node_id
            )
            if source_id == target_id:
                raise AppError(400, "invalid_relation", "关系两端不能相同")
            await self.get_node(source_id)
            await self.get_node(target_id)
            updated = await self.repository.replace_relation_endpoints(
                relation_id=relation_id,
                owner_id=self.user.id,
                source_node_id=source_id,
                target_node_id=target_id,
                updated_at=changes["updated_at"],
                version=changes["version"],
            )
            updates = {
                key: value
                for key, value in changes.items()
                if key in {"relation_type", "confidence", "reason"}
            }
            if updates:
                updated = await self.repository.update_relation(
                    relation_id,
                    self.user.id,
                    updates,
                )
        else:
            updated = await self.repository.update_relation(
                relation_id,
                self.user.id,
                changes,
            )
        if updated is None:
            raise AppError(404, "relation_not_found", "关系不存在")
        if "confidence" in changes:
            score = await self.repository.get_relation_score(relation_id, self.user.id)
            if score is not None:
                await self.repository.store_relation_score(
                    relation_id=relation_id,
                    owner_id=self.user.id,
                    scores={**score, "confidence": changes["confidence"]},
                    updated_at=datetime.now(UTC),
                )
        result = RelationResponse.model_validate(updated)
        score = await self.repository.get_relation_score(relation_id, self.user.id)
        if score:
            result = result.model_copy(update=score)
        await self._record_relation_version(
            result,
            payload.change_reason or "更新关系",
        )
        await write_audit(
            self.db,
            actor_id=self.user.id,
            action="relation.updated",
            entity_type="relation",
            entity_id=relation_id,
            before_ref=_snapshot(current),
            after_ref=_snapshot(result),
            request_id=self.request_id,
        )
        event_service = EventService(self.db, user_id=self.user.id)
        event = await event_service.stage(
            "relation.updated",
            {"relation": _snapshot(result)},
        )
        await self.db.commit()
        event_service.broadcast(event)
        return result

    async def reject_relation(self, relation_id: str, expected_version: int) -> RelationResponse:
        current = await self.get_relation(relation_id)
        return await self._transition_relation(
            current,
            RelationStatus.REJECTED,
            "拒绝关系",
            "relation.rejected",
            expected_version,
        )

    async def relations_for_node(self, node_id: str) -> list[RelationResponse]:
        await self.get_node(node_id)
        rows = await self.repository.list_relations_for_node(node_id, self.user.id)
        result = []
        for row in rows:
            relation = RelationResponse.model_validate(row)
            score = await self.repository.get_relation_score(
                relation.relation_id, self.user.id
            )
            result.append(relation.model_copy(update=score or {}))
        return result

    async def subgraph(
        self,
        center_node_id: str,
        *,
        depth: int,
        include_candidates: bool,
        relation_types: set[str] | None = None,
    ) -> SubgraphResponse:
        if depth < 0 or depth > 3:
            raise AppError(400, "invalid_depth", "子图深度必须在 0 到 3 之间")
        center = await self.get_node(center_node_id)
        nodes = {center.node_id: center}
        relations: dict[str, RelationResponse] = {}
        frontier = {center.node_id}

        for _ in range(depth):
            next_frontier: set[str] = set()
            for node_id in frontier:
                for item in await self.repository.list_relations_for_node(node_id, self.user.id):
                    relation = RelationResponse.model_validate(item)
                    if not include_candidates and relation.status not in {
                        RelationStatus.ACTIVE,
                        RelationStatus.PROMOTED,
                    }:
                        continue
                    if relation_types and relation.relation_type.value not in relation_types:
                        continue
                    relations[relation.relation_id] = relation
                    score = await self.repository.get_relation_score(
                        relation.relation_id, self.user.id
                    )
                    if score:
                        relations[relation.relation_id] = relation.model_copy(
                            update=score
                        )
                    other_id = (
                        relation.target_node_id
                        if relation.source_node_id == node_id
                        else relation.source_node_id
                    )
                    if other_id not in nodes:
                        other = await self.repository.get_node(other_id, self.user.id)
                        if other is not None:
                            nodes[other_id] = NodeResponse.model_validate(other)
                            nodes[other_id] = await self._with_material_refs(nodes[other_id])
                            next_frontier.add(other_id)
            frontier = next_frontier

        return SubgraphResponse(
            nodes=list(nodes.values()),
            relations=list(relations.values()),
            depth=depth,
        )

    async def overview(self) -> GraphOverview:
        return GraphOverview.model_validate(await self.repository.overview(self.user.id))

    async def full_graph(self) -> SubgraphResponse:
        nodes = await self.list_nodes(limit=300, include_archived=False)
        relations = []
        for row in await self.repository.all_relations(self.user.id):
            relation = RelationResponse.model_validate(row)
            score = await self.repository.get_relation_score(
                relation.relation_id, self.user.id
            )
            relations.append(relation.model_copy(update=score or {}))
        for row in await self.repository.all_topic_memberships(self.user.id):
            relations.append(
                RelationResponse(
                    relation_id=row["relation_id"],
                    source_node_id=row["source_node_id"],
                    target_node_id=row["target_node_id"],
                    relation_type="topic_membership",
                    status=RelationStatus.ACTIVE,
                    confidence=row["confidence"],
                    association_score=row["association_score"],
                    activity_weight=0.0,
                    evidence_refs=[],
                    reason=f"主题成员关系：{row['membership_role']}",
                    created_by=row["assigned_by"],
                    created_at=row["created_at"],
                    updated_at=row["updated_at"],
                    version=1,
                )
            )
        return SubgraphResponse(nodes=nodes, relations=relations, depth=-1)

    async def communities(self) -> GraphCommunities:
        nodes = await self.list_nodes(limit=300, include_archived=False)
        relations = await self.repository.all_relations(self.user.id)
        node_by_id = {node.node_id: node for node in nodes}
        adjacency: dict[str, set[str]] = {node.node_id: set() for node in nodes}
        for relation in relations:
            if (
                relation["status"] in {RelationStatus.ACTIVE, RelationStatus.PROMOTED}
                and relation["source_node_id"] in adjacency
                and relation["target_node_id"] in adjacency
            ):
                adjacency[relation["source_node_id"]].add(relation["target_node_id"])
                adjacency[relation["target_node_id"]].add(relation["source_node_id"])
        visited: set[str] = set()
        communities: list[GraphCommunity] = []
        for node_id in adjacency:
            if node_id in visited:
                continue
            stack = [node_id]
            members = []
            while stack:
                current = stack.pop()
                if current in visited:
                    continue
                visited.add(current)
                members.append(current)
                stack.extend(adjacency[current] - visited)
            tag_counts: dict[str, int] = {}
            for member_id in members:
                for tag in node_by_id[member_id].entity_tags:
                    tag_counts[tag] = tag_counts.get(tag, 0) + 1
            top_tags = [
                tag
                for tag, _count in sorted(
                    tag_counts.items(),
                    key=lambda item: (-item[1], item[0]),
                )[:5]
            ]
            communities.append(
                GraphCommunity(
                    community_id=f"community_{len(communities) + 1}",
                    node_ids=members,
                    size=len(members),
                    top_tags=top_tags,
                )
            )
        return GraphCommunities(
            communities=sorted(
                communities,
                key=lambda item: item.size,
                reverse=True,
            )
        )

    async def pending(self) -> GovernancePending:
        nodes = await self.repository.list_pending_nodes(self.user.id)
        relations = await self.repository.list_pending_relations(self.user.id)
        return GovernancePending(
            nodes=[
                await self._with_material_refs(NodeResponse.model_validate(row))
                for row in nodes
            ],
            relations=[RelationResponse.model_validate(row) for row in relations],
        )

    async def decide_node(
        self,
        node_id: str,
        *,
        decision: str,
        expected_version: int,
        reason: str | None,
    ) -> NodeResponse:
        current = await self.get_node(node_id)
        target = self._decision_status(decision)
        return await self._transition_node(
            current,
            NodeStatus(target),
            reason or f"治理决策：{decision}",
            f"governance.node.{decision}",
            expected_version,
        )

    async def decide_relation(
        self,
        relation_id: str,
        *,
        decision: str,
        expected_version: int,
        reason: str | None,
    ) -> RelationResponse:
        current = await self.get_relation(relation_id)
        target = RelationStatus(self._decision_status(decision))
        return await self._transition_relation(
            current,
            target,
            reason or f"治理决策：{decision}",
            f"governance.relation.{decision}",
            expected_version,
        )

    async def merge_nodes(self, payload: MergeNodesRequest) -> NodeResponse:
        primary = await self.get_node(payload.primary_node_id)
        duplicates = [await self.get_node(node_id) for node_id in payload.duplicate_node_ids]
        if any(node.node_id == primary.node_id for node in duplicates):
            raise AppError(400, "invalid_merge", "主节点不能同时作为重复节点")
        tags = list(
            dict.fromkeys([*primary.entity_tags, *[t for n in duplicates for t in n.entity_tags]])
        )
        sources = list(
            dict.fromkeys([*primary.source_ids, *[s for n in duplicates for s in n.source_ids]])
        )
        merged_content = payload.content or "\n\n".join(
            dict.fromkeys([primary.content, *[node.content for node in duplicates]])
        )
        updated = await self.update_node(
            primary.node_id,
            NodeUpdate(
                title=payload.title,
                content=merged_content,
                entity_tags=tags,
                expected_version=primary.version,
                change_reason=payload.reason,
            ),
            action="node.merged",
        )
        # source_ids is intentionally not part of normal patch semantics; preserve provenance.
        data = updated.model_dump(mode="json")
        data["source_ids"] = sources
        data["updated_at"] = datetime.now(UTC)
        data["version"] = updated.version + 1
        stored = await self.repository.update_node(
            primary.node_id,
            self.user.id,
            {
                "source_ids": sources,
                "updated_at": data["updated_at"],
                "version": data["version"],
            },
        )
        await self.materials.link_materials_to_node(
            node_id=primary.node_id,
            material_ids=list(
                dict.fromkeys(
                    [
                        *[material.material_id for material in primary.material_refs],
                        *[
                            material.material_id
                            for node in duplicates
                            for material in node.material_refs
                        ],
                    ]
                )
            ),
        )
        updated = await self._with_material_refs(NodeResponse.model_validate(stored))
        await self._record_node_version(updated, payload.reason)
        for duplicate in duplicates:
            await self._transition_node(
                duplicate,
                NodeStatus.ARCHIVED,
                f"合并到 {primary.node_id}",
                "node.merged_source",
                duplicate.version,
            )
            await self.create_relation(
                RelationCreate(
                    source_node_id=updated.node_id,
                    target_node_id=duplicate.node_id,
                    relation_type="derived_from",
                    reason=payload.reason,
                    status=RelationStatus.ACTIVE,
                )
            )
        await self.db.commit()
        return updated

    async def split_node(self, node_id: str, payload: SplitNodeRequest) -> list[NodeResponse]:
        original = await self.get_node(node_id)
        created = []
        for part in payload.parts:
            node = await self.create_node(
                NodeCreate(
                    **part.model_dump(mode="json"),
                    status=NodeStatus.ACTIVE,
                    source_ids=original.source_ids,
                    material_ids=[
                        material.material_id for material in original.material_refs
                    ],
                    layout_x=original.layout_x,
                    layout_y=original.layout_y,
                )
            )
            created.append(node)
            await self.create_relation(
                RelationCreate(
                    source_node_id=node.node_id,
                    target_node_id=original.node_id,
                    relation_type="derived_from",
                    reason=payload.reason,
                    status=RelationStatus.ACTIVE,
                )
            )
        await self._transition_node(
            original,
            NodeStatus.ARCHIVED,
            payload.reason,
            "node.split_source",
            original.version,
        )
        return created

    async def _transition_node(
        self,
        current: NodeResponse,
        target: NodeStatus,
        reason: str,
        action: str,
        expected_version: int | None = None,
    ) -> NodeResponse:
        version = expected_version or current.version
        if current.version != version:
            raise AppError(
                409,
                "version_conflict",
                "节点已被其他操作修改，请刷新后重试",
                {"current_version": current.version},
            )
        validate_node_transition(NodeStatus(current.status), target)
        updated = await self.repository.update_node(
            current.node_id,
            self.user.id,
            {
                "status": target.value,
                "updated_at": datetime.now(UTC),
                "version": current.version + 1,
            },
        )
        result = await self._with_material_refs(NodeResponse.model_validate(updated))
        await self._record_node_version(result, reason)
        await write_audit(
            self.db,
            actor_id=self.user.id,
            action=action,
            entity_type="node",
            entity_id=current.node_id,
            before_ref=_snapshot(current),
            after_ref=_snapshot(result),
            request_id=self.request_id,
        )
        event_service = EventService(self.db, user_id=self.user.id)
        event = await event_service.stage(
            "node.updated",
            {"node": _snapshot(result)},
        )
        await self.db.commit()
        event_service.broadcast(event)
        return result

    async def _with_material_refs(self, node: NodeResponse) -> NodeResponse:
        refs = await self.materials.for_node(node.node_id)
        if not refs:
            return node
        return node.model_copy(update={"material_refs": refs})

    async def _find_duplicate(self, fingerprint: NodeFingerprint) -> DuplicateMatch | None:
        candidates = await self.repository.list_fingerprint_candidates(self.user.id)
        best: DuplicateMatch | None = None
        for candidate in candidates:
            distance = simhash_distance(fingerprint.simhash64, candidate["simhash64"])
            if candidate["content_hash"] == fingerprint.content_hash:
                return DuplicateMatch(
                    node=candidate["node"],
                    kind="exact_hash",
                    similarity=1.0,
                    simhash_distance=0,
                )
            similarity = 0.0
            if (
                fingerprint.embedding_model == candidate["embedding_model"]
                and fingerprint.embedding_dimension == candidate["embedding_dimension"]
            ):
                similarity = cosine_similarity(
                    fingerprint.embedding,
                    candidate["embedding"],
                )
            if similarity < 0.85:
                continue
            kind = "embedding_duplicate" if similarity >= 0.92 else "embedding_near_duplicate"
            if distance <= 3:
                kind = "simhash_and_embedding"
            match = DuplicateMatch(
                node=candidate["node"],
                kind=kind,
                similarity=similarity,
                simhash_distance=distance,
            )
            if best is None or match.similarity > best.similarity:
                best = match
        return best

    async def _transition_relation(
        self,
        current: RelationResponse,
        target: RelationStatus,
        reason: str,
        action: str,
        expected_version: int,
    ) -> RelationResponse:
        if current.version != expected_version:
            raise AppError(
                409,
                "version_conflict",
                "关系已被其他操作修改，请刷新后重试",
                {"current_version": current.version},
            )
        validate_relation_transition(RelationStatus(current.status), target)
        updated = await self.repository.update_relation(
            current.relation_id,
            self.user.id,
            {
                "status": target.value,
                "updated_at": datetime.now(UTC),
                "version": current.version + 1,
            },
        )
        result = RelationResponse.model_validate(updated)
        await self._record_relation_version(result, reason)
        await write_audit(
            self.db,
            actor_id=self.user.id,
            action=action,
            entity_type="relation",
            entity_id=current.relation_id,
            before_ref=_snapshot(current),
            after_ref=_snapshot(result),
            request_id=self.request_id,
        )
        event_service = EventService(self.db, user_id=self.user.id)
        event = await event_service.stage(
            "relation.updated",
            {"relation": _snapshot(result)},
        )
        await self.db.commit()
        event_service.broadcast(event)
        return result

    async def _record_node_version(self, node: NodeResponse, reason: str) -> None:
        self.db.add(
            NodeVersion(
                node_id=node.node_id,
                version=node.version,
                snapshot_json=_snapshot(node),
                change_reason=reason,
                created_by=self.user.id,
            )
        )
        await self.db.flush()

    async def _record_relation_version(self, relation: RelationResponse, reason: str) -> None:
        self.db.add(
            RelationVersion(
                relation_id=relation.relation_id,
                version=relation.version,
                snapshot_json=_snapshot(relation),
                change_reason=reason,
                created_by=self.user.id,
            )
        )
        await self.db.flush()

    @staticmethod
    def _decision_status(decision: str) -> str:
        statuses = {"confirm": "promoted", "reject": "rejected"}
        if decision not in statuses:
            raise AppError(400, "invalid_decision", "决策必须为 confirm 或 reject")
        return statuses[decision]
