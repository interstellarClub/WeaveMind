from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from app.main import app
from app.repositories.sql.models import Base
from app.repositories.sql.session import get_db
from app.services.auth_service import create_user
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


@pytest.fixture
async def api_client(tmp_path: Path) -> AsyncIterator[AsyncClient]:
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async with session_factory() as db:
        await create_user(
            db,
            username="Owner",
            password="correct-password",
            display_name="知识所有者",
        )

    async def override_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        yield client
    app.dependency_overrides.clear()
    await engine.dispose()


async def test_login_me_logout_flow(api_client: AsyncClient) -> None:
    login = await api_client.post(
        "/api/v1/auth/login",
        json={"username": "owner", "password": "correct-password"},
    )
    assert login.status_code == 200
    assert login.json()["user"]["username"] == "owner"
    assert "HttpOnly" in login.headers["set-cookie"]

    me = await api_client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["display_name"] == "知识所有者"

    logout = await api_client.post("/api/v1/auth/logout")
    assert logout.status_code == 204
    assert (await api_client.get("/api/v1/auth/me")).status_code == 401


async def test_invalid_login_uses_error_contract(api_client: AsyncClient) -> None:
    response = await api_client.post(
        "/api/v1/auth/login",
        headers={"X-Request-ID": "req_test"},
        json={"username": "owner", "password": "wrong-password"},
    )

    assert response.status_code == 401
    assert response.headers["X-Request-ID"] == "req_test"
    assert response.json()["error"] == {
        "code": "invalid_credentials",
        "message": "用户名或密码错误",
        "details": {},
        "request_id": "req_test",
    }

