"""Outbox helpers (ADR-0014). `enqueue` joins the caller's transaction: if the change rolls
back, the event never existed."""

from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.db.platform import OutboxEvent
from app.db.uuid7 import uuid7


async def enqueue(
    session: AsyncSession,
    topic: str,
    payload: dict[str, object],
    *,
    available_at: datetime | None = None,
) -> UUID:
    now = utcnow()
    event = OutboxEvent(
        id=uuid7(), topic=topic, payload=payload, created_at=now, available_at=available_at or now
    )
    session.add(event)
    await session.flush()
    return event.id
