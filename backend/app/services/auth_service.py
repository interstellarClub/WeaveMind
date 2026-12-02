from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import (
    hash_password,
    hash_session_token,
    new_session_token,
    verify_password,
)
from app.repositories.sql.models import User, UserSession


def normalize_username(username: str) -> str:
    return username.strip().casefold()


async def create_user(
    db: AsyncSession,
    *,
    username: str,
    password: str,
    display_name: str,
) -> User:
    normalized = normalize_username(username)
    existing = await db.scalar(select(User).where(User.username == normalized))
    if existing is not None:
        raise AppError(409, "username_exists", "该用户名已存在")
    user = User(
        username=normalized,
        password_hash=hash_password(password),
        display_name=display_name.strip() or normalized,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def authenticate(
    db: AsyncSession,
    *,
    username: str,
    password: str,
    ttl_hours: int,
) -> tuple[User, str, datetime]:
    user = await db.scalar(
        select(User).where(User.username == normalize_username(username))
    )
    if user is None or not verify_password(password, user.password_hash):
        raise AppError(401, "invalid_credentials", "用户名或密码错误")
    if user.status != "active":
        raise AppError(403, "user_inactive", "该账号当前不可用")

    token = new_session_token()
    expires_at = datetime.now(UTC) + timedelta(hours=ttl_hours)
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_session_token(token),
            expires_at=expires_at,
        )
    )
    await db.commit()
    return user, token, expires_at


async def resolve_session(
    db: AsyncSession,
    token: str,
) -> tuple[User, UserSession]:
    now = datetime.now(UTC)
    row = (
        await db.execute(
            select(User, UserSession)
            .join(UserSession, UserSession.user_id == User.id)
            .where(
                UserSession.token_hash == hash_session_token(token),
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > now,
                User.status == "active",
            )
        )
    ).one_or_none()
    if row is None:
        raise AppError(401, "not_authenticated", "登录状态无效或已过期")
    user, session = row
    session.last_seen_at = now
    await db.commit()
    return user, session


async def revoke_session(db: AsyncSession, token: str) -> None:
    await db.execute(
        update(UserSession)
        .where(
            UserSession.token_hash == hash_session_token(token),
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )
    await db.commit()

