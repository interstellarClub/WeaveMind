import re
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select

from app.ai.providers import LocalAnalyticModel, build_chat_model
from app.core.config import get_settings
from app.core.ids import new_id
from app.domain.nodes import NodeStatus, NodeType
from app.domain.privacy import PrivacyLevel
from app.repositories.sql.models import AppSetting
from app.schemas.graph import NodeCreate, NodeResponse
from app.schemas.topic import TopicResolveResponse
from app.services.embedding_service import cosine_similarity, embed_text
from app.services.event_service import EventService
from app.services.graph_service import GraphService

TOPIC_MATCH_THRESHOLD = 0.82
TOPIC_LINK_THRESHOLD = 0.22
MAX_TOPICS_PER_NODE = 3


class TopicService:
    def __init__(self, graph: GraphService) -> None:
        self.graph = graph

    async def induce_for_node(self, node: NodeResponse) -> list[NodeResponse]:
        if node.type == NodeType.TOPIC_ROOT:
            return []
        current_memberships = (
            await self.graph.repository.topic_memberships_for_node(
                node.node_id,
                self.graph.user.id,
            )
        )
        topics = await self._induce_topics(node)
        induced: list[NodeResponse] = []
        for topic in topics[:MAX_TOPICS_PER_NODE]:
            resolved = await self.resolve(
                topic=topic,
                description=f"AI 根据节点“{node.title}”的完整内容归纳出的主题。",
                link_existing=True,
                max_links=10,
            )
            root = resolved.topic
            induced.append(root)

        desired_topic_ids = {root.node_id for root in induced}
        stale_topic_ids = {
            membership["topic_id"]
            for membership in current_memberships
            if membership["topic_id"] not in desired_topic_ids
        }
        for membership in current_memberships:
            if membership["topic_id"] in stale_topic_ids:
                await self.graph.repository.delete_topic_membership(
                    membership["membership_id"],
                    self.graph.user.id,
                )

        for index, root in enumerate(induced):
            await self._ensure_membership(
                node_id=node.node_id,
                topic_id=root.node_id,
                role="primary" if index == 0 else "secondary",
                score=0.9 if index == 0 else 0.75,
            )

        for topic_id in stale_topic_ids:
            if await self.graph.repository.count_topic_root_members(
                topic_id,
                self.graph.user.id,
            ):
                continue
            try:
                root = await self.graph.get_node(topic_id)
                if root.status == NodeStatus.ACTIVE:
                    await self.graph.archive_node(topic_id, root.version)
            except Exception:
                continue

        if stale_topic_ids or len(induced) != len(current_memberships):
            event_service = EventService(
                self.graph.db,
                user_id=self.graph.user.id,
            )
            event = await event_service.stage(
                "topic.memberships.reconciled",
                {
                    "node_id": node.node_id,
                    "removed_topic_ids": sorted(stale_topic_ids),
                    "active_topic_ids": [
                        root.node_id for root in induced
                    ],
                },
            )
            await self.graph.db.commit()
            event_service.broadcast(event)
        await self._remember_topic_hash(node)
        return induced

    async def backfill_changed_nodes(self, nodes: list[NodeResponse]) -> int:
        state_key = f"topic_induce_state:{self.graph.user.id}"
        row = await self.graph.db.scalar(
            select(AppSetting).where(AppSetting.key == state_key)
        )
        state = dict(row.value_json) if row is not None and isinstance(row.value_json, dict) else {}
        changed = 0
        for node in nodes:
            if node.type == NodeType.TOPIC_ROOT:
                continue
            topic_count = await self.graph.repository.count_topic_memberships_for_node(
                node.node_id,
                self.graph.user.id,
            )
            if (
                node.content_hash
                and state.get(node.node_id) == node.content_hash
                and topic_count <= MAX_TOPICS_PER_NODE
            ):
                continue
            await self.induce_for_node(node)
            changed += 1
        return changed

    async def _induce_topics(self, node: NodeResponse) -> list[str]:
        roots = [
            candidate
            for candidate in await self.graph.list_nodes(limit=300)
            if candidate.type == NodeType.TOPIC_ROOT
            and candidate.status not in {NodeStatus.ARCHIVED, NodeStatus.REJECTED}
        ]
        payload = {
            "task": "Induce one to three concise conceptual themes from the full node.",
            "node": {
                "title": node.title,
                "content": node.content,
                "tags": node.entity_tags,
            },
            "existing_topics": [root.title for root in roots],
            "proposed_topic": node.title.strip()[:80],
            "constraints": {
                "return_topics": True,
                "max_topics": MAX_TOPICS_PER_NODE,
                "prefer_reusing_existing_topics": True,
                "avoid_single_keyword_duplicates": True,
            },
        }
        settings = get_settings()
        try:
            result = await build_chat_model(settings).generate_json(
                purpose="TopicInducer",
                payload=payload,
                privacy_level=PrivacyLevel(node.privacy_level),
            )
        except Exception:
            result = await LocalAnalyticModel().generate_json(
                purpose="TopicInducer",
                payload=payload,
                privacy_level=PrivacyLevel(node.privacy_level),
            )
        candidates = _extract_topic_candidates(result)
        deduped: list[str] = []
        for candidate in candidates:
            normalized = _normalize_topic(candidate)
            if not normalized:
                continue
            if any(
                cosine_similarity(embed_text(normalized), embed_text(existing)) >= 0.88
                for existing in deduped
            ):
                continue
            deduped.append(normalized)
        return deduped[:MAX_TOPICS_PER_NODE]

    async def resolve(
        self,
        *,
        topic: str,
        description: str = "",
        link_existing: bool = True,
        max_links: int = 10,
    ) -> TopicResolveResponse:
        normalized = topic.strip()
        candidates = [
            node
            for node in await self.graph.list_nodes(limit=300)
            if node.type == NodeType.TOPIC_ROOT
            and node.status not in {NodeStatus.ARCHIVED, NodeStatus.REJECTED}
        ]
        topic_vector = embed_text(normalized)
        ranked = sorted(
            (
                (
                    max(
                        cosine_similarity(topic_vector, embed_text(candidate.title)),
                        1.0 if candidate.title.casefold() == normalized.casefold() else 0.0,
                        0.9
                        if (
                            len(normalized) >= 2
                            and len(candidate.title) >= 2
                            and (
                                normalized in candidate.title
                                or candidate.title in normalized
                            )
                        )
                        else 0.0,
                    ),
                    candidate,
                )
                for candidate in candidates
            ),
            key=lambda item: item[0],
            reverse=True,
        )
        reused = bool(ranked and ranked[0][0] >= TOPIC_MATCH_THRESHOLD)
        if reused:
            root = ranked[0][1]
        else:
            root = await self.graph.create_node(
                NodeCreate(
                    type=NodeType.TOPIC_ROOT,
                    title=normalized,
                    content=description or f"主题：{normalized}",
                    content_summary=(description or f"主题：{normalized}")[:280],
                    entity_tags=[normalized],
                    status=NodeStatus.ACTIVE,
                )
            )

        linked: list[str] = []
        if link_existing and max_links:
            nodes = [
                node
                for node in await self.graph.list_nodes(limit=300)
                if node.type != NodeType.TOPIC_ROOT
                and node.status not in {NodeStatus.ARCHIVED, NodeStatus.REJECTED}
            ]
            scored = sorted(
                (
                    (
                        max(
                            cosine_similarity(topic_vector, embed_text(node.title)),
                            cosine_similarity(
                                topic_vector,
                                embed_text(f"{node.title} {node.content}"),
                            ),
                        ),
                        node,
                    )
                    for node in nodes
                ),
                key=lambda item: item[0],
                reverse=True,
            )
            for score, node in scored[:max_links]:
                if score < TOPIC_LINK_THRESHOLD:
                    continue
                if await self.graph.repository.has_topic_membership(
                    node.node_id, root.node_id, self.graph.user.id
                ):
                    linked.append(node.node_id)
                    continue
                if (
                    await self.graph.repository.count_topic_memberships_for_node(
                        node.node_id,
                        self.graph.user.id,
                    )
                    >= MAX_TOPICS_PER_NODE
                ):
                    continue
                await self.graph.repository.create_topic_membership(
                    membership_id=new_id("topicmember"),
                    node_id=node.node_id,
                    topic_id=root.node_id,
                    owner_id=self.graph.user.id,
                    membership_role="primary",
                    association_score=round(score, 4),
                    confidence=round(min(1.0, score), 4),
                    assigned_by="topic_match" if reused else "ai",
                    created_at=datetime.now(UTC),
                )
                linked.append(node.node_id)
        return TopicResolveResponse(topic=root, reused=reused, linked_node_ids=linked)

    async def _ensure_membership(
        self,
        *,
        node_id: str,
        topic_id: str,
        role: str,
        score: float,
    ) -> None:
        if await self.graph.repository.has_topic_membership(
            node_id,
            topic_id,
            self.graph.user.id,
        ):
            return
        if (
            await self.graph.repository.count_topic_memberships_for_node(
                node_id,
                self.graph.user.id,
            )
            >= MAX_TOPICS_PER_NODE
        ):
            return
        await self.graph.repository.create_topic_membership(
            membership_id=new_id("topicmember"),
            node_id=node_id,
            topic_id=topic_id,
            owner_id=self.graph.user.id,
            membership_role=role,
            association_score=round(score, 4),
            confidence=round(min(1.0, score), 4),
            assigned_by="ai",
            created_at=datetime.now(UTC),
        )

    async def _remember_topic_hash(self, node: NodeResponse) -> None:
        state_key = f"topic_induce_state:{self.graph.user.id}"
        row = await self.graph.db.scalar(
            select(AppSetting).where(AppSetting.key == state_key)
        )
        state = dict(row.value_json) if row is not None and isinstance(row.value_json, dict) else {}
        if not node.content_hash:
            return
        state[node.node_id] = node.content_hash
        if row is None:
            self.graph.db.add(AppSetting(key=state_key, value_json=state))
        else:
            row.value_json = state
        await self.graph.db.commit()


