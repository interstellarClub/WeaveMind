import pytest
from app.ai.providers import OpenAICompatibleModel
from app.core.config import Settings
from app.core.errors import AppError
from app.domain.privacy import PrivacyLevel


@pytest.mark.asyncio
async def test_external_model_rejects_l3_before_network_call() -> None:
    model = OpenAICompatibleModel(
        Settings(
            ai_base_url="https://example.invalid/v1",
            ai_api_key="test",
            ai_model="test-model",
        )
    )
    with pytest.raises(AppError) as error:
        await model.generate_json(
            purpose="Critic",
            payload={"content": "绝密"},
            privacy_level=PrivacyLevel.L3,
        )
    assert error.value.status_code == 403
