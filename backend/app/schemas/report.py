from datetime import datetime

from pydantic import BaseModel


class CitationResponse(BaseModel):
    id: str
    source_id: str | None
    citation_key: str
    quote_ref: str | None
    locator: str | None
    citation_type: str


class ReportResponse(BaseModel):
    id: str
    task_id: str
    title: str
    format: str
    status: str
    created_at: datetime


class ReportDetail(ReportResponse):
    content: str
    citations: list[CitationResponse]
