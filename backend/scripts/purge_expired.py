"""Delete data past its retention window. Safe to run repeatedly (cron: hourly).

uv run python scripts/purge_expired.py
"""

import asyncio

import structlog
from app.core.clock import utcnow
from app.core.config import get_settings
from app.core.idempotency import purge_expired as purge_idempotency
from app.core.security import Hasher
from app.db.session import dispose_engine, get_engine
from app.integrations.scanner import NoopScanner
from app.integrations.storage import build_storage
from app.modules.identity.service import purge_expired_identity
from app.modules.media.service import MediaContext
from app.modules.media.service import purge_expired as purge_media
from sqlalchemy.ext.asyncio import AsyncSession

log = structlog.get_logger()


async def main() -> None:
    now = utcnow()
    async with AsyncSession(get_engine()) as session, session.begin():
        counts = await purge_expired_identity(session, now=now)
        counts["idempotency_keys"] = await purge_idempotency(session, now=now)
        settings = get_settings()
        media_ctx = MediaContext(
            settings, build_storage(settings, Hasher.from_settings(settings)), NoopScanner()
        )
        counts["media_assets"] = await purge_media(session, media_ctx, now=now)
    log.info("purge_expired", **counts)
    print(counts)
    await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
