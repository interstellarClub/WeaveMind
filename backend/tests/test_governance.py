import pytest
from app.core.errors import AppError
from app.domain.nodes import NodeStatus, validate_node_transition
from app.domain.relations import RelationStatus, validate_relation_transition


def test_node_state_machine_allows_quarantine_to_promoted() -> None:
    validate_node_transition(NodeStatus.QUARANTINED, NodeStatus.PROMOTED)


def test_node_state_machine_rejects_promoted_to_rejected() -> None:
    with pytest.raises(AppError) as error:
        validate_node_transition(NodeStatus.PROMOTED, NodeStatus.REJECTED)

    assert error.value.code == "invalid_node_transition"


def test_relation_state_machine_allows_supersede() -> None:
    validate_relation_transition(
        RelationStatus.PROMOTED,
        RelationStatus.SUPERSEDED,
    )
