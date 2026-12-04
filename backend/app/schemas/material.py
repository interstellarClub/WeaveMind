from datetime import datetime

from pydantic import BaseModel


class MaterialReference(BaseModel):
    material_id: str
    object_id: str
    url: str
    filename: str
    mime_type: str
    media_type: str
    size: int


class MaterialAssetResponse(MaterialReference):
    source_id: str
    created_at: datetime
    updated_at: datetime
