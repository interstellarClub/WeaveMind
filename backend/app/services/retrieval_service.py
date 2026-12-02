from dataclasses import dataclass

from app.domain.nodes import NodeStatus
from app.schemas.graph import NodeResponse
from app.services.embedding_service import cosine_similarity, embed_text, tokenize

_CONFLICT_MARKERS = {
    "冲突",
    "矛盾",
    "风险",
    "限制",
    "相反",
    "问题",
    "失败",
    "不能",
    "不应",
}


@dataclass(frozen=True)
class ScoredNode:
    node: NodeResponse
    score: float
    shared_terms: tuple[str, ...]
    has_conflict_marker: bool


class LocalRetrievalService:
    def search(self, query: str, nodes: list[NodeResponse], limit: int = 8) -> list[ScoredNode]:
        query_vector = embed_text(query)
        query_terms = set(tokenize(query))
        scored = []
        for node in nodes:
            if node.status in {NodeStatus.ARCHIVED, NodeStatus.REJECTED}:
                continue
            text_values = (node.title, node.content, " ".join(node.entity_tags))
            node_terms = set(tokenize(" ".join(text_values)))
            lexical = (
                len(query_terms & node_terms) / len(query_terms | node_terms)
                if query_terms
                else 0.0
            )
            vector_score = cosine_similarity(query_vector, embed_text(" ".join(text_values)))
            score = max(lexical, (vector_score + 1) / 2)
            if score <= 0.05:
                continue
            shared = tuple(sorted(query_terms & node_terms))[:8]
            has_conflict = any(marker in " ".join(text_values) for marker in _CONFLICT_MARKERS)
            scored.append(ScoredNode(node, score, shared, has_conflict))
        return sorted(scored, key=lambda item: item.score, reverse=True)[:limit]
