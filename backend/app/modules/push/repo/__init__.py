from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.push.models import PushToken


async def by_token(session: AsyncSession, token: str) -> PushToken | None:
    row = await session.execute(select(PushToken).where(PushToken.token == token).with_for_update())
    return row.scalar_one_or_none()


async def live_for_user(session: AsyncSession, user_id: UUID) -> list[PushToken]:
    rows = await session.execute(
        select(PushToken)
        .where(PushToken.user_id == user_id, PushToken.revoked_at.is_(None))
        .order_by(PushToken.created_at, PushToken.id)
    )
    return list(rows.scalars())


async def get_for_user(session: AsyncSession, user_id: UUID, token_id: UUID) -> PushToken | None:
    row = await session.execute(
        select(PushToken).where(PushToken.id == token_id, PushToken.user_id == user_id)
    )
    return row.scalar_one_or_none()


async def count_registered_since(session: AsyncSession, user_id: UUID, since: datetime) -> int:
    from sqlalchemy import func

    row = await session.execute(
        select(func.count())
        .select_from(PushToken)
        .where(PushToken.user_id == user_id, PushToken.updated_at >= since)
    )
    return int(row.scalar_one())


async def revoke_many(
    session: AsyncSession, ids: list[UUID], *, now: datetime, error: str | None = None
) -> None:
    if ids:
        await session.execute(
            update(PushToken)
            .where(PushToken.id.in_(ids), PushToken.revoked_at.is_(None))
            .values(revoked_at=now, last_error=error)
        )


async def note_error(session: AsyncSession, ids: list[UUID], error: str) -> None:
    if ids:
        await session.execute(
            update(PushToken).where(PushToken.id.in_(ids)).values(last_error=error)
        )
