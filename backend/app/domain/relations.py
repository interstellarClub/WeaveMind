from enum import StrEnum


class RelationType(StrEnum):
    SIMILAR = "similar"
    COMPLEMENTARY = "complementary"
    CAUSAL = "causal"
    TENSION = "tension"
    FUSIBLE = "fusible"
    HYPERNYM = "hypernym"
    EVOLVES_TO = "evolves_to"
    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"
    DERIVED_FROM = "derived_from"
    SUPERSEDES = "supersedes"
    TOPIC_MEMBERSHIP = "topic_membership"


class RelationStatus(StrEnum):
    ACTIVE = "active"
    STAGED = "staged"
    QUARANTINED = "quarantined"
    PROMOTED = "promoted"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"
    ARCHIVED = "archived"


RELATION_TRANSITIONS: dict[RelationStatus, set[RelationStatus]] = {
    RelationStatus.ACTIVE: {
        RelationStatus.SUPERSEDED,
        RelationStatus.ARCHIVED,
        RelationStatus.REJECTED,
    },
    RelationStatus.STAGED: {
        RelationStatus.QUARANTINED,
        RelationStatus.PROMOTED,
        RelationStatus.REJECTED,
    },
    RelationStatus.QUARANTINED: {RelationStatus.PROMOTED, RelationStatus.REJECTED},
    RelationStatus.PROMOTED: {
        RelationStatus.SUPERSEDED,
        RelationStatus.ARCHIVED,
    },
    RelationStatus.SUPERSEDED: set(),
    RelationStatus.ARCHIVED: {RelationStatus.ACTIVE, RelationStatus.PROMOTED},
    RelationStatus.REJECTED: set(),
}


def validate_relation_transition(current: RelationStatus, target: RelationStatus) -> None:
    if current == target:
        return
    if target not in RELATION_TRANSITIONS[current]:
        from app.core.errors import AppError

        raise AppError(
            409,
            "invalid_relation_transition",
            f"关系不能从 {current.value} 转到 {target.value}",
        )
