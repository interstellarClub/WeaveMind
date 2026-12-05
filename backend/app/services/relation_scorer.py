import math
from dataclasses import asdict, dataclass

from app.schemas.graph import NodeResponse
from app.services.embedding_service import cosine_similarity, embed_text, tokenize

SCORE_VERSION = "relation-score-v2"
CALIBRATION_VERSION = "heuristic-v1"

THRESHOLDS = {
    "similar": 0.36,
    "complementary": 0.35,
    "tension": 0.36,
    "fusible": 0.68,
    "causal": 0.60,
    "supports": 0.55,
    "evolves_to": 0.55,
    "derived_from": 0.60,
    "supersedes": 0.60,
}


@dataclass(frozen=True)
class RelationScore:
    association_score: float
    confidence: float
    semantic_similarity: float
    lexical_similarity: float
    topic_cohesion: float
    evidence_support: float
    graph_support: float
    model_confidence: float
    contradiction_penalty: float = 0.0
    score_version: str = SCORE_VERSION
    calibration_version: str = CALIBRATION_VERSION

    def as_dict(self) -> dict[str, float | str]:
        return asdict(self)


def _jaccard(left: set[str], right: set[str]) -> float:
    if not left and not right:
        return 0.0
    return len(left & right) / len(left | right)


def _logistic(value: float) -> float:
    if value >= 0:
        return 1.0 / (1.0 + math.exp(-value))
    exp_value = math.exp(value)
    return exp_value / (1.0 + exp_value)


def score_relation(
    source: NodeResponse,
    target: NodeResponse,
    *,
    relation_type: str,
    model_confidence: float = 0.0,
) -> RelationScore:
    return score_relation_text(
        source,
        target_title=target.title,
        target_content=target.content,
        target_tags=target.entity_tags,
        target_source_ids=target.source_ids,
        relation_type=relation_type,
        model_confidence=model_confidence,
    )


def score_relation_text(
    source: NodeResponse,
    *,
    target_title: str,
    target_content: str,
    target_tags: list[str],
    target_source_ids: list[str],
    relation_type: str,
    model_confidence: float = 0.0,
) -> RelationScore:
    semantic = max(
        0.0,
        min(
            1.0,
            (
                cosine_similarity(
                    embed_text(f"{source.title}\n{source.content}"),
                    embed_text(f"{target_title}\n{target_content}"),
                )
                + 1
            )
            / 2,
        ),
    )
    lexical = _jaccard(
        set(tokenize(f"{source.title} {source.content}")),
        set(tokenize(f"{target_title} {target_content}")),
    )
    topic = _jaccard(set(source.entity_tags), set(target_tags))
    evidence = _jaccard(set(source.source_ids), set(target_source_ids))
    graph = 1.0 if topic >= 0.5 or evidence > 0 else 0.0
    source_text = f"{source.title}\n{source.content}"
    target_text = f"{target_title}\n{target_content}"
    conflict_markers = ("冲突", "矛盾", "风险", "限制", "不能", "不应", "反之")
    has_conflict = any(
        marker in source_text or marker in target_text for marker in conflict_markers
    )
    contradiction_penalty = (
        0.20
        if has_conflict and relation_type not in {"tension", "contradicts"}
        else 0.0
    )
    association = round(
        0.35 * semantic
        + 0.20 * topic
        + 0.10 * lexical
        + 0.10 * graph
        + 0.10 * evidence
        + 0.15 * model_confidence,
        4,
    )
    calibrated = _logistic(
        -1.55
        + 3.1 * model_confidence
        + 2.2 * evidence
        + 2.0 * semantic
        + 1.5 * topic
        + 0.8 * graph
        - 2.0 * contradiction_penalty
    )
    return RelationScore(
        association_score=association,
        confidence=round(calibrated, 4),
        semantic_similarity=round(semantic, 4),
        lexical_similarity=round(lexical, 4),
        topic_cohesion=round(topic, 4),
        evidence_support=round(evidence, 4),
        graph_support=graph,
        model_confidence=round(model_confidence, 4),
        contradiction_penalty=contradiction_penalty,
    )


def relation_passes(score: RelationScore, relation_type: str) -> bool:
    threshold = THRESHOLDS.get(relation_type, 0.78)
    return (
        score.semantic_similarity >= 0.50
        and score.association_score >= threshold
        and score.confidence >= 0.30
    )
