import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import httpx
from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.errors import AppError
from app.domain.nodes import NodeStatus
from app.domain.privacy import PrivacyLevel
from app.repositories.ladybug.database import GraphStore
from app.repositories.sql.models import (
    IngestionRun,
    Job,
    OutboxMessage,
    SourceRecord,
    User,
)
from app.repositories.sql.session import SessionLocal
from app.schemas.graph import NodeCreate
from app.schemas.source import SourceResponse
from app.services.autonomy_service import AutonomyService
from app.services.embedding_service import tokenize
from app.services.graph_service import GraphService
from app.services.material_service import MaterialService
from app.services.media_security_service import validate_media
from app.services.multimodal_service import MultimodalService
from app.services.object_store import ObjectStore
from app.services.text_extraction_service import extract_text
from app.services.topic_service import TopicService

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_MEDIA_ASSET_BYTES = 200 * 1024 * 1024
CONCEPT_TERMS = (
    "知识管理",
    "知识图谱",
    "灵感",
    "观点",
    "矛盾",
    "冲突",
    "证据",
    "关系",
    "创新",
    "研究",
    "方案",
    "行动",
    "隐私",
    "模型",
    "多智能体",
    "可穿戴设备",
    "无障碍",
)


def payload_hash(payload: Any) -> str:
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _title_from_text(text: str) -> str:
    first_line = next((line.strip() for line in text.splitlines() if line.strip()), "未命名灵感")
    return first_line[:80]


def _summary_from_text(text: str) -> str:
    normalized = re.sub(r"\s+", " ", text).strip()
    return normalized[:280]


def _tags_from_text(text: str) -> list[str]:
    explicit = [term for term in CONCEPT_TERMS if term in text]
    if len(explicit) >= 2:
        return list(dict.fromkeys(explicit))[:8]
    counts: dict[str, int] = {}
    for token in tokenize(text):
        if len(token) >= 2:
            counts[token] = counts.get(token, 0) + 1
    ranked = [token for token, _count in sorted(counts.items(), key=lambda item: -item[1])[:8]]
    return list(dict.fromkeys([*explicit, *ranked]))[:8]


