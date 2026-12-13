"""Outbox dispatcher (ADR-0014, S4-02).

Delivery is at-least-once, so every handler must be idempotent. One event = one transaction:
the handler's writes and `processed_at` commit together or not at all. Retries and dead letters
live HERE, not in the queue library, so the library stays swappable.

A claim is a lease (`locked_until`): if a worker dies, or Redis loses the message, the event is
simply claimed again when the lease runs out."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from uuid import UUID

import structlog
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import utcnow
from app.db.platform import DeadLetter, OutboxEvent
from app.db.uuid7 import uuid7

log = structlog.get_logger()

Handler = Callable[[AsyncSession, dict[str, object]], Awaitable[None]]
DeadHandler = Callable[[AsyncSession, dict[str, object]], Awaitable[None]]

LEASE = timedelta(minutes=2)
BACKOFF_SECONDS = (10, 60, 300, 1800)
MAX_ATTEMPTS = len(BACKOFF_SECONDS) + 1


class RetryLater(Exception):
    """Raised by a handler for an expected, temporary failure (provider down)."""


@dataclass
class HandlerRegistry:
    handlers: dict[str, Handler] = field(default_factory=dict)
    on_dead: dict[str, DeadHandler] = field(default_factory=dict)

    def register(self, topic: str, handler: Handler, on_dead: DeadHandler | None = None) -> None:
        self.handlers[topic] = handler
        if on_dead:
            self.on_dead[topic] = on_dead


async def claim(
    sessions: async_sessionmaker[AsyncSession], *, limit: int = 50, now: datetime | None = None
) -> list[UUID]:
    now = now or utcnow()
    async with sessions() as session, session.begin():
        rows = list(
            (
                await session.execute(
                    select(OutboxEvent)
                    .where(
                        OutboxEvent.processed_at.is_(None),
                        OutboxEvent.available_at <= now,
                        or_(OutboxEvent.locked_until.is_(None), OutboxEvent.locked_until <= now),
                    )
                    .order_by(OutboxEvent.available_at, OutboxEvent.id)
                    .limit(limit)
                    .with_for_update(skip_locked=True)
                )
            ).scalars()
        )
        for row in rows:
            row.locked_until = now + LEASE
        return [row.id for row in rows]


async def process(
    sessions: async_sessionmaker[AsyncSession], registry: HandlerRegistry, event_id: UUID
) -> bool:
    """Run one event. Returns True if it is finished (done, or parked as a dead letter)."""
    try:
        async with sessions() as session, session.begin():
            event = await session.get(OutboxEvent, event_id, with_for_update=True)
            if event is None or event.processed_at is not None:
                return True
            handler = registry.handlers.get(event.topic)
            if handler is None:
                raise LookupError(f"no handler for {event.topic}")
            await handler(session, dict(event.payload))
            event.processed_at = utcnow()
            event.locked_until = None
        return True
    except Exception as exc:
        # Only the exception type is stored: messages can echo personal data.
        return await _record_failure(sessions, registry, event_id, type(exc).__name__)


async def _record_failure(
    sessions: async_sessionmaker[AsyncSession],
    registry: HandlerRegistry,
    event_id: UUID,
    error: str,
) -> bool:
    now = utcnow()
    async with sessions() as session, session.begin():
        event = await session.get(OutboxEvent, event_id, with_for_update=True)
        if event is None:
            return True
        event.attempts += 1
        event.last_error = error
        event.locked_until = None
        if event.attempts < MAX_ATTEMPTS:
            event.available_at = now + timedelta(seconds=BACKOFF_SECONDS[event.attempts - 1])
            log.warning("outbox_retry", topic=event.topic, attempts=event.attempts, error=error)
            return False
        event.processed_at = now
        session.add(
            DeadLetter(
                id=uuid7(),
                outbox_id=event.id,
                topic=event.topic,
                payload=event.payload,
                attempts=event.attempts,
                error=error,
                failed_at=now,
            )
        )
        if on_dead := registry.on_dead.get(event.topic):
            await on_dead(session, dict(event.payload))
        log.error("outbox_dead_letter", topic=event.topic, error=error)
        return True


async def drain(
    sessions: async_sessionmaker[AsyncSession], registry: HandlerRegistry, *, rounds: int = 10
) -> int:
    """Process everything that is due, including events created by handlers. Used by the inline
    runner and by tests."""
    total = 0
    for _ in range(rounds):
        ids = await claim(sessions)
        if not ids:
            break
        for event_id in ids:
            await process(sessions, registry, event_id)
        total += len(ids)
    return total
