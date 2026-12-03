"""Audit facade — other modules call `record(...)`; nothing else is exposed."""

from uuid import UUID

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
