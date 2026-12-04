import pytest
from app.core.config import Settings, ensure_local_database


def test_local_sqlite_database_is_supported() -> None:
    ensure_local_database(
        Settings(database_url="sqlite+aiosqlite:///./data/sqlite/weavemind.db")
    )


def test_remote_business_database_is_rejected() -> None:
    settings = Settings(
        database_url="postgresql+asyncpg://weavemind:secret@db.example.com/weavemind"
    )

    with pytest.raises(ValueError, match="database on this computer"):
        ensure_local_database(settings)
