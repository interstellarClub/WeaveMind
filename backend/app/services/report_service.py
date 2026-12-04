import hashlib
import hmac
import time
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.repositories.sql.models import Job, Report, ReportCitation, SourceRecord, User
from app.schemas.graph import NodeResponse
from app.schemas.report import CitationResponse, ReportDetail, ReportResponse
from app.services.object_store import ObjectStore


def report_download_token(report_id: str, expires_at: int) -> str:
    secret = get_settings().session_secret.encode("utf-8")
    payload = f"{report_id}:{expires_at}".encode()
    return hmac.new(secret, payload, hashlib.sha256).hexdigest()


def verify_report_download_token(report_id: str, expires_at: int, token: str) -> bool:
    return expires_at >= int(time.time()) and hmac.compare_digest(
        report_download_token(report_id, expires_at),
        token,
    )


def build_markdown_report(
    *,
    job: Job,
    center: NodeResponse,
    outputs: dict[str, Any],
    candidate_nodes: list[NodeResponse],
    evidence_snapshot_id: str | None = None,
) -> str:
    synthesis = outputs.get("synthesizer", {})
    critic = outputs.get("critic", {})
    lines = [
        f"# {center.title} · 创新工作流报告",
        "",
        f"- 任务：`{job.id}`",
        f"- 工作流：`{job.type}`",
        f"- 中心节点：`{center.node_id}`",
        f"- 证据来源：{', '.join(center.source_ids) if center.source_ids else '用户手动节点'}",
        f"- 证据快照：`{evidence_snapshot_id or '未生成'}`",
        "",
        "## 研究问题",
        "",
        job.payload_json.get("input_text") or f"围绕“{center.title}”继续探索。",
        "",
        "## 已有知识",
        "",
        center.content,
        "",
        "## 自动准入方向",
        "",
    ]
    for index, node in enumerate(candidate_nodes, start=1):
        lines.extend(
            [
                f"### {index}. {node.title}",
                "",
                node.content,
                "",
                f"- 节点：`{node.node_id}`",
                f"- 类型：{node.type}",
                "",
            ]
        )
    lines.extend(
        [
            "## 风险与反例",
            "",
            *[f"- {risk}" for risk in critic.get("risks", [])],
            "",
            "## 最小可验证下一步",
            "",
            str(
                synthesis.get(
                    "next_action",
                    critic.get("test", "选择一个最小样本完成验证。"),
                )
            ),
            "",
            "## 证据与引用",
            "",
            *[f"- `{source_id}`：中心节点引用的来源记录" for source_id in center.source_ids],
            "",
        "> 本报告由 WeaveMind 工作流生成。节点和关系已通过自动质量门控，可随时人工修正或归档。",
        ]
    )
    return "\n".join(lines)


async def create_workflow_report(
    session: AsyncSession,
    *,
    job: Job,
    center: NodeResponse,
    outputs: dict[str, Any],
    candidate_nodes: list[NodeResponse],
    evidence_snapshot_id: str | None = None,
) -> Report:
    settings = get_settings()
    markdown = build_markdown_report(
        job=job,
        center=center,
        outputs=outputs,
        candidate_nodes=candidate_nodes,
        evidence_snapshot_id=evidence_snapshot_id,
    )
    object_id = ObjectStore(settings.report_store_path).put_bytes(markdown.encode("utf-8"))
    report = Report(
        task_id=job.id,
        title=f"{center.title} · {job.type} 报告",
        format="markdown",
        object_ref=object_id,
        status="ready",
    )
    session.add(report)
    await session.flush()
    verified_source_ids: list[str] = []
    if center.source_ids:
        verified_source_ids = list(
            (
                await session.scalars(
                    select(SourceRecord.id).where(
                        SourceRecord.id.in_(center.source_ids)
                    )
                )
            ).all()
        )
    for index, source_id in enumerate(verified_source_ids, start=1):
        session.add(
            ReportCitation(
                report_id=report.id,
                source_id=source_id,
                citation_key=f"{report.id}:{index}",
                quote_ref=source_id,
                locator=f"中心节点 {center.node_id}",
                citation_type="internal",
            )
        )
    await session.commit()
    return report


class ReportService:
    def __init__(self, db: AsyncSession, user: User | None) -> None:
        self.db = db
        self.user = user
        self.objects = ObjectStore(get_settings().report_store_path)

    async def list(self) -> list[ReportResponse]:
        rows = (
            await self.db.scalars(
                select(Report)
                .join(Job, Job.id == Report.task_id)
                .where(Job.user_id == self.user.id)
                .order_by(Report.created_at.desc())
            )
        ).all()
        return [self._summary(report) for report in rows]

    async def get(self, report_id: str) -> ReportDetail:
        report = await self._owned(report_id)
        content = self.objects.read_bytes(report.object_ref).decode("utf-8")
        citations = (
            await self.db.scalars(
                select(ReportCitation)
                .where(ReportCitation.report_id == report.id)
                .order_by(ReportCitation.citation_key)
            )
        ).all()
        return ReportDetail(
            **self._summary(report).model_dump(),
            content=content,
            citations=[
                CitationResponse(
                    id=citation.id,
                    source_id=citation.source_id,
                    citation_key=citation.citation_key,
                    quote_ref=citation.quote_ref,
                    locator=citation.locator,
                    citation_type=citation.citation_type,
                )
                for citation in citations
            ],
        )

    async def file_path(self, report_id: str) -> Path:
        report = await self._owned(report_id)
        return self.objects.path_for(report.object_ref)

    async def public_file_path(self, report_id: str) -> Path:
        report = await self.db.scalar(select(Report).where(Report.id == report_id))
        if report is None:
            raise AppError(404, "report_not_found", "报告不存在")
        return self.objects.path_for(report.object_ref)

    async def _owned(self, report_id: str) -> Report:
        if self.user is None:
            raise AppError(401, "not_authenticated", "需要登录后访问报告")
        report = await self.db.scalar(
            select(Report)
            .join(Job, Job.id == Report.task_id)
            .where(Report.id == report_id, Job.user_id == self.user.id)
        )
        if report is None:
            raise AppError(404, "report_not_found", "报告不存在")
        return report

    @staticmethod
    def _summary(report: Report) -> ReportResponse:
        return ReportResponse(
            id=report.id,
            task_id=report.task_id,
            title=report.title,
            format=report.format,
            status=report.status,
            created_at=report.created_at,
        )
