from datetime import UTC, datetime

from app.core.ids import new_id
from app.domain.nodes import NodeStatus, NodeType
from app.schemas.graph import NodeCreate
from app.schemas.topic import TopicResolveResponse
from app.services.embedding_service import cosine_similarity, embed_text
from app.services.graph_service import GraphService

TOPIC_MATCH_THRESHOLD = 0.82
TOPIC_LINK_THRESHOLD = 0.22


class TopicService:
    def __init__(self, graph: GraphService) -> None:
        self.graph = graph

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
                await self.graph.repository.create_topic_membership(
                    membership_id=new_id("topicmember"),
                    node_id=node.node_id,
                    topic_id=root.node_id,
                    owner_id=self.graph.user.id,
                    membership_role="primary",
                    association_score=round(score, 4),
                    confidence=round(min(1.0, score), 4),
                    assigned_by="user" if not reused else "topic_match",
                    created_at=datetime.now(UTC),
                )
                linked.append(node.node_id)
        return TopicResolveResponse(topic=root, reused=reused, linked_node_ids=linked)
