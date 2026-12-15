"""Periodic housekeeping: expiry, retention, outbox cleanup."""

from datetime import timedelta

import structlog
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import utcnow
from app.db.platform import OutboxEvent
from app.modules.quotes import service as quotes
from app.modules.requests import service as requests
from app.modules.tickets import service as tickets

log = structlog.get_logger()
KEEP_PROCESSED = timedelta(days=7)


async def sweep(sessions: async_sessionmaker[AsyncSession]) -> None:
    now = utcnow()
    async with sessions() as session, session.begin():
        expired, anonymised = await requests.sweep(session, now=now)
        quotes_expired = await quotes.sweep(session, now=now)
        tickets_closed = await tickets.sweep(session, now=now)
        await session.execute(
            delete(OutboxEvent).where(OutboxEvent.processed_at < now - KEEP_PROCESSED)
        )
    log.info(
        "sweep_done",
        expired=expired,
        anonymised=anonymised,
        quotes_expired=quotes_expired,
        tickets_closed=tickets_closed,
    )
