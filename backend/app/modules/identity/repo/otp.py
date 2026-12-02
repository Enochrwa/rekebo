from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models import OtpChallenge


async def add_challenge(session: AsyncSession, challenge: OtpChallenge) -> OtpChallenge:
    session.add(challenge)
    await session.flush()
    return challenge


async def latest_open_challenge(
    session: AsyncSession, *, identifier: str, purpose: str, lock: bool = False
) -> OtpChallenge | None:
    stmt = (
        select(OtpChallenge)
        .where(
            OtpChallenge.identifier == identifier,
            OtpChallenge.purpose == purpose,
            OtpChallenge.consumed_at.is_(None),
        )
        .order_by(OtpChallenge.created_at.desc(), OtpChallenge.id.desc())
        .limit(1)
    )
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def recent_created_at(
    session: AsyncSession,
    *,
    identifier: str | None = None,
    ip_hash: str | None = None,
    since: datetime,
    limit: int,
) -> list[datetime]:
    """Newest-first creation times of challenges in the window (identifier OR ip filter)."""
    stmt = select(OtpChallenge.created_at).where(OtpChallenge.created_at > since)
    if identifier is not None:
        stmt = stmt.where(OtpChallenge.identifier == identifier)
    if ip_hash is not None:
        stmt = stmt.where(OtpChallenge.ip_hash == ip_hash)
    stmt = stmt.order_by(OtpChallenge.created_at.desc()).limit(limit)
    return list((await session.execute(stmt)).scalars())


async def count_for_channel_since(session: AsyncSession, *, channel: str, since: datetime) -> int:
    stmt = (
        select(func.count())
        .select_from(OtpChallenge)
        .where(OtpChallenge.channel == channel, OtpChallenge.created_at >= since)
    )
    return int((await session.execute(stmt)).scalar_one())


async def get_challenge(session: AsyncSession, challenge_id: UUID) -> OtpChallenge | None:
    return await session.get(OtpChallenge, challenge_id)