class SourceService:
    def __init__(
        self,
        db: AsyncSession,
        user: User,
        *,
        request_id: str | None = None,
    ) -> None:
        self.db = db
        self.user = user
        self.request_id = request_id
        self.settings = get_settings()
        self.objects = ObjectStore(self.settings.object_store_path)

    async def create_text(
        self,
        *,
        text: str,
        privacy_level: PrivacyLevel,
        metadata: dict[str, Any],
        idempotency_key: str | None = None,
    ) -> SourceResponse:
        normalized_text = text.strip()
        digest = payload_hash(
            {
                "channel": "web",
                "text": normalized_text,
                "privacy_level": privacy_level.value,
                "metadata": metadata,
            }
        )
        source = await self._get_or_create_source(
            channel="web",
            digest=digest,
            raw_text=normalized_text,
            metadata={**metadata, "privacy_level": privacy_level.value},
            idempotency_key=idempotency_key,
        )
        await self.db.commit()
        return await self._response(source, include_run=True)

    async def create_upload(
        self,
        *,
        file: UploadFile,
        privacy_level: PrivacyLevel,
        note: str = "",
        idempotency_key: str | None = None,
    ) -> SourceResponse:
        content = await self._read_limited(file)
        object_id = self.objects.put_bytes(content)
        filename = Path(file.filename or "attachment").name
        mime_type = file.content_type or "application/octet-stream"
        validation = validate_media(
            content,
            declared_mime=mime_type,
            filename=filename,
        )
        media_ref = {
            "object_id": object_id,
            "filename": filename,
            "mime_type": mime_type,
            "detected_mime": validation.detected_mime,
            "scan_status": "quarantined" if validation.quarantined else "clean",
            "scan_reason": validation.reason,
            "quarantined": validation.quarantined,
            "size": len(content),
        }
        extraction = (
            extract_text(content, mime_type=mime_type, filename=filename)
            if validation.safe
            else None
        )
        raw_text = extraction.text if extraction is not None else ""
        if note:
            raw_text = f"{note}\n\n{raw_text}".strip()
        source_digest = payload_hash(
            {
                "channel": "web-upload",
                "object_id": object_id,
                "note": note,
                "privacy_level": privacy_level.value,
            }
        )
        source = await self._get_or_create_source(
            channel="web-upload",
            digest=source_digest,
            raw_text=raw_text,
            metadata={
                "privacy_level": privacy_level.value,
                "text_extraction": extraction.method if extraction is not None else None,
                "media_scan_status": media_ref["scan_status"],
                "media_scan_reason": media_ref["scan_reason"],
            },
            media_refs=[media_ref],
            idempotency_key=idempotency_key,
        )
        source.media_refs = await MaterialService(
            self.db,
            self.user,
            self.objects,
        ).ensure_source_materials(source, source.media_refs)
        await self.db.commit()
        await self.db.refresh(source)
        return await self._response(source, include_run=True)

    async def get(self, source_id: str) -> SourceResponse:
        source = await self.db.scalar(
            select(SourceRecord).where(
                SourceRecord.id == source_id,
                SourceRecord.user_id == self.user.id,
            )
        )
        if source is None:
            raise AppError(404, "source_not_found", "来源不存在")
        return await self._response(source)

    async def list_sources(self, limit: int = 50) -> list[SourceResponse]:
        rows = (
            await self.db.scalars(
                select(SourceRecord)
                .where(SourceRecord.user_id == self.user.id)
                .order_by(SourceRecord.created_at.desc())
                .limit(min(max(limit, 1), 200))
            )
        ).all()
        return [await self._response(source) for source in rows]

    async def reprocess(self, source_id: str) -> SourceResponse:
        source = await self.db.scalar(
            select(SourceRecord).where(
                SourceRecord.id == source_id,
                SourceRecord.user_id == self.user.id,
            )
        )
        if source is None:
            raise AppError(404, "source_not_found", "来源不存在")
        self.db.add(IngestionRun(source_id=source.id, status="queued"))
        await self.db.commit()
        return await self._response(source)

    async def _get_or_create_source(
        self,
        *,
        channel: str,
        digest: str,
        raw_text: str,
        metadata: dict[str, Any],
        media_refs: list[dict[str, Any]] | None = None,
        idempotency_key: str | None = None,
    ) -> SourceRecord:
        if idempotency_key:
            existing = await self.db.scalar(
                select(SourceRecord).where(
                    SourceRecord.user_id == self.user.id,
                    SourceRecord.channel == channel,
                    SourceRecord.idempotency_key == idempotency_key,
                )
            )
            if existing is not None:
                return existing
        source = SourceRecord(
            user_id=self.user.id,
            channel=channel,
            idempotency_key=idempotency_key,
            payload_hash=digest,
            media_refs=media_refs or [],
            raw_text=raw_text,
            channel_metadata=metadata,
            received_at=datetime.now(UTC),
        )
        self.db.add(source)
        await self.db.flush()
        self.db.add(IngestionRun(source_id=source.id, status="queued"))
        await self.db.commit()
        await self.db.refresh(source)
        return source

    async def _response(self, source: SourceRecord, *, include_run: bool = True) -> SourceResponse:
        run = None
        if include_run:
            latest = await self.db.scalar(
                select(IngestionRun)
                .where(IngestionRun.source_id == source.id)
                .order_by(IngestionRun.created_at.desc())
                .limit(1)
            )
            if latest is not None:
                run = {
                    "id": latest.id,
                    "node_id": latest.node_id,
                    "status": latest.status,
                    "pipeline_version": latest.pipeline_version,
                    "error_code": latest.error_code,
                    "error_message": latest.error_message,
                    "created_at": latest.created_at,
                    "updated_at": latest.updated_at,
                }
        return SourceResponse(
            id=source.id,
            channel=source.channel,
            event_id=source.event_id,
            payload_hash=source.payload_hash,
            media_refs=source.media_refs,
            raw_text=source.raw_text,
            channel_metadata=source.channel_metadata,
            received_at=source.received_at,
            created_at=source.created_at,
            latest_run=run,
        )

    async def _read_limited(self, upload: UploadFile) -> bytes:
        chunks: list[bytes] = []
        total = 0
        while chunk := await upload.read(64 * 1024):
            total += len(chunk)
            if total > MAX_UPLOAD_BYTES:
                raise AppError(413, "file_too_large", "上传文件不能超过 20 MB")
            chunks.append(chunk)
        if total == 0:
            raise AppError(400, "empty_file", "上传文件为空")
        return b"".join(chunks)


