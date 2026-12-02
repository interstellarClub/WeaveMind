from datetime import datetime
from typing import Any

from pydantic import BaseModel


class EventResponse(BaseModel):
    event_id: str
    sequence: int
    type: str
    task_id: str | None = None
    timestamp: datetime
    payload: dict[str, Any]
