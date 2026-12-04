import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.providers import build_chat_model
from app.core.config import get_settings
from app.core.errors import AppError
from app.domain.nodes import NodeStatus
from app.domain.privacy import PrivacyLevel
from app.domain.relations import RelationStatus, RelationType
from app.repositories.ladybug.database import GraphStore
from app.repositories.sql.models import (
    IngestionRun,
    OutboxMessage,
    SourceRecord,
    User,
)
from app.repositories.sql.session import SessionLocal
from app.schemas.graph import NodeCreate, NodeResponse, RelationCreate
from app.schemas.source import SourceResponse
from app.services.embedding_service import tokenize
from app.services.graph_service import GraphService
from app.services.object_store import ObjectStore
from app.services.relation_scorer import relation_passes, score_relation
from app.services.retrieval_service import LocalRetrievalService
from app.services.topic_service import TopicService

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
TEXT_MIME_TYPES = {"text/plain", "text/markdown", "application/json"}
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
        media_ref = {
            "object_id": object_id,
            "filename": filename,
            "mime_type": mime_type,
            "size": len(content),
        }
        raw_text = ""
        if mime_type in TEXT_MIME_TYPES:
            raw_text = content.decode("utf-8", errors="replace")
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
            metadata={"privacy_level": privacy_level.value},
            media_refs=[media_ref],
            idempotency_key=idempotency_key,
        )
        await self.db.commit()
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
            if not source.raw_text.strip():
                run.status = "awaiting_processor"
                run.error_code = "processor_unavailable"
                run.error_message = "媒体已安全保存，当前未配置 ASR/OCR Provider"
                await db.commit()
                return
            graph = GraphService(graph_store, db, user)
            privacy = PrivacyLevel(source.channel_metadata.get("privacy_level", "L1"))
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
            await TopicService(graph).resolve(
                topic=node.entity_tags[0] if node.entity_tags else node.title,
                description=f"由输入“{node.title}”自动归纳的主题。",
                link_existing=True,
                max_links=10,
            )
            await discover_relations(graph, node)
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


async def discover_relations(graph: GraphService, new_node: NodeResponse) -> None:
    existing = await graph.list_nodes(limit=300)
    retrieval = LocalRetrievalService()
    scored = retrieval.search(
        f"{new_node.title}\n{new_node.content}\n{' '.join(new_node.entity_tags)}",
        [node for node in existing if node.node_id != new_node.node_id],
        limit=3,
    )
    existing_relations = await graph.relations_for_node(new_node.node_id)
    existing_keys = {
        (relation.source_node_id, relation.target_node_id, relation.relation_type.value)
        for relation in existing_relations
    }
    for item in scored:
        relation_type = (
            "tension"
            if item.score >= 0.42 and (item.has_conflict_marker or _has_tension(new_node))
            else "complementary"
            if item.shared_terms
            else "similar"
        )
        settings = get_settings()
        model = build_chat_model(settings)
        validation = await model.generate_json(
            purpose="RelationJudge",
            payload={
                "source": new_node.model_dump(mode="json"),
                "target": item.node.model_dump(mode="json"),
                "proposed_relation_type": relation_type,
            },
            privacy_level=PrivacyLevel(new_node.privacy_level),
        )
        validated_type = str(validation.get("relation_type", relation_type))
        if validated_type in {value.value for value in RelationType}:
            relation_type = validated_type
        model_confidence = float(validation.get("confidence", 0.55))
        ensemble = validation.get("_ensemble", {})
        if ensemble.get("cross_validated") and ensemble.get("agreement", 0) < 0.51:
            continue
        score = score_relation(
            new_node,
            item.node,
            relation_type=relation_type,
            model_confidence=model_confidence,
        )
        if not relation_passes(score, relation_type):
            continue
        key = (new_node.node_id, item.node.node_id, relation_type)
        reverse_key = (item.node.node_id, new_node.node_id, relation_type)
        if key in existing_keys or reverse_key in existing_keys:
            continue
        await graph.create_relation(
            RelationCreate(
                source_node_id=new_node.node_id,
                target_node_id=item.node.node_id,
                relation_type=relation_type,
                status=RelationStatus.ACTIVE,
                confidence=score.confidence,
                association_score=score.association_score,
                semantic_similarity=score.semantic_similarity,
                lexical_similarity=score.lexical_similarity,
                topic_cohesion=score.topic_cohesion,
                evidence_support=score.evidence_support,
                graph_support=score.graph_support,
                model_confidence=score.model_confidence,
                score_version=score.score_version,
                reason=(
                    "本地混合召回发现共享概念：" + "、".join(item.shared_terms[:6])
                    if item.shared_terms
                    else "本地语义向量发现潜在关联"
                ),
                evidence_refs=new_node.source_ids,
            )
        )


def _has_tension(node: NodeResponse) -> bool:
    text = f"{node.title}{node.content}"
    return any(marker in text for marker in ("冲突", "矛盾", "风险", "限制", "不能", "不应"))
