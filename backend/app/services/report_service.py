import hashlib
import hmac
import shutil
import subprocess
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
from app.services.citation_service import VerifiedCitation, verify_external_citations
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
    source_records: list[SourceRecord] | None = None,
    external_citations: list[VerifiedCitation] | None = None,
) -> str:
    synthesis = outputs.get("synthesizer", {})
    critic = outputs.get("critic", {})
    novelty = outputs.get("novelty", {})
    feasibility = outputs.get("feasibility", {})
    sources = source_records or []
    external = external_citations or []
    lines = [
        f"# {center.title} · 创新工作流报告",
        "",
        f"- 任务：`{job.id}`",
        f"- 工作流：`{job.type}`",
        f"- 中心节点：`{center.node_id}`",
        f"- 证据来源：{', '.join(center.source_ids) if center.source_ids else '用户手动节点'}",
        f"- 证据快照：`{evidence_snapshot_id or '未生成'}`",
        "",
        "## 1. 研究问题与边界",
        "",
        job.payload_json.get("input_text") or f"围绕“{center.title}”继续探索。",
        "",
        f"- 中心节点：{center.title}",
        f"- 工作流：{job.type}",
        "- 研究边界：仅使用当前图谱证据和已核验来源；未核验内容明确标记。",
        "",
        "## 2. 用户已有相关灵感与节点索引",
        "",
        center.content,
        "",
        f"- `{center.node_id}` · {center.title} · v{center.version}",
        "",
        "## 3. 关键概念与已有证据",
        "",
        f"- 标签：{', '.join(center.entity_tags) or '无'}",
        f"- 隐私等级：{center.privacy_level}",
        f"- 来源数量：{len(sources)}",
        "",
    ]
    for source in sources:
        excerpt = source.raw_text.strip().replace("\n", " ")[:280]
        lines.append(f"- `{source.id}`（{source.channel}）：{excerpt or '无文本内容'}")
    lines.extend(
        [
            "",
            "## 4. 外部资料与引用",
            "",
            *(
                [
                    f"- [{item.title}]({item.url}) · HTTP {item.status_code} · "
                    f"SHA-256 `{item.content_hash[:12]}…`"
                    for item in external
                ]
                or ["- 本次未配置经核验的外部资料来源，不使用模型生成引用。"]
            ),
            "",
            "## 5. 不同观点、矛盾与争议",
            "",
            *(
                [f"- {risk}" for risk in critic.get("risks", [])]
                or ["- 暂无结构化争议记录。"]
            ),
            "",
            "## 6. 研究分析与推理摘要",
            "",
            str(synthesis.get("summary", "暂无综合分析。")),
            "",
            f"- 新颖度评估：{novelty.get('novelty_score', '未评估')}",
            f"- 重复风险：{novelty.get('duplicate_risk', '未评估')}",
            "",
            "## 7. 可行的创新方向",
            "",
        ]
    )
    for index, node in enumerate(candidate_nodes, start=1):
        lines.extend(
            [
                f"### {index}. {node.title}",
                "",
                node.content,
                "",
                f"- 节点：`{node.node_id}`",
                f"- 类型：{node.type}",
                f"- 质量分：{node.quality_score:.2f}",
                "",
            ]
        )
    if not candidate_nodes:
        lines.extend(["本次没有候选通过自动准入。", ""])
    lines.extend(
        [
            "## 8. 局限性、风险和待验证假设",
            "",
            *(
                [f"- {risk}" for risk in feasibility.get("risks", [])]
                or ["- 当前结论依赖有限内部证据，仍需真实样本验证。"]
            ),
            "",
            "## 9. 最小可验证下一步",
            "",
            str(
                synthesis.get(
                    "next_action",
                    critic.get("test", "选择一个最小样本完成验证。"),
                )
            ),
            "",
            "## 10. 引用列表与证据快照",
            "",
            f"- 证据快照：`{evidence_snapshot_id or '未生成'}`",
            *[
                f"- `{source.id}`：{source.channel} 来源，SHA-256 `{source.payload_hash[:12]}…`"
                for source in sources
            ],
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
    source_records = []
    if center.source_ids:
        source_records = list(
            (
                await session.scalars(
                    select(SourceRecord).where(
                        SourceRecord.id.in_(center.source_ids)
                    )
                )
            ).all()
        )
    external_citations = await verify_external_citations(
        list(outputs.get("citation_verifier", {}).get("verified_citations", []))
    )
    markdown = build_markdown_report(
        job=job,
        center=center,
        outputs=outputs,
        candidate_nodes=candidate_nodes,
        evidence_snapshot_id=evidence_snapshot_id,
        source_records=source_records,
        external_citations=external_citations,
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
    for index, source in enumerate(source_records, start=1):
        session.add(
            ReportCitation(
                report_id=report.id,
                source_id=source.id,
                citation_key=f"{report.id}:{index}",
                quote_ref=source.raw_text[:1000],
                locator=f"中心节点 {center.node_id}",
                citation_type="internal",
            )
        )
    for index, citation in enumerate(external_citations, start=1):
        session.add(
            ReportCitation(
                report_id=report.id,
                source_id=None,
                citation_key=f"{report.id}:external:{index}",
                quote_ref=citation.title,
                locator=citation.url,
                citation_type="external",
                metadata_json={
                    "status_code": citation.status_code,
                    "content_hash": citation.content_hash,
                },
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

    async def pdf_bytes(self, report_id: str) -> bytes:
        path = await self.file_path(report_id)
        return _render_report_pdf(path.read_text(encoding="utf-8"))

    async def public_pdf_bytes(self, report_id: str) -> bytes:
        path = await self.public_file_path(report_id)
        return _render_report_pdf(path.read_text(encoding="utf-8"))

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


def _render_report_pdf(markdown_text: str) -> bytes:
    pandoc = shutil.which("pandoc")
    xelatex = shutil.which("xelatex")
    if not pandoc or not xelatex:
        raise AppError(
            503,
            "pdf_renderer_unavailable",
            "当前电脑未安装 Pandoc 或 XeLaTeX，无法生成 PDF",
        )
    result = subprocess.run(
        [
            pandoc,
            "-f",
            "markdown",
            "-t",
            "pdf",
            "--pdf-engine=xelatex",
            "-V",
            "CJKmainfont=Hiragino Sans GB",
        ],
        input=markdown_text.encode("utf-8"),
        capture_output=True,
        timeout=60,
        check=False,
    )
    if result.returncode != 0 or not result.stdout.startswith(b"%PDF"):
        raise AppError(500, "pdf_render_failed", "PDF 渲染失败")
    return result.stdout
