from typing import Annotated

from fastapi import Cookie, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.errors import AppError
from app.repositories.ladybug.database import GraphStore
from app.repositories.sql.models import User
from app.repositories.sql.session import SessionLocal, get_db
from app.services.auth_service import resolve_session

DatabaseSession = Annotated[AsyncSession, Depends(get_db)]


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    return SessionLocal


SessionFactoryDep = Annotated[
    async_sessionmaker[AsyncSession],
    Depends(get_session_factory),
]


def get_graph_store(request: Request) -> GraphStore:
    store = getattr(request.app.state, "graph_store", None)
    if store is None:
        raise RuntimeError("graph store is not initialized")
    return store


GraphStoreDep = Annotated[GraphStore, Depends(get_graph_store)]


async def get_current_user(
    request: Request,
    db: DatabaseSession,
    session_token: Annotated[str | None, Cookie(alias="weavemind_session")] = None,
) -> User:
    settings = get_settings()
    token = session_token
    if not token:
        token = request.cookies.get(settings.session_cookie_name)
    if not token:
        raise AppError(401, "not_authenticated", "请先登录")
    user, _session = await resolve_session(db, token)
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
