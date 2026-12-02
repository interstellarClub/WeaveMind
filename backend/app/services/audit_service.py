from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.sql.models import AuditLog


async def write_audit(
    db: AsyncSession,
    *,
    actor_id: str | None,
    action: str,
    entity_type: str,
    entity_id: str,
    before_ref: dict[str, Any] | None = None,
    after_ref: dict[str, Any] | None = None,
    request_id: str | None = None,
) -> AuditLog:
    record = AuditLog(
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        before_ref=before_ref,
        after_ref=after_ref,
        request_id=request_id,
    )
    db.add(record)
    await db.flush()
    return record

