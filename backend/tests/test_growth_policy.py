from app.services.growth_service import GrowthPolicy
from app.services.relation_scorer import RelationScore


def test_growth_policy_rejects_low_quality_candidate() -> None:
    policy = GrowthPolicy()
    weak = RelationScore(
        association_score=0.2,
        confidence=0.2,
        semantic_similarity=0.3,
        lexical_similarity=0.1,
        topic_cohesion=0.1,
        evidence_support=0.0,
        graph_support=0.0,
        model_confidence=0.2,
    )

    admitted, value, reason = policy.admit(weak)
    assert admitted is False
    assert value < policy.min_value_score
    assert reason == "association_below_threshold"


def test_growth_policy_enforces_depth_limit() -> None:
    policy = GrowthPolicy()
    policy.validate_depth(1, autonomous=True)
    try:
        policy.validate_depth(2, autonomous=True)
    except ValueError as error:
        assert "exceeds configured limit" in str(error)
    else:
        raise AssertionError("autonomous depth limit was not enforced")
