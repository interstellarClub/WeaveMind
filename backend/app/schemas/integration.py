from datetime import datetime

from pydantic import BaseModel


class PairingCodeResponse(BaseModel):
    code: str
    expires_at: datetime


class QQStatusResponse(BaseModel):
    bound: bool
    accounts: list[dict[str, str]]
