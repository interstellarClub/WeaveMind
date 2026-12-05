from datetime import datetime

from pydantic import BaseModel


class MaterialReference(BaseModel):
    material_id: str
    object_id: str
    url: str
    filename: str
    mime_type: str
    detected_mime: str = "application/octet-stream"
    media_type: str
    size: int
    scan_status: str = "clean"
    scan_reason: str | None = None
    quarantined: bool = False


class MaterialAssetResponse(MaterialReference):
    source_id: str
    created_at: datetime
    updated_at: datetime
