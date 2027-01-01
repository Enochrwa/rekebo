"""Queries for marketing consent and promotion delivery (S29-03/04)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.notifications.models import MarketingConsent, NotificationLog


async def active(session: AsyncSession, user_id: UUID) -> list[MarketingConsent]:
    rows = await session.execute(
        select(MarketingConsent)
        .where(MarketingConsent.user_id == user_id, MarketingConsent.revoked_at.is_(None))
        .order_by(MarketingConsent.channel)
    )
    return list(rows.scalars())


async def history(session: AsyncSession, user_id: UUID, limit: int = 40) -> list[MarketingConsent]:
    rows = await session.execute(
        select(MarketingConsent)
        .where(MarketingConsent.user_id == user_id)
        .order_by(MarketingConsent.id.desc())
        .limit(limit)
    )
    return list(rows.scalars())


async def consenting_users(session: AsyncSession, user_ids: list[UUID]) -> set[UUID]:
    if not user_ids:
        return set()
    rows = await session.execute(
        select(MarketingConsent.user_id)
        .where(MarketingConsent.user_id.in_(user_ids), MarketingConsent.revoked_at.is_(None))
        .distinct()
    )
    return set(rows.scalars())


async def revoke(
    session: AsyncSession,
    *,
    ids: list[UUID],
    source: str,
    now: datetime,
) -> None:
    if ids:
        await session.execute(
            update(MarketingConsent)
            .where(MarketingConsent.id.in_(ids), MarketingConsent.revoked_at.is_(None))
            .values(revoked_at=now, revoke_source=source)
        )


async def active_by_phone(session: AsyncSession, phone_hash: bytes) -> list[MarketingConsent]:
    rows = await session.execute(
        select(MarketingConsent).where(
            MarketingConsent.phone_hash == phone_hash, MarketingConsent.revoked_at.is_(None)
        )
    )
    return list(rows.scalars())


async def promotions_since(
    session: AsyncSession, *, user_id: UUID, template_key: str, since: datetime
) -> int:
    return int(
        (
            await session.execute(
                select(func.count())
                .select_from(NotificationLog)
                .where(
                    NotificationLog.user_id == user_id,
                    NotificationLog.template_key == template_key,
                    NotificationLog.status.notin_(("suppressed", "failed")),
                    NotificationLog.created_at > since,
                )
            )
        ).scalar_one()
    )
