from fastapi import APIRouter, Request, Response

from app.api.deps import CurrentUser, DatabaseSession
from app.core.config import get_settings
from app.schemas.auth import LoginRequest, LoginResponse, UserResponse
from app.services.audit_service import write_audit
from app.services.auth_service import authenticate, revoke_session

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    response: Response,
    request: Request,
    db: DatabaseSession,
) -> LoginResponse:
    settings = get_settings()
    user, token, expires_at = await authenticate(
        db,
        username=payload.username,
        password=payload.password,
        ttl_hours=settings.session_ttl_hours,
    )
    await write_audit(
        db,
        actor_id=user.id,
        action="auth.login",
        entity_type="user",
        entity_id=user.id,
        request_id=request.state.request_id,
    )
    await db.commit()
    response.set_cookie(
        settings.session_cookie_name,
        token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        secure=settings.app_env == "production",
        samesite="lax",
        path="/",
    )
    return LoginResponse(
        user=UserResponse.model_validate(user, from_attributes=True),
        expires_at=expires_at,
    )


@router.post("/logout", status_code=204)
async def logout(
    request: Request,
    response: Response,
    db: DatabaseSession,
    user: CurrentUser,
) -> None:
    settings = get_settings()
    token = request.cookies.get(settings.session_cookie_name)
    if token:
        await revoke_session(db, token)
    await write_audit(
        db,
        actor_id=user.id,
        action="auth.logout",
        entity_type="user",
        entity_id=user.id,
        request_id=request.state.request_id,
    )
    await db.commit()
    response.delete_cookie(settings.session_cookie_name, path="/")


@router.get("/me", response_model=UserResponse)
async def me(user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(user, from_attributes=True)

