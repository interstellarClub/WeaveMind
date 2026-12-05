import asyncio
import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.integrations.openclaw.protocol import QQChannelEvent
from app.repositories.sql.models import (
    ChannelAccount,
    IngestionRun,
    Job,
    OutboxMessage,
    PairingCode,
    SourceRecord,
    User,
)
from app.schemas.integration import PairingCodeResponse, QQStatusResponse
from app.services.audit_service import write_audit

_OUTBOX_CLAIM_LOCK = asyncio.Lock()


def _code_hash(code: str) -> str:
    return hashlib.sha256(code.strip().upper().encode("utf-8")).hexdigest()


@dataclass
class QQEventResult:
    source: SourceRecord | None
    run: IngestionRun | None
    user: User
    paired: bool = False


class IntegrationService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create_pairing_code(self, user: User) -> PairingCodeResponse:
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        raw = "".join(secrets.choice(alphabet) for _ in range(8))
        code = f"{raw[:4]}-{raw[4:]}"
        expires_at = datetime.now(UTC) + timedelta(minutes=10)
        self.db.add(
            PairingCode(
                user_id=user.id,
                code_hash=_code_hash(code),
                expires_at=expires_at,
            )
        )
        await self.db.commit()
        return PairingCodeResponse(code=code, expires_at=expires_at)

    async def status(self, user: User) -> QQStatusResponse:
        accounts = (
            await self.db.scalars(
                select(ChannelAccount).where(
                    ChannelAccount.user_id == user.id,
                    ChannelAccount.channel == "qq",
                    ChannelAccount.status == "active",
                )
            )
        ).all()
        return QQStatusResponse(
            bound=bool(accounts),
            accounts=[
                {
                    "binding_id": account.id,
                    "external_user_id": account.external_user_id,
                    "account_id": account.account_id,
                }
                for account in accounts
            ],
        )

    async def revoke_binding(self, user: User, binding_id: str) -> None:
        account = await self.db.scalar(
            select(ChannelAccount).where(
                ChannelAccount.id == binding_id,
                ChannelAccount.user_id == user.id,
                ChannelAccount.channel == "qq",
            )
        )
        if account is None:
            raise AppError(404, "binding_not_found", "QQ 绑定不存在")
        account.status = "revoked"
        await write_audit(
            self.db,
            actor_id=user.id,
            action="qq.binding.revoked",
            entity_type="channel_account",
            entity_id=account.id,
            after_ref={"status": "revoked"},
        )
        await self.db.commit()

    async def handle_qq_event(
        self,
        event: QQChannelEvent,
    ) -> QQEventResult:
        event_text = _clean_qq_user_text(event.text)
        settings = get_settings()
        if (
            event.conversation_type == "group"
            and event.conversation_id not in settings.qq_allowed_groups
        ):
            raise AppError(
                403,
                "qq_group_not_allowed",
                "QQ 群聊默认关闭，请在白名单中显式配置群 ID",
            )
        account = await self.db.scalar(
            select(ChannelAccount).where(
                ChannelAccount.channel == "qq",
                ChannelAccount.account_id == event.account_id,
                ChannelAccount.external_user_id == event.sender_open_id,
                ChannelAccount.status == "active",
            )
        )
        if account is None:
            bound = await self._try_bind(event)
            if bound is None:
                raise AppError(
                    403,
                    "qq_not_bound",
                    "该 QQ 用户尚未绑定 WeaveMind",
                )
            account = bound
            user = await self.db.scalar(select(User).where(User.id == account.user_id))
            if user is None:
                raise AppError(403, "qq_user_inactive", "绑定的用户当前不可用")
            return QQEventResult(source=None, run=None, user=user, paired=True)

        user = await self.db.scalar(select(User).where(User.id == account.user_id))
        if user is None or user.status != "active":
            raise AppError(403, "qq_user_inactive", "绑定的用户当前不可用")
        existing = await self.db.scalar(
            select(SourceRecord).where(
                SourceRecord.user_id == user.id,
                SourceRecord.channel == "qq",
                SourceRecord.event_id == event.event_id,
            )
        )
        if existing is not None:
            run = await self.db.scalar(
                select(IngestionRun)
                .where(IngestionRun.source_id == existing.id)
                .order_by(IngestionRun.created_at.desc())
            )
            return QQEventResult(source=existing, run=run, user=user)

        media_refs = [
            attachment.model_dump(mode="json") for attachment in event.attachments
        ]
        pending_sources: list[tuple[SourceRecord, IngestionRun]] = []
        if not event.attachments and event_text.strip():
            pending_sources = await self._claim_pending_media(user.id, event)
            for pending_source, _pending_run in pending_sources:
                media_refs.extend(pending_source.media_refs)

        if media_refs and not event_text.strip():
            source = SourceRecord(
                user_id=user.id,
                channel="qq",
                event_id=event.event_id,
                payload_hash=hashlib.sha256(
                    f"{event.account_id}:{event.event_id}".encode()
                ).hexdigest(),
                media_refs=media_refs,
                raw_text="",
                channel_metadata={
                    "privacy_level": "L1",
                    "sender_open_id": event.sender_open_id,
                    "conversation_id": event.conversation_id,
                    "conversation_type": event.conversation_type,
                    "asset_state": "awaiting_label",
                },
                received_at=event.received_at,
            )
            self.db.add(source)
            await self.db.flush()
            run = IngestionRun(source_id=source.id, status="awaiting_label")
            self.db.add(run)
            await self.db.commit()
            return QQEventResult(source=source, run=run, user=user)

        source = SourceRecord(
            user_id=user.id,
            channel="qq",
            event_id=event.event_id,
            payload_hash=hashlib.sha256(
                f"{event.account_id}:{event.event_id}".encode()
            ).hexdigest(),
            media_refs=media_refs,
            raw_text=event_text.strip(),
            channel_metadata={
                "privacy_level": "L1",
                "sender_open_id": event.sender_open_id,
                "conversation_id": event.conversation_id,
                "conversation_type": event.conversation_type,
                "linked_media_source_ids": [item[0].id for item in pending_sources],
            },
            received_at=event.received_at,
        )
        self.db.add(source)
        await self.db.flush()
        run = IngestionRun(source_id=source.id, status="queued")
        self.db.add(run)
        await self.db.flush()
        self.db.add(
            Job(
                user_id=user.id,
                type="source_ingest",
                status="queued",
                priority=100,
                payload_json={
                    "source_id": source.id,
                    "run_id": run.id,
                },
                idempotency_key=f"source-ingest-{source.id}-{run.id}",
            )
        )
        self.db.add(
            OutboxMessage(
                channel="qq",
                recipient=event.sender_open_id,
                payload_json={
                    "type": "accepted",
                    "text": "已收到，正在整理内容。",
                    "source_id": source.id,
                    "task_id": run.id,
                },
                idempotency_key=f"qq-accepted-{event.event_id}",
            )
        )
        await self.db.commit()
        return QQEventResult(source=source, run=run, user=user)

    async def _claim_pending_media(
        self,
        user_id: str,
        event: QQChannelEvent,
    ) -> list[tuple[SourceRecord, IngestionRun]]:
        rows = (
            await self.db.execute(
                select(SourceRecord, IngestionRun)
                .join(IngestionRun, IngestionRun.source_id == SourceRecord.id)
                .where(
                    SourceRecord.user_id == user_id,
                    SourceRecord.channel == "qq",
                    IngestionRun.status == "awaiting_label",
                )
                .order_by(desc(IngestionRun.created_at))
                .limit(10)
            )
        ).all()
        claimed: list[tuple[SourceRecord, IngestionRun]] = []
        for source, run in rows:
            metadata = source.channel_metadata
            if (
                metadata.get("sender_open_id") == event.sender_open_id
                and metadata.get("conversation_id") == event.conversation_id
            ):
                run.status = "labeled"
                run.error_code = None
                run.error_message = None
                claimed.append((source, run))
        return claimed

    async def _try_bind(self, event: QQChannelEvent) -> ChannelAccount | None:
        normalized = _clean_qq_user_text(event.text).strip().upper()
        pairing = await self.db.scalar(
            select(PairingCode).where(PairingCode.code_hash == _code_hash(normalized))
        )
        if pairing is None or pairing.used_at is not None:
            return None
        expires_at = pairing.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at <= datetime.now(UTC):
            return None
        pairing.used_at = datetime.now(UTC)
        account = ChannelAccount(
            user_id=pairing.user_id,
            channel="qq",
            external_user_id=event.sender_open_id,
            account_id=event.account_id,
            status="active",
        )
        self.db.add(account)
        await self.db.flush()
        await write_audit(
            self.db,
            actor_id=pairing.user_id,
            action="qq.binding.created",
            entity_type="channel_account",
            entity_id=account.id,
            after_ref={
                "channel": "qq",
                "account_id": event.account_id,
                "external_user_id": event.sender_open_id,
            },
        )
        self.db.add(
            OutboxMessage(
                channel="qq",
                recipient=event.sender_open_id,
                payload_json={"type": "paired", "text": "QQ 已成功绑定 WeaveMind。"},
                idempotency_key=f"qq-paired-{event.event_id}",
            )
        )
        await self.db.commit()
        return account

    async def claim_outbox(
        self,
        *,
        worker_id: str,
        limit: int = 20,
    ) -> list[OutboxMessage]:
        async with _OUTBOX_CLAIM_LOCK:
            now = datetime.now(UTC)
            rows = (
                await self.db.scalars(
                    select(OutboxMessage)
                    .where(
                        OutboxMessage.status.in_(["pending", "sending"]),
                        (
                            OutboxMessage.lease_until.is_(None)
                        )
                        | (OutboxMessage.lease_until < now),
                    )
                    .order_by(OutboxMessage.created_at)
                    .limit(limit)
                )
            ).all()
            for row in rows:
                row.status = "sending"
                row.lease_owner = worker_id
                row.lease_until = now + timedelta(seconds=30)
            await self.db.commit()
            return list(rows)

    async def acknowledge_outbox(
        self,
        message_id: str,
        *,
        success: bool,
        error: str | None = None,
    ) -> None:
        row = await self.db.scalar(select(OutboxMessage).where(OutboxMessage.id == message_id))
        if row is None:
            raise AppError(404, "outbox_not_found", "待投递消息不存在")
        row.lease_owner = None
        row.lease_until = None
        if success:
            row.status = "sent"
            row.sent_at = datetime.now(UTC)
        else:
            row.retry_count += 1
            if row.retry_count >= 8:
                row.status = "dead_letter"
            else:
                row.status = "pending"
                delay_seconds = min(3600, 5 * (2 ** max(row.retry_count - 1, 0)))
                row.lease_until = datetime.now(UTC) + timedelta(
                    seconds=delay_seconds
                )
            row.payload_json = {**row.payload_json, "last_error": error}
        await self.db.commit()

    @staticmethod
    def outbox_payload(message: OutboxMessage) -> dict[str, Any]:
        return {
            "id": message.id,
            "channel": message.channel,
            "recipient": message.recipient,
            "payload": message.payload_json,
            "retry_count": message.retry_count,
        }


def _clean_qq_user_text(text: str) -> str:
    return re.sub(
        r"^\s*\[(?:Image|Audio|Video|File|Document) attachment not analyzed:"
        r"[^\r\n]*$",
        "",
        text,
        flags=re.IGNORECASE | re.MULTILINE,
    ).strip()
