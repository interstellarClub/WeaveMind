import asyncio
import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from app.ai.providers import (
    ChatModel,
    LocalAnalyticModel,
    OpenAICompatibleModel,
)
from app.core.config import Settings
from app.domain.privacy import PrivacyLevel


@dataclass(frozen=True)
class ModelVoice:
    name: str
    output: dict[str, Any] | None
    error: str | None = None


@dataclass(frozen=True)
class EnsembleResult:
    output: dict[str, Any]
    voices: list[ModelVoice] = field(default_factory=list)
    agreement: float = 0.0
    cross_validated: bool = False


class EnsembleChatModel:
    name = "multi-model-ensemble"

    def __init__(self, models: list[ChatModel]) -> None:
        if not models:
            raise ValueError("at least one chat model is required")
        self.models = models

    async def _voice(
        self,
        model: ChatModel,
        *,
        purpose: str,
        payload: dict[str, Any],
        privacy_level: PrivacyLevel,
    ) -> ModelVoice:
        try:
            output = await model.generate_json(
                purpose=purpose,
                payload=payload,
                privacy_level=privacy_level,
            )
            return ModelVoice(name=model.name, output=output)
        except Exception as error:
            return ModelVoice(name=model.name, output=None, error=str(error)[:500])

    async def evaluate(
        self,
        *,
        purpose: str,
        payload: dict[str, Any],
        privacy_level: PrivacyLevel,
    ) -> EnsembleResult:
        voices = list(
            await asyncio.gather(
                *[
                    self._voice(
                        model,
                        purpose=purpose,
                        payload=payload,
                        privacy_level=privacy_level,
                    )
                    for model in self.models
                ]
            )
        )
        successful = [voice for voice in voices if voice.output is not None]
        if not successful:
            errors = "; ".join(voice.error or "unknown error" for voice in voices)
            raise RuntimeError(f"all models failed: {errors}")
        groups: dict[str, list[ModelVoice]] = {}
        for voice in successful:
            signature = hashlib.sha256(
                json.dumps(voice.output, ensure_ascii=False, sort_keys=True).encode()
            ).hexdigest()
            groups.setdefault(signature, []).append(voice)
        consensus = max(groups.values(), key=len)
        agreement = len(consensus) / len(voices) if voices else 0.0
        output = dict(consensus[0].output or {})
        output["_ensemble"] = {
            "model_count": len(self.models),
            "successful_models": len(successful),
            "agreement": round(agreement, 4),
            "cross_validated": len(successful) >= 2,
            "votes": [
                {"model": voice.name, "error": voice.error}
                for voice in voices
            ],
        }
        return EnsembleResult(
            output=output,
            voices=voices,
            agreement=round(agreement, 4),
            cross_validated=len(successful) >= 2,
        )

    async def generate_json(
        self,
        *,
        purpose: str,
        payload: dict[str, Any],
        privacy_level: PrivacyLevel,
    ) -> dict[str, Any]:
        return (
            await self.evaluate(
                purpose=purpose,
                payload=payload,
                privacy_level=privacy_level,
            )
        ).output


def parse_model_configs(settings: Settings) -> list[dict[str, Any]]:
    if settings.ai_models_json.strip():
        value = json.loads(settings.ai_models_json)
        if not isinstance(value, list):
            raise ValueError("AI_MODELS_JSON must be a JSON array")
        return [item for item in value if isinstance(item, dict)]
    return []


def build_chat_models(settings: Settings) -> list[ChatModel]:
    configs = parse_model_configs(settings)
    if not configs:
        if (
            settings.ai_provider == "openai_compatible"
            and settings.ai_base_url
            and settings.ai_model
        ):
            return [OpenAICompatibleModel(settings)]
        return [LocalAnalyticModel()]
    models: list[ChatModel] = []
    for config in configs:
        provider = str(config.get("provider", "local"))
        if provider == "local":
            models.append(LocalAnalyticModel())
            continue
        if provider not in {"openai_compatible", "openai", "deepseek", "minimax"}:
            raise ValueError(f"unsupported model provider: {provider}")
        model_settings = settings.model_copy(
            update={
                "ai_base_url": config.get("base_url") or settings.ai_base_url,
                "ai_api_key": config.get("api_key"),
                "ai_model": config.get("model") or settings.ai_model,
            }
        )
        model = OpenAICompatibleModel(model_settings)
        if config.get("name"):
            model.name = str(config["name"])
        models.append(model)
    return models or [LocalAnalyticModel()]


def build_ensemble(settings: Settings) -> EnsembleChatModel:
    return EnsembleChatModel(build_chat_models(settings))
