from fastapi import APIRouter
from fastapi.responses import FileResponse

from app.api.deps import CurrentUser, DatabaseSession
from app.schemas.report import ReportDetail, ReportResponse
from app.services.report_service import ReportService

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("", response_model=list[ReportResponse])
async def list_reports(db: DatabaseSession, user: CurrentUser) -> list[ReportResponse]:
    return await ReportService(db, user).list()


@router.get("/{report_id}", response_model=ReportDetail)
async def get_report(
    report_id: str,
    db: DatabaseSession,
    user: CurrentUser,
) -> ReportDetail:
    return await ReportService(db, user).get(report_id)


@router.get("/{report_id}/download")
async def download_report(
    report_id: str,
    db: DatabaseSession,
    user: CurrentUser,
) -> FileResponse:
    service = ReportService(db, user)
    path = await service.file_path(report_id)
    return FileResponse(
        path,
        media_type="text/markdown; charset=utf-8",
        filename=f"{report_id}.md",
    )
