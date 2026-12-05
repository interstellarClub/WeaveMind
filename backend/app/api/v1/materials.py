from urllib.parse import quote

from fastapi import APIRouter, Query, Response

from app.api.deps import CurrentUser, DatabaseSession
from app.core.config import get_settings
from app.core.errors import AppError
from app.schemas.material import MaterialAssetResponse
from app.services.material_service import MaterialService
from app.services.object_store import ObjectStore

router = APIRouter(prefix="/materials", tags=["materials"])


def _service(db: DatabaseSession, user: CurrentUser) -> MaterialService:
    return MaterialService(db, user, ObjectStore(get_settings().object_store_path))


@router.get("", response_model=list[MaterialAssetResponse])
async def list_materials(
    db: DatabaseSession,
    user: CurrentUser,
    limit: int = Query(default=100, ge=1, le=300),
) -> list[MaterialAssetResponse]:
    return await _service(db, user).list_assets(limit)


@router.get("/{material_id}", response_model=MaterialAssetResponse)
async def get_material(
    material_id: str,
    db: DatabaseSession,
    user: CurrentUser,
) -> MaterialAssetResponse:
    return await _service(db, user).get_asset(material_id)


@router.get("/{material_id}/download")
async def download_material(
    material_id: str,
    db: DatabaseSession,
    user: CurrentUser,
) -> Response:
    service = _service(db, user)
    asset = await service.get_asset_record(material_id)
    if asset.quarantined:
        raise AppError(
            423,
            "material_quarantined",
            "素材因安全扫描未通过而被隔离",
            {"reason": asset.scan_reason},
        )
    if not service.objects.exists(asset.object_id):
        return Response(status_code=404)
    return Response(
        content=service.objects.read_bytes(asset.object_id),
        media_type=asset.mime_type,
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{quote(asset.filename)}",
            "Cache-Control": "private, max-age=300",
        },
    )
