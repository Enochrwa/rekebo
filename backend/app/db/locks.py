"""Transaction-scoped advisory locks for decisions that span several rows."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def lock_request(session: AsyncSession, request_id: UUID) -> None:
    """Serialise whatever settles a service request: approving a quote, sending one, cancelling.

    Take it *before* any row lock and re-read what you decide on afterwards. It is released at
    commit or rollback, and needs no UPDATE right under RLS (unlike `FOR UPDATE`)."""
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
        {"k": f"request:{request_id}"},
    )
