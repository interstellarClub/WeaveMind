import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select

from app.ai.providers import LocalAnalyticModel, build_chat_model
from app.core.config import get_settings
from app.core.ids import new_id
from app.domain.nodes import NodeStatus, NodeType
from app.domain.privacy import PrivacyLevel
from app.repositories.sql.models import AppSetting
from app.schemas.graph import NodeCreate, NodeResponse, NodeUpdate
from app.schemas.topic import (
    NodeTopicAssignment,
    TopicDetailResponse,
    TopicMemberResponse,
    TopicMergeRequest,
    TopicResolveResponse,
    TopicUpdateRequest,
)
from app.services.embedding_service import cosine_similarity, embed_text
from app.services.event_service import EventService
from app.services.graph_service import GraphService
from app.services.model_audit_service import record_model_invocations

TOPIC_MATCH_THRESHOLD = 0.82
TOPIC_LINK_THRESHOLD = 0.22
MAX_TOPICS_PER_NODE = 3
AI_AUTO_TOPIC_CONFIDENCE = 0.72


@dataclass(frozen=True)
class TopicProposal:
    name: str
    confidence: float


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
        for proposal in topics[:MAX_TOPICS_PER_NODE]:
            resolved = await self.resolve(
                topic=proposal.name,
                description=f"AI 根据节点“{node.title}”的完整内容归纳出的主题。",
                link_existing=True,
                max_links=10,
                induction_source="ai",
                confidence=proposal.confidence,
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
                if root.status not in {NodeStatus.ARCHIVED, NodeStatus.REJECTED}:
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

    async def _induce_topics(self, node: NodeResponse) -> list[TopicProposal]:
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
        await record_model_invocations(
            self.graph.db,
            user_id=self.graph.user.id,
            task_id=None,
            purpose="TopicInducer",
            privacy_level=node.privacy_level.value,
            output=result,
            prompt_version="topic-prompt-v2",
        )
        candidates = _extract_topic_candidates(result)
        deduped: list[TopicProposal] = []
        for candidate in candidates:
            normalized = _normalize_topic(candidate.name)
            if not normalized:
                continue
            if any(
                cosine_similarity(embed_text(normalized), embed_text(existing.name)) >= 0.88
                for existing in deduped
            ):
                continue
            deduped.append(TopicProposal(normalized, candidate.confidence))
        return deduped[:MAX_TOPICS_PER_NODE]

    async def resolve(
        self,
        *,
        topic: str,
        description: str = "",
        link_existing: bool = True,
        max_links: int = 10,
        induction_source: str = "user",
        confidence: float = 1.0,
    ) -> TopicResolveResponse:
        normalized = topic.strip()
        normalized_key = _normalize_topic_key(normalized)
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
                        1.0
                        if candidate.topic_key == normalized_key
                        or normalized_key
                        in {_normalize_topic_key(alias) for alias in candidate.topic_aliases}
                        else 0.0,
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
            if root.status in {NodeStatus.STAGED, NodeStatus.QUARANTINED}:
                root = await self.graph.decide_node(
                    root.node_id,
                    decision="confirm",
                    expected_version=root.version,
                    reason=f"{induction_source} 再次提出主题，达到复用支持条件",
                )
        else:
            status = (
                NodeStatus.ACTIVE
                if induction_source != "ai" or confidence >= AI_AUTO_TOPIC_CONFIDENCE
                else NodeStatus.STAGED
            )
            root = await self.graph.create_node(
                NodeCreate(
                    type=NodeType.TOPIC_ROOT,
                    title=normalized,
                    content=description or f"主题：{normalized}",
                    content_summary=(description or f"主题：{normalized}")[:280],
                    entity_tags=[normalized],
                    status=status,
                    origin="ai" if induction_source == "ai" else "user",
                    topic_key=normalized_key,
                    topic_aliases=[normalized],
                    topic_stability=confidence,
                    induction_source=induction_source,
                    quality_score=confidence,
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
        member_count = await self.graph.repository.count_topic_root_members(
            root.node_id,
            self.graph.user.id,
        )
        if root.member_count != member_count:
            root = await self.graph.update_node(
                root.node_id,
                NodeUpdate(
                    member_count=member_count,
                    topic_aliases=list(
                        dict.fromkeys([*root.topic_aliases, normalized])
                    ),
                    topic_stability=max(root.topic_stability, confidence),
                    expected_version=root.version,
                    change_reason="刷新主题成员统计",
                ),
            )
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

    async def detail(self, topic_id: str) -> TopicDetailResponse:
        topic = await self.graph.get_node(topic_id)
        if topic.type != NodeType.TOPIC_ROOT:
            from app.core.errors import AppError

            raise AppError(400, "not_topic_root", "指定节点不是主题根节点")
        members = await self.graph.repository.topic_members(
            topic_id,
            self.graph.user.id,
        )
        return TopicDetailResponse(
            topic=topic,
            members=[
                TopicMemberResponse(
                    node=NodeResponse.model_validate(item["node"]),
                    membership_role=item["membership_role"],
                    association_score=item["association_score"],
                    confidence=item["confidence"],
                    assigned_by=item["assigned_by"],
                )
                for item in members
            ],
        )

    async def update_topic(
        self,
        topic_id: str,
        payload: TopicUpdateRequest,
    ) -> NodeResponse:
        current = await self.graph.get_node(topic_id)
        if current.type != NodeType.TOPIC_ROOT:
            from app.core.errors import AppError

            raise AppError(400, "not_topic_root", "指定节点不是主题根节点")
        aliases = (
            list(dict.fromkeys([*current.topic_aliases, *payload.aliases]))
            if payload.aliases is not None
            else current.topic_aliases
        )
        return await self.graph.update_node(
            topic_id,
            NodeUpdate(
                title=payload.title,
                content=payload.description,
                topic_key=(
                    _normalize_topic_key(payload.title)
                    if payload.title is not None
                    else current.topic_key
                ),
                topic_aliases=aliases,
                quality_score=payload.quality_score,
                manual_override=True,
                expected_version=payload.expected_version,
                change_reason=payload.reason,
            ),
        )

    async def merge_topics(self, payload: TopicMergeRequest) -> TopicDetailResponse:
        from app.core.errors import AppError

        if payload.source_topic_id == payload.target_topic_id:
            raise AppError(400, "invalid_merge", "不能将主题合并到自身")
        source = await self.graph.get_node(payload.source_topic_id)
        target = await self.graph.get_node(payload.target_topic_id)
        if NodeType.TOPIC_ROOT not in {source.type, target.type}:
            raise AppError(400, "not_topic_root", "合并双方必须都是主题根节点")
        await self.graph.repository.merge_topic_memberships(
            source_topic_id=source.node_id,
            target_topic_id=target.node_id,
            owner_id=self.graph.user.id,
            updated_at=datetime.now(UTC),
        )
        await self.graph.archive_node(source.node_id, source.version)
        target_members = await self.graph.repository.count_topic_root_members(
            target.node_id,
            self.graph.user.id,
        )
        latest_target = await self.graph.get_node(target.node_id)
        await self.graph.update_node(
            target.node_id,
            NodeUpdate(
                member_count=target_members,
                topic_aliases=list(
                    dict.fromkeys(
                        [
                            *latest_target.topic_aliases,
                            source.title,
                            *source.topic_aliases,
                        ]
                    )
                ),
                expected_version=latest_target.version,
                change_reason=payload.reason,
            ),
        )
        return await self.detail(target.node_id)

    async def assign_topics(
        self,
        node_id: str,
        payload: NodeTopicAssignment,
    ) -> NodeResponse:
        from app.core.errors import AppError

        if len(set(payload.topic_ids)) > MAX_TOPICS_PER_NODE:
            raise AppError(409, "too_many_topics", "一个节点最多关联三个主题")
        current = await self.graph.get_node(node_id)
        if current.version != payload.expected_version:
            raise AppError(
                409,
                "version_conflict",
                "节点已被其他操作修改，请刷新后重试",
                {"current_version": current.version},
            )
        affected = await self.graph.repository.topic_ids_for_node(
            node_id,
            self.graph.user.id,
        )
        memberships: list[dict[str, Any]] = []
        now = datetime.now(UTC).isoformat()
        for index, topic_id in enumerate(dict.fromkeys(payload.topic_ids)):
            topic = await self.graph.get_node(topic_id)
            if topic.type != NodeType.TOPIC_ROOT:
                raise AppError(400, "not_topic_root", "只能将节点连接到主题根节点")
            memberships.append(
                {
                    "membership_id": new_id("topicmember"),
                    "topic_id": topic_id,
                    "membership_role": "primary" if index == 0 else "secondary",
                    "association_score": 1.0,
                    "confidence": 1.0,
                    "assigned_by": self.graph.user.id,
                    "created_at": now,
                }
            )
            affected.append(topic_id)
        await self.graph.repository.replace_node_topics(
            node_id=node_id,
            owner_id=self.graph.user.id,
            memberships=memberships,
        )
        updated = await self.graph.update_node(
            node_id,
            NodeUpdate(
                manual_override=True,
                expected_version=payload.expected_version,
                change_reason=payload.reason,
            ),
        )
        for topic_id in set(affected):
            await self._refresh_member_count(topic_id)
        return updated

    async def _refresh_member_count(self, topic_id: str) -> None:
        topic = await self.graph.get_node(topic_id)
        count = await self.graph.repository.count_topic_root_members(
            topic_id,
            self.graph.user.id,
        )
        if count == topic.member_count:
            return
        await self.graph.update_node(
            topic_id,
            NodeUpdate(
                member_count=count,
                expected_version=topic.version,
                change_reason="刷新主题成员统计",
            ),
        )


def _normalize_topic(value: str) -> str:
    normalized = re.sub(r"\s+", " ", value).strip(" #，。；：,.;:")
    if not normalized or len(normalized) > 80:
        return ""
    return normalized


def _normalize_topic_key(value: str) -> str:
    return re.sub(r"[\s#，。；：,.;:!?！？、/\\_-]+", "", value).casefold()


def _extract_topic_candidates(result: dict[str, Any]) -> list[TopicProposal]:
    candidates: list[TopicProposal] = []
    nested = result.get("result")
    if isinstance(nested, dict):
        candidates.extend(_extract_topic_candidates(nested))
    for key in ("topics", "themes", "labels"):
        value = result.get(key)
        if isinstance(value, list):
            for item in value:
                if isinstance(item, str):
                    candidates.append(TopicProposal(item, _confidence(result)))
                elif isinstance(item, dict):
                    topic = (
                        item.get("topic")
                        or item.get("name")
                        or item.get("title")
                        or item.get("label")
                        or item.get("topic_name")
                    )
                    if topic:
                        candidates.append(
                            TopicProposal(str(topic), _confidence(item, result))
                        )
    for key in ("topic", "primary_topic", "proposed_topic", "theme"):
        value = result.get(key)
        if isinstance(value, str):
            candidates.append(TopicProposal(value, _confidence(result)))
        elif isinstance(value, dict):
            topic = (
                value.get("topic")
                or value.get("name")
                or value.get("title")
                or value.get("label")
                or value.get("topic_name")
            )
            if topic:
                candidates.append(TopicProposal(str(topic), _confidence(value, result)))
    deduped: dict[str, TopicProposal] = {}
    for candidate in candidates:
        deduped.setdefault(candidate.name, candidate)
    return list(deduped.values())


def _confidence(*values: dict[str, Any]) -> float:
    for value in values:
        raw = value.get("confidence", value.get("score"))
        try:
            return min(1.0, max(0.0, float(raw)))
        except (TypeError, ValueError):
            continue
    return 0.6
