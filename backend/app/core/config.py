from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "WeaveMind"
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    api_prefix: str = "/api/v1"
    database_url: str = "sqlite+aiosqlite:///./data/sqlite/weavemind.db"
    ladybug_database_path: Path = Path("./data/ladybug/weavemind.lbug")
    object_store_path: Path = Path("./data/objects")
    report_store_path: Path = Path("./data/reports")
    session_secret: str = Field(default="development-only-change-me", min_length=16)
    internal_api_token: str = Field(default="development-internal-token", min_length=16)
    qq_allowed_group_ids: str = ""
    session_cookie_name: str = "weavemind_session"
    session_ttl_hours: int = 24 * 7
    ai_provider: str = "disabled"
    ai_base_url: str | None = None
    ai_api_key: str | None = None
    ai_model: str | None = None
    ai_models_json: str = ""
    ai_models_path: Path = Path("./data/model_providers.json")
    ai_embedding_model: str | None = None
    ai_embedding_base_url: str | None = None
    ai_transcription_model: str | None = None
    ai_vision_model: str | None = None
    ffmpeg_path: str | None = None
    worker_id: str = "worker-local"
    worker_poll_seconds: float = 1.0
    task_expiry_hours: int = 24 * 7
    worker_api_base_url: str = "http://127.0.0.1:8000"
    autonomy_enabled: bool = True
    source_background_processing_enabled: bool = True

    @property
    def qq_allowed_groups(self) -> set[str]:
        return {
            item.strip()
            for item in self.qq_allowed_group_ids.split(",")
            if item.strip()
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()


def ensure_local_database(settings: Settings) -> None:
    database_url = make_url(settings.database_url)
    if database_url.get_backend_name() == "sqlite":
        return
    if database_url.host not in {None, "127.0.0.1", "::1", "localhost"}:
        raise ValueError(
            "DATABASE_URL must point to a database on this computer; "
            "remote business databases are not supported"
        )


def ensure_runtime_directories(settings: Settings) -> None:
    ensure_local_database(settings)
    settings.ladybug_database_path.parent.mkdir(parents=True, exist_ok=True)
    settings.object_store_path.mkdir(parents=True, exist_ok=True)
    settings.report_store_path.mkdir(parents=True, exist_ok=True)
