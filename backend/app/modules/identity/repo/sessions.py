from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models import AuthSession, User


async def add(session: AsyncSession, row: AuthSession) -> AuthSession:
    session.add(row)
    await session.flush()
    return row


async def get_by_refresh_hash(
    session: AsyncSession, refresh_hash: bytes, *, lock: bool = False
) -> AuthSession | None:
    stmt = select(AuthSession).where(AuthSession.refresh_hash == refresh_hash)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def head_with_user_status(
    session: AsyncSession, *, family_id: UUID, user_id: UUID
) -> tuple[AuthSession, str] | None:
    """The live head of a family (not rotated, not revoked) joined with the user's status."""
    row = (
        await session.execute(
            select(AuthSession, User.status)
            .join(User, User.id == AuthSession.user_id)
            .where(
                AuthSession.family_id == family_id,
                AuthSession.user_id == user_id,
                AuthSession.rotated_at.is_(None),
                AuthSession.revoked_at.is_(None),
            )
        )
    ).first()
    return (row[0], row[1]) if row else None


async def live_heads(session: AsyncSession, *, user_id: UUID, now: datetime) -> list[AuthSession]:
    rows = await session.execute(
        select(AuthSession)
        .where(
            AuthSession.user_id == user_id,
            AuthSession.rotated_at.is_(None),
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > now,
        )
        .order_by(AuthSession.last_seen_at.desc())
    )
    return list(rows.scalars())


async def revoke_family(
    session: AsyncSession, *, family_id: UUID, reason: str, now: datetime
) -> int:
    result = await session.execute(
        update(AuthSession)
        .where(AuthSession.family_id == family_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now, revoked_reason=reason)
    )
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


async def revoke_all_for_user(
    session: AsyncSession, *, user_id: UUID, reason: str, now: datetime, except_family: UUID | None
) -> int:
    stmt = (
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now, revoked_reason=reason)
    )
    if except_family is not None:
        stmt = stmt.where(AuthSession.family_id != except_family)
    result = await session.execute(stmt)
    return int(result.rowcount or 0)  # type: ignore[attr-defined]
