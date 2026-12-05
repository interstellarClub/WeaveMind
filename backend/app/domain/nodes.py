from enum import StrEnum


class NodeType(StrEnum):
    INSPIRATION = "Inspiration"
    IDEA = "Idea"
    VIEWPOINT = "Viewpoint"
    THOUGHT = "Thought"
    REFERENCE = "Reference"
    TOPIC_ROOT = "TopicRoot"


class NodeStatus(StrEnum):
    ACTIVE = "active"
    STAGED = "staged"
    QUARANTINED = "quarantined"
    PROMOTED = "promoted"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"
    ARCHIVED = "archived"


NODE_TRANSITIONS: dict[NodeStatus, set[NodeStatus]] = {
    NodeStatus.ACTIVE: {
        NodeStatus.ARCHIVED,
        NodeStatus.SUPERSEDED,
        NodeStatus.REJECTED,
    },
    NodeStatus.STAGED: {
        NodeStatus.QUARANTINED,
        NodeStatus.PROMOTED,
        NodeStatus.ARCHIVED,
        NodeStatus.REJECTED,
    },
    NodeStatus.QUARANTINED: {
        NodeStatus.PROMOTED,
        NodeStatus.ARCHIVED,
        NodeStatus.REJECTED,
    },
    NodeStatus.PROMOTED: {NodeStatus.ARCHIVED},
    NodeStatus.SUPERSEDED: set(),
    NodeStatus.ARCHIVED: {NodeStatus.ACTIVE, NodeStatus.PROMOTED},
    NodeStatus.REJECTED: set(),
}


def validate_node_transition(current: NodeStatus, target: NodeStatus) -> None:
    if current == target:
        return
    if target not in NODE_TRANSITIONS[current]:
        from app.core.errors import AppError

        raise AppError(
            409,
            "invalid_node_transition",
            f"节点不能从 {current.value} 转到 {target.value}",
        )
