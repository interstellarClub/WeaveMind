from fastapi import APIRouter

from app.ai.ensemble import build_chat_models, parse_model_configs
from app.core.config import get_settings

router = APIRouter(prefix="/models", tags=["models"])


@router.get("/status")
async def model_status() -> dict:
    settings = get_settings()
    models = build_chat_models(settings)
    configs = parse_model_configs(settings)
    return {
        "provider_mode": settings.ai_provider,
        "model_count": len(models),
        "cross_validation_enabled": len(models) >= 2,
        "models": [
            {
                "name": model.name,
                "provider": (
                    configs[index].get("provider", "openai_compatible")
                    if index < len(configs)
                    else "local"
                ),
                "has_api_key": bool(
                    configs[index].get("api_key")
                    if index < len(configs)
                    else settings.ai_api_key
                ),
            }
            for index, model in enumerate(models)
        ],
    }
