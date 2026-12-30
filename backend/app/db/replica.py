"""Read replica routing (ADR-0043).

Only work that tolerates being a few seconds old uses `ReadDbSession`. With no replica
configured, or one that is behind or unreachable, it reads the primary. The transaction is
READ ONLY either way, so a write fails in development and not first in production."""

import time
from collections.abc import AsyncIterator
from typing import Annotated

import structlog
from fastapi import Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.db.session import get_sessionmaker

log = structlog.get_logger()
CHECK_EVERY_SECONDS = 5.0

_replica: async_sessionmaker[AsyncSession] | None = None
_checked_at = 0.0
_usable = False

# The worker stamps the primary; the age of the stamp as seen on the replica is its lag.
BEAT = "UPDATE replica_heartbeat SET at = now() WHERE id = 1"
AGE = "SELECT extract(epoch FROM now() - at) FROM replica_heartbeat WHERE id = 1"


def _replica_sessions() -> async_sessionmaker[AsyncSession] | None:
    global _replica
    url = get_settings().database_read_url
    if url and _replica is None:
        engine = create_async_engine(
            url, hide_parameters=True, pool_pre_ping=True, connect_args={"timeout": 3}
        )
        _replica = async_sessionmaker(engine, expire_on_commit=False)
    return _replica if url else None


async def lag_seconds(sessions: async_sessionmaker[AsyncSession]) -> float | None:
    """None when it cannot be asked."""
    try:
        async with sessions() as session:
            age = await session.scalar(text(AGE))
        return None if age is None else max(float(age), 0.0)
    except Exception as exc:
        log.warning("replica_unreachable", exc_type=type(exc).__name__)
        return None


async def pick() -> async_sessionmaker[AsyncSession]:
    global _checked_at, _usable
    replica = _replica_sessions()
    if replica is None:
        return get_sessionmaker()
    if time.monotonic() - _checked_at >= CHECK_EVERY_SECONDS:
        lag = await lag_seconds(replica)
        _usable = lag is not None and lag <= get_settings().read_replica_max_lag_seconds
        _checked_at = time.monotonic()
    return replica if _usable else get_sessionmaker()


async def get_read_session() -> AsyncIterator[AsyncSession]:
    sessions = await pick()
    async with sessions() as session:
        try:
            await session.execute(text("SET TRANSACTION READ ONLY"))
            yield session
        finally:
            await session.rollback()


ReadDbSession = Annotated[AsyncSession, Depends(get_read_session, scope="function")]


def reset() -> None:
    """For tests."""
    global _replica, _checked_at, _usable
    _replica, _checked_at, _usable = None, 0.0, False
