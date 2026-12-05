from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.ids import new_id
from app.repositories.sql.models import MaterialAsset, NodeMaterial, SourceRecord, User
from app.schemas.material import MaterialAssetResponse, MaterialReference
from app.services.object_store import ObjectStore


def classify_media(mime_type: str, filename: str) -> str:
    normalized_mime = mime_type.casefold()
    suffix = Path(filename).suffix.casefold()
    if normalized_mime.startswith("image/"):
        return "image"
    if normalized_mime.startswith("audio/"):
        return "audio"
    if normalized_mime.startswith("video/"):
        return "video"
    if (
        normalized_mime in {
            "application/pdf",
            "application/json",
            "application/msword",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        }
        or suffix in {".pdf", ".doc", ".docx", ".txt", ".md", ".csv", ".json"}
    ):
        return "document"
    return "file"


def material_url(material_id: str) -> str:
    return f"/api/v1/materials/{material_id}/download"


class MaterialService:
    def __init__(self, db: AsyncSession, user: User, object_store: ObjectStore) -> None:
        self.db = db
        self.user = user
        self.objects = object_store

    async def ensure_source_materials(
        self,
        source: SourceRecord,
        refs: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        enriched: list[dict[str, Any]] = []
        for original in refs:
            object_id = str(original.get("object_id") or "")
            if not object_id or not self.objects.exists(object_id):
                enriched.append(dict(original))
                continue

            asset = await self.db.scalar(
                select(MaterialAsset).where(
                    MaterialAsset.user_id == self.user.id,
                    MaterialAsset.source_id == source.id,
                    MaterialAsset.object_id == object_id,
                )
            )
            filename = str(original.get("filename") or f"material-{object_id[:8]}")
            mime_type = str(original.get("mime_type") or "application/octet-stream")
            detected_mime = str(
                original.get("detected_mime") or "application/octet-stream"
            )
            size = int(original.get("size") or self.objects.path_for(object_id).stat().st_size)
            media_type = str(
                original.get("media_type") or classify_media(mime_type, filename)
            )
            if asset is None:
                material_id = new_id("mat")
                asset = MaterialAsset(
                    id=material_id,
                    user_id=self.user.id,
                    source_id=source.id,
                    object_id=object_id,
                    filename=filename,
                    mime_type=mime_type,
                    detected_mime=detected_mime,
                    media_type=media_type,
                    size=size,
                    url=material_url(material_id),
                    scan_status=str(original.get("scan_status") or "clean"),
                    scan_reason=original.get("scan_reason"),
                    quarantined=bool(original.get("quarantined") or False),
                )
                self.db.add(asset)
            else:
                asset.filename = filename
                asset.mime_type = mime_type
                asset.detected_mime = detected_mime
                asset.media_type = media_type
                asset.size = size
                asset.url = material_url(asset.id)
                asset.scan_status = str(original.get("scan_status") or "clean")
                asset.scan_reason = original.get("scan_reason")
                asset.quarantined = bool(original.get("quarantined") or False)
            enriched.append(self._reference(asset).model_dump(mode="json"))
        await self.db.flush()
        return enriched

    async def link_source_to_node(self, source_id: str, node_id: str) -> None:
        assets = (
            await self.db.scalars(
                select(MaterialAsset).where(
                    MaterialAsset.user_id == self.user.id,
                    MaterialAsset.source_id == source_id,
                )
            )
        ).all()
        await self.link_materials_to_node(
            node_id=node_id,
            material_ids=[asset.id for asset in assets],
        )

    async def link_materials_to_node(
        self,
        *,
        node_id: str,
        material_ids: list[str],
    ) -> None:
        await self.validate_material_ids(material_ids)
        unique_ids = list(dict.fromkeys(material_ids))
        if not unique_ids:
            return
        linked_ids = set(
            (
                await self.db.scalars(
                    select(NodeMaterial.material_id).where(
                        NodeMaterial.user_id == self.user.id,
                        NodeMaterial.node_id == node_id,
                        NodeMaterial.material_id.in_(unique_ids),
                    )
                )
            ).all()
        )
        for material_id in unique_ids:
            if material_id in linked_ids:
                continue
            self.db.add(
                NodeMaterial(
                    id=new_id("nmat"),
                    user_id=self.user.id,
                    node_id=node_id,
                    material_id=material_id,
                )
            )
        await self.db.flush()

    async def validate_material_ids(self, material_ids: list[str]) -> None:
        unique_ids = list(dict.fromkeys(material_ids))
        if not unique_ids:
            return
        assets = (
            await self.db.scalars(
                select(MaterialAsset).where(
                    MaterialAsset.user_id == self.user.id,
                    MaterialAsset.id.in_(unique_ids),
                )
            )
        ).all()
        found_ids = {asset.id for asset in assets}
        missing_ids = [material_id for material_id in unique_ids if material_id not in found_ids]
        if missing_ids:
            raise AppError(
                404,
                "material_not_found",
                "部分素材不存在",
                {"material_ids": missing_ids},
            )

    async def for_node(self, node_id: str) -> list[MaterialReference]:
        assets = (
            await self.db.scalars(
                select(MaterialAsset)
                .join(NodeMaterial, NodeMaterial.material_id == MaterialAsset.id)
                .where(
                    NodeMaterial.user_id == self.user.id,
                    NodeMaterial.node_id == node_id,
                    MaterialAsset.user_id == self.user.id,
                )
                .order_by(MaterialAsset.created_at)
            )
        ).all()
        return [self._reference(asset) for asset in assets]

    async def list_assets(self, limit: int = 100) -> list[MaterialAssetResponse]:
        assets = (
            await self.db.scalars(
                select(MaterialAsset)
                .where(MaterialAsset.user_id == self.user.id)
                .order_by(MaterialAsset.created_at.desc())
                .limit(min(max(limit, 1), 300))
            )
        ).all()
        return [self._response(asset) for asset in assets]

    async def get_asset(self, material_id: str) -> MaterialAssetResponse:
        asset = await self.db.scalar(
            select(MaterialAsset).where(
                MaterialAsset.id == material_id,
                MaterialAsset.user_id == self.user.id,
            )
        )
        if asset is None:
            raise AppError(404, "material_not_found", "素材不存在")
        return self._response(asset)

    async def get_asset_record(self, material_id: str) -> MaterialAsset:
        asset = await self.db.scalar(
            select(MaterialAsset).where(
                MaterialAsset.id == material_id,
                MaterialAsset.user_id == self.user.id,
            )
        )
        if asset is None:
            raise AppError(404, "material_not_found", "素材不存在")
        return asset

    @staticmethod
    def _reference(asset: MaterialAsset) -> MaterialReference:
        return MaterialReference(
            material_id=asset.id,
            object_id=asset.object_id,
            url=asset.url,
            filename=asset.filename,
            mime_type=asset.mime_type,
            detected_mime=asset.detected_mime,
            media_type=asset.media_type,
            size=asset.size,
            scan_status=asset.scan_status,
            scan_reason=asset.scan_reason,
            quarantined=asset.quarantined,
        )

    @classmethod
    def _response(cls, asset: MaterialAsset) -> MaterialAssetResponse:
        return MaterialAssetResponse(
            **cls._reference(asset).model_dump(),
            source_id=asset.source_id,
            created_at=asset.created_at,
            updated_at=asset.updated_at,
        )
