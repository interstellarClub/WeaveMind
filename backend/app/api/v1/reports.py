from fastapi import APIRouter, HTTPException, Query, Response
from fastapi.responses import FileResponse

from app.api.deps import CurrentUser, DatabaseSession
from app.schemas.report import ReportDetail, ReportResponse
from app.services.report_service import ReportService, verify_report_download_token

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
    format: str = Query(default="markdown", pattern="^(markdown|pdf)$"),
) -> Response:
    service = ReportService(db, user)
    if format == "pdf":
        return Response(
            content=await service.pdf_bytes(report_id),
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{report_id}.pdf"',
                "Cache-Control": "private, no-store",
            },
        )
    path = await service.file_path(report_id)
    return FileResponse(
        path,
        media_type="text/markdown; charset=utf-8",
        filename=f"{report_id}.md",
    )


@router.get("/{report_id}/download-public")
async def download_report_public(
    report_id: str,
    expires_at: int,
    token: str,
    db: DatabaseSession,
    format: str = Query(default="markdown", pattern="^(markdown|pdf)$"),
) -> Response:
    if not verify_report_download_token(report_id, expires_at, token):
        raise HTTPException(status_code=403, detail="报告下载链接无效或已过期")
    service = ReportService(db, user=None)
    if format == "pdf":
        return Response(
            content=await service.public_pdf_bytes(report_id),
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{report_id}.pdf"',
                "Cache-Control": "private, no-store",
            },
        )
    path = await service.public_file_path(report_id)
    return FileResponse(
        path,
        media_type="text/markdown; charset=utf-8",
        filename=f"{report_id}.md",
    )
