from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import select

from app.ai.ensemble import build_chat_models, parse_model_configs
from app.api.deps import CurrentUser, DatabaseSession
from app.core.config import get_settings
from app.repositories.sql.models import ModelInvocation
from app.services.model_config_service import (
    public_model_configs,
    update_model_configs,
)

router = APIRouter(prefix="/models", tags=["models"])


class ModelConfigUpdate(BaseModel):
    models: list[dict]


@router.get("/status")
async def model_status(user: CurrentUser) -> dict:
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


@router.get("/config")
async def model_config(user: CurrentUser) -> list[dict]:
    return public_model_configs(get_settings())


@router.put("/config")
async def save_model_config(payload: ModelConfigUpdate, user: CurrentUser) -> list[dict]:
    settings = get_settings()
    update_model_configs(settings, payload.models)
    return public_model_configs(settings)


@router.get("/invocations")
async def model_invocations(
    db: DatabaseSession,
    user: CurrentUser,
    limit: int = Query(default=100, ge=1, le=500),
) -> list[dict]:
    rows = (
        await db.scalars(
            select(ModelInvocation)
            .where(ModelInvocation.user_id == user.id)
            .order_by(ModelInvocation.created_at.desc())
            .limit(limit)
        )
    ).all()
    return [
        {
            "id": row.id,
            "task_id": row.task_id,
            "purpose": row.purpose,
            "provider": row.provider,
            "model": row.model,
            "prompt_version": row.prompt_version,
            "privacy_level": row.privacy_level,
            "status": row.status,
            "latency_ms": row.latency_ms,
            "input_tokens": row.input_tokens,
            "output_tokens": row.output_tokens,
            "cost": row.cost,
            "fallback": row.fallback,
            "error": row.error,
            "created_at": row.created_at,
        }
        for row in rows
    ]
