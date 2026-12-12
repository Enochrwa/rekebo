"""Audit facade — other modules call `record(...)`; nothing else is exposed."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog


async def record(
    session: AsyncSession,
    *,
    action: str,
    entity_type: str,
    entity_id: UUID | None = None,
    actor_user_id: UUID | None = None,
    actor_type: str = "user",
    ip_hash: str | None = None,
    meta: dict[str, object] | None = None,
) -> None:
    """Append an audit row in the caller's transaction. `meta` must hold ids/codes only —
    never phone numbers, names or message text (C2+ data never enters the audit log)."""
    session.add(
        AuditLog(
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            actor_user_id=actor_user_id,
            actor_type=actor_type,
            ip_hash=ip_hash,
            meta=meta or {},
        )
    )
    await session.flush()


__all__ = ["record"]


async def list_entries(
    session: AsyncSession,
    *,
    entity_type: str | None = None,
    entity_id: UUID | None = None,
    actor_user_id: UUID | None = None,
    action_prefix: str | None = None,
    before: tuple[datetime, UUID] | None = None,
    limit: int = 50,
) -> tuple[list[AuditLog], bool]:
    """Newest first, keyset-paginated on (at, id). Read-only."""
    stmt = select(AuditLog)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if actor_user_id:
        stmt = stmt.where(AuditLog.actor_user_id == actor_user_id)
    if action_prefix:
        escaped = action_prefix.replace("\\", "").replace("%", "").replace("_", r"\_")
        stmt = stmt.where(AuditLog.action.like(f"{escaped}%"))
    if before:
        stmt = stmt.where(tuple_(AuditLog.at, AuditLog.id) < tuple_(*before))
    rows = list(
        (
            await session.execute(
                stmt.order_by(AuditLog.at.desc(), AuditLog.id.desc()).limit(limit + 1)
            )
        ).scalars()
    )
    return rows[:limit], len(rows) > limit