async def process_pending_source(
    source_id: str,
    user_id: str,
    graph_store: GraphStore,
    session_factory: async_sessionmaker[AsyncSession] = SessionLocal,
) -> None:
    settings = get_settings()
    async with session_factory() as db:
        user = await db.scalar(select(User).where(User.id == user_id))
        source = await db.scalar(
            select(SourceRecord).where(
                SourceRecord.id == source_id,
                SourceRecord.user_id == user_id,
            )
        )
        if user is None or source is None:
            return
        run = await db.scalar(
            select(IngestionRun)
            .where(
                IngestionRun.source_id == source.id,
                IngestionRun.status.in_(["queued", "failed"]),
            )
            .order_by(IngestionRun.created_at.desc())
            .limit(1)
        )
        if run is None:
            return
        run.status = "running"
        await db.commit()
        try:
            source.media_refs = await _materialize_media_refs(source.media_refs)
            material_service = MaterialService(
                db,
                user,
                ObjectStore(settings.object_store_path),
            )
            source.media_refs = await material_service.ensure_source_materials(
                source,
                source.media_refs,
            )
            privacy = PrivacyLevel(source.channel_metadata.get("privacy_level", "L1"))
            if not source.raw_text.strip():
                extracted = await _extract_stored_text(
                    source,
                    privacy_level=privacy,
                )
                if extracted.text:
                    source.raw_text = extracted.text
                    source.channel_metadata = {
                        **source.channel_metadata,
                        "text_extraction": extracted.method,
                    }
            graph = GraphService(graph_store, db, user)
            if not source.raw_text.strip():
                run.status = "material_only"
                run.pipeline_version = "2.0"
                run.error_code = None
                run.error_message = None
                await db.commit()
                return
            node = await graph.create_node(
                NodeCreate(
                    type="Inspiration",
                    title=_title_from_text(source.raw_text),
                    content=source.raw_text,
                    content_summary=_summary_from_text(source.raw_text),
                    entity_tags=_tags_from_text(source.raw_text),
                    status=NodeStatus.ACTIVE,
                    privacy_level=privacy,
                    source_ids=[source.id],
                )
            )
            await material_service.link_source_to_node(source.id, node.node_id)
            node = await graph.get_node(node.node_id)
            await TopicService(graph).induce_for_node(node)
            await AutonomyService(db, user).activate_node(
                graph,
                node,
                queue_growth=True,
            )
            if source.channel == "qq":
                self_metadata = source.channel_metadata
                db.add(
                    OutboxMessage(
                        channel="qq",
                        recipient=self_metadata.get("sender_open_id", ""),
                        payload_json={
                            "type": "ingestion.completed",
                            "text": f"已整理为候选节点：{node.title}",
                            "node_id": node.node_id,
                        },
                        idempotency_key=f"qq-ingested-{source.id}",
                    )
                )
            run.status = "completed"
            run.pipeline_version = "2.0"
            run.node_id = node.node_id
            run.error_code = None
            run.error_message = None
            await db.commit()
        except Exception as error:
            await db.rollback()
            run = await db.scalar(
                select(IngestionRun)
                .where(IngestionRun.source_id == source.id)
                .order_by(IngestionRun.created_at.desc())
            )
            if run is not None:
                run.status = "failed"
                run.error_code = "ingestion_failed"
                run.error_message = str(error)[:1000]
                await db.commit()


