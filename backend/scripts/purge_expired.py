"""Delete data past its retention window. Safe to run repeatedly (cron: hourly).

uv run python scripts/purge_expired.py
"""

import asyncio

import structlog
from app.core.clock import utcnow
from app.core.idempotency import purge_expired as purge_idempotency
from app.db.session import dispose_engine, get_engine
from app.modules.identity.service import purge_expired_identity
from sqlalchemy.ext.asyncio import AsyncSession

log = structlog.get_logger()


async def main() -> None:
    now = utcnow()
    async with AsyncSession(get_engine()) as session, session.begin():
        counts = await purge_expired_identity(session, now=now)
        counts["idempotency_keys"] = await purge_idempotency(session, now=now)
    log.info("purge_expired", **counts)
    print(counts)
    await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
