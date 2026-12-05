import json
import os
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.core.errors import AppError

ALLOWED_PROVIDERS = {
    "local",
    "openai_compatible",
    "openai",
    "deepseek",
    "minimax",
}


def update_model_configs(
    settings: Settings,
    configs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    if settings.ai_models_json.strip():
        raise AppError(
            409,
            "model_config_from_environment",
            "AI_MODELS_JSON 由环境变量固定，不能从网页覆盖",
        )
    normalized = []
    existing_by_name = {
        str(item.get("name")): item for item in _load(settings)
    }
    for config in configs:
        provider = str(config.get("provider", "")).strip()
        if provider not in ALLOWED_PROVIDERS:
            raise AppError(
                400,
                "unsupported_model_provider",
                f"不支持的模型 Provider：{provider}",
            )
        item = {
            "name": str(config.get("name") or provider),
            "provider": provider,
        }
        for key in ("base_url", "model", "api_key"):
            value = config.get(key)
            if value:
                item[key] = str(value)
        previous = existing_by_name.get(item["name"])
        if "api_key" not in item and previous and previous.get("api_key"):
            item["api_key"] = previous["api_key"]
        normalized.append(item)
    path = settings.ai_models_path
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(normalized, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.chmod(temporary, 0o600)
    temporary.replace(path)
    return normalized


def public_model_configs(settings: Settings) -> list[dict[str, Any]]:
    configs = _load(settings)
    return [
        {
            **{key: value for key, value in config.items() if key != "api_key"},
            "has_api_key": bool(config.get("api_key")),
        }
        for config in configs
    ]


def _load(settings: Settings) -> list[dict[str, Any]]:
    if settings.ai_models_json.strip():
        value = json.loads(settings.ai_models_json)
        return value if isinstance(value, list) else []
    path = Path(settings.ai_models_path)
    if not path.is_file():
        return []
    value = json.loads(path.read_text(encoding="utf-8"))
    return value if isinstance(value, list) else []