async def enqueue_source_processing(
    db: AsyncSession,
    *,
    user_id: str,
    source_id: str,
    run_id: str,
) -> Job:
    key = f"source-ingest-{source_id}-{run_id}"
    existing = await db.scalar(select(Job).where(Job.idempotency_key == key))
    if existing is not None:
        return existing
    job = Job(
        user_id=user_id,
        type="source_ingest",
        status="queued",
        priority=100,
        payload_json={
            "source_id": source_id,
            "run_id": run_id,
        },
        idempotency_key=key,
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return job


async def _materialize_media_refs(
    media_refs: list[dict[str, Any]],
    *,
    allowed_root: Path | None = None,
) -> list[dict[str, Any]]:
    objects = ObjectStore(get_settings().object_store_path)
    media_roots = (
        [allowed_root.resolve()]
        if allowed_root is not None
        else [
            (Path.home() / ".openclaw" / "media").resolve(),
            (Path.home() / ".openclaw" / "workspace" / "media").resolve(),
        ]
    )
    materialized = []
    for original in media_refs:
        ref = dict(original)
        if ref.get("object_id"):
            materialized.append(ref)
            continue
        temporary_ref = _clean_media_reference(
            str(ref.get("temporary_ref") or "")
        )
        if not temporary_ref:
            materialized.append(ref)
            continue
        if temporary_ref.startswith(("http://", "https://")):
            try:
                content = await _download_media_reference(temporary_ref)
            except (httpx.HTTPError, ValueError):
                ref["asset_error"] = "remote_download_failed"
                materialized.append(ref)
                continue
            ref["object_id"] = objects.put_bytes(content)
            ref["filename"] = str(
                ref.get("filename")
                or Path(unquote(urlparse(temporary_ref).path)).name
                or "remote-material"
            )
            ref["filename"] = _prefer_path_filename(
                str(ref["filename"]),
                Path(unquote(urlparse(temporary_ref).path)).name,
            )
            ref["size"] = len(content)
            validation = validate_media(
                content,
                declared_mime=str(ref.get("mime_type") or "application/octet-stream"),
                filename=str(ref["filename"]),
            )
            ref.update(
                {
                    "detected_mime": validation.detected_mime,
                    "scan_status": "quarantined" if validation.quarantined else "clean",
                    "scan_reason": validation.reason,
                    "quarantined": validation.quarantined,
                }
            )
            materialized.append(ref)
            continue
        source_path = Path(temporary_ref).resolve()
        if (
            not any(source_path.is_relative_to(root) for root in media_roots)
            or not source_path.is_file()
        ):
            materialized.append(ref)
            continue
        if source_path.stat().st_size > MAX_MEDIA_ASSET_BYTES:
            ref["asset_error"] = "asset_too_large"
            materialized.append(ref)
            continue
        content = source_path.read_bytes()
        ref["object_id"] = objects.put_bytes(content)
        ref["filename"] = _prefer_path_filename(
            str(ref.get("filename") or source_path.name),
            source_path.name,
        )
        ref["size"] = len(content)
        validation = validate_media(
            content,
            declared_mime=str(ref.get("mime_type") or "application/octet-stream"),
            filename=str(ref["filename"]),
        )
        ref.update(
            {
                "detected_mime": validation.detected_mime,
                "scan_status": "quarantined" if validation.quarantined else "clean",
                "scan_reason": validation.reason,
                "quarantined": validation.quarantined,
            }
        )
        materialized.append(ref)
    return _dedupe_materialized_refs(materialized)


def _clean_media_reference(path: str) -> str:
    return re.sub(
        r"\s+\((?:image|audio|video|application|text)/[^)]+\)$",
        "",
        path.strip(),
        flags=re.IGNORECASE,
    )


def _prefer_path_filename(filename: str, path_filename: str) -> str:
    if (
        not Path(filename).suffix
        or filename.endswith((")", "]", "octet-stream"))
    ):
        return path_filename or filename
    return filename


def _dedupe_materialized_refs(
    refs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    passthrough: list[dict[str, Any]] = []
    for ref in refs:
        object_id = str(ref.get("object_id") or "")
        if not object_id:
            passthrough.append(ref)
            continue
        current = result.get(object_id)
        if current is None or _ref_quality(ref) > _ref_quality(current):
            result[object_id] = ref
    return [*result.values(), *passthrough]


def _ref_quality(ref: dict[str, Any]) -> tuple[int, int, int, int]:
    filename = str(ref.get("filename") or "")
    mime_type = str(ref.get("mime_type") or "")
    media_type = str(ref.get("media_type") or "")
    return (
        int(bool(Path(filename).suffix) and not filename.endswith((")", "]"))),
        int(media_type != "document"),
        int(mime_type != "application/octet-stream"),
        len(filename),
    )


async def _download_media_reference(url: str) -> bytes:
    chunks: list[bytes] = []
    total = 0
    async with (
        httpx.AsyncClient(timeout=60, follow_redirects=True) as client,
        client.stream("GET", url) as response,
    ):
        response.raise_for_status()
        async for chunk in response.aiter_bytes(64 * 1024):
            total += len(chunk)
            if total > MAX_MEDIA_ASSET_BYTES:
                raise ValueError("remote media exceeds size limit")
            chunks.append(chunk)
    if not chunks:
        raise ValueError("remote media is empty")
    return b"".join(chunks)


async def _extract_stored_text(
    source: SourceRecord,
    *,
    privacy_level: PrivacyLevel,
):
    objects = ObjectStore(get_settings().object_store_path)
    multimodal = MultimodalService(get_settings())
    for ref in source.media_refs:
        if ref.get("quarantined"):
            continue
        object_id = str(ref.get("object_id") or "")
        if not object_id or not objects.exists(object_id):
            continue
        extracted = extract_text(
            objects.read_bytes(object_id),
            mime_type=str(ref.get("mime_type") or "application/octet-stream"),
            filename=str(ref.get("filename") or "material"),
        )
        if extracted.text:
            return extracted
        multimodal_text = await multimodal.extract_text(
            objects.read_bytes(object_id),
            mime_type=str(ref.get("mime_type") or "application/octet-stream"),
            filename=str(ref.get("filename") or "material"),
            privacy_level=privacy_level,
        )
        if multimodal_text:
            from app.services.text_extraction_service import TextExtraction

            return TextExtraction(text=multimodal_text, method="multimodal")
    return extract_text(b"", mime_type="application/octet-stream", filename="")
