from fastapi import APIRouter

from app.api.deps import CurrentUser, DatabaseSession
from app.schemas.integration import PairingCodeResponse, QQStatusResponse
from app.services.integration_service import IntegrationService

router = APIRouter(prefix="/integrations", tags=["integrations"])


@router.get("/qq/status", response_model=QQStatusResponse)
async def qq_status(db: DatabaseSession, user: CurrentUser) -> QQStatusResponse:
    return await IntegrationService(db).status(user)


@router.post("/qq/pairing-code", response_model=PairingCodeResponse, status_code=201)
async def pairing_code(
    db: DatabaseSession,
    user: CurrentUser,
) -> PairingCodeResponse:
    return await IntegrationService(db).create_pairing_code(user)


@router.delete("/qq/{binding_id}", status_code=204)
async def revoke_binding(
    binding_id: str,
    db: DatabaseSession,
    user: CurrentUser,
) -> None:
    await IntegrationService(db).revoke_binding(user, binding_id)
