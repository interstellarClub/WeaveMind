from typing import Any

from app.ai.ensemble import EnsembleChatModel
from app.core.config import Settings
from app.domain.privacy import PrivacyLevel


class FixedModel:
    def __init__(self, name: str, relation_type: str, confidence: float) -> None:
        self.name = name
        self.relation_type = relation_type
        self.confidence = confidence

    async def generate_json(
        self,
        *,
        purpose: str,
        payload: dict[str, Any],
        privacy_level: PrivacyLevel,
    ) -> dict[str, Any]:
        return {
            "relation_type": self.relation_type,
            "confidence": self.confidence,
            "purpose": purpose,
        }


async def test_ensemble_records_agreement_and_disagreement() -> None:
    agreeing = EnsembleChatModel(
        [
            FixedModel("model-a", "tension", 0.8),
            FixedModel("model-b", "tension", 0.8),
        ]
    )
    result = await agreeing.evaluate(
        purpose="RelationJudge",
        payload={},
        privacy_level=PrivacyLevel.L1,
    )
    assert result.cross_validated is True
    assert result.agreement == 1.0
    assert result.output["_ensemble"]["successful_models"] == 2

    disagreeing = EnsembleChatModel(
        [
            FixedModel("model-a", "tension", 0.8),
            FixedModel("model-b", "similar", 0.8),
        ]
    )
    result = await disagreeing.evaluate(
        purpose="RelationJudge",
        payload={},
        privacy_level=PrivacyLevel.L1,
    )
    assert result.cross_validated is True
    assert result.agreement == 0.5


def test_unconfigured_models_fall_back_to_single_local_model() -> None:
    from app.ai.ensemble import build_chat_models

    models = build_chat_models(Settings(ai_provider="disabled", ai_models_json=""))
    assert len(models) == 1
    assert models[0].name == "local-analytic"
