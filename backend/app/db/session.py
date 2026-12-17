"""Async engine/session factory. The app connects as `rekebo_app` (no BYPASSRLS)."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings
from app.core.errors import AppError

_engine: AsyncEngine | None = None
_sessionmaker: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    global _engine, _sessionmaker
    if _engine is None:
        _engine = create_async_engine(
            # A database error must never print bound values: they can hold message text.
            hide_parameters=True,
            url=get_settings().database_url,
            pool_pre_ping=True,
        )
        _sessionmaker = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    """For background workers; requests use `DbSession`."""
    get_engine()
    assert _sessionmaker is not None
    return _sessionmaker


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one transaction per request.

    Commits on success. On an exception the transaction is rolled back — except for an
    `AppError(persist=True)`, whose side effects (attempt counters, revocations) are committed
    before the error response is produced.
    """
    get_engine()
    assert _sessionmaker is not None
    async with _sessionmaker() as session:
        try:
            yield session
        except AppError as exc:
            if exc.persist:
                await session.commit()
            else:
                await session.rollback()
            raise
        except BaseException:
            await session.rollback()
            raise
        else:
            await session.commit()


# `scope="function"`: the commit happens BEFORE the response is sent, so a client that
# immediately issues its next request always sees the committed data (and commit failures
# surface as proper 5xx problem responses). Use this alias everywhere instead of
# Depends(get_session).
DbSession = Annotated[AsyncSession, Depends(get_session, scope="function")]


async def dispose_engine() -> None:
    global _engine, _sessionmaker
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _sessionmaker = None