def _normalize_topic(value: str) -> str:
    normalized = re.sub(r"\s+", " ", value).strip(" #，。；：,.;:")
    if not normalized or len(normalized) > 80:
        return ""
    return normalized


def _extract_topic_candidates(result: dict[str, Any]) -> list[str]:
    candidates: list[str] = []
    nested = result.get("result")
    if isinstance(nested, dict):
        candidates.extend(_extract_topic_candidates(nested))
    for key in ("topics", "themes", "labels"):
        value = result.get(key)
        if isinstance(value, list):
            for item in value:
                if isinstance(item, str):
                    candidates.append(item)
                elif isinstance(item, dict):
                    topic = (
                        item.get("topic")
                        or item.get("name")
                        or item.get("title")
                        or item.get("label")
                        or item.get("topic_name")
                    )
                    if topic:
                        candidates.append(str(topic))
    for key in ("topic", "primary_topic", "proposed_topic", "theme"):
        value = result.get(key)
        if isinstance(value, str):
            candidates.append(value)
        elif isinstance(value, dict):
            topic = (
                value.get("topic")
                or value.get("name")
                or value.get("title")
                or value.get("label")
                or value.get("topic_name")
            )
            if topic:
                candidates.append(str(topic))
    return list(dict.fromkeys(candidates))
