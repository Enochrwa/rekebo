from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.uuid7 import uuid7
from app.modules.notifications.models import (
    InAppNotification,
    NotificationLog,
    NotificationOptIn,
    NotificationPreference,
    WhatsappWindow,
)


async def active_channels(session: AsyncSession, phone_hash: bytes) -> list[str]:
    rows = await session.execute(
        select(NotificationOptIn.channel).where(
            NotificationOptIn.phone_hash == phone_hash, NotificationOptIn.revoked_at.is_(None)
        )
    )
    return sorted(rows.scalars())


async def add_opt_in(
    session: AsyncSession, *, phone_hash: bytes, channel: str, source: str, now: datetime
) -> None:
    await session.execute(
        insert(NotificationOptIn)
        .values(id=uuid7(), phone_hash=phone_hash, channel=channel, source=source, granted_at=now)
        .on_conflict_do_nothing(
            index_elements=["phone_hash", "channel"],
            index_where=NotificationOptIn.revoked_at.is_(None),
        )
    )


async def revoke_opt_ins(
    session: AsyncSession,
    *,
    phone_hash: bytes,
    channels: list[str],
    source: str,
    now: datetime,
) -> int:
    result = await session.execute(
        update(NotificationOptIn)
        .where(
            NotificationOptIn.phone_hash == phone_hash,
            NotificationOptIn.channel.in_(channels),
            NotificationOptIn.revoked_at.is_(None),
        )
        .values(revoked_at=now, revoke_source=source)
    )
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


async def preference(session: AsyncSession, user_id: UUID) -> NotificationPreference | None:
    rows = await session.execute(
        select(NotificationPreference).where(NotificationPreference.user_id == user_id)
    )
    return rows.scalar_one_or_none()


async def add_log(session: AsyncSession, values: dict[str, object]) -> UUID | None:
    """Insert once per dedupe key; None means this message was already handled."""
    result = await session.execute(
        insert(NotificationLog)
        .values(id=uuid7(), **values)
        .on_conflict_do_nothing(index_elements=["dedupe_key"])
        .returning(NotificationLog.id)
    )
    return result.scalar_one_or_none()


async def log_for_update(session: AsyncSession, log_id: UUID) -> NotificationLog | None:
    return await session.get(NotificationLog, log_id, with_for_update=True)


async def logs_by_ref(session: AsyncSession, provider_ref: str) -> list[NotificationLog]:
    rows = await session.execute(
        select(NotificationLog).where(NotificationLog.provider_ref == provider_ref)
    )
    return list(rows.scalars())


async def stats(session: AsyncSession, *, since: datetime) -> list[tuple[str | None, str, int]]:
    rows = await session.execute(
        select(NotificationLog.channel, NotificationLog.status, func.count())
        .where(NotificationLog.created_at >= since)
        .group_by(NotificationLog.channel, NotificationLog.status)
        .order_by(NotificationLog.channel, NotificationLog.status)
    )
    return [(r[0], r[1], int(r[2])) for r in rows.all()]


async def add_in_app(
    session: AsyncSession, *, user_id: UUID, kind: str, params: dict[str, object], dedupe: str
) -> bool:
    """True when the row is new (a repeat with the same dedupe key changes nothing)."""
    result = await session.execute(
        insert(InAppNotification)
        .values(id=uuid7(), user_id=user_id, kind=kind, params=params, dedupe_key=dedupe)
        .on_conflict_do_nothing(index_elements=["dedupe_key"])
        .returning(InAppNotification.id)
    )
    return result.first() is not None


async def in_app_page(
    session: AsyncSession, *, user_id: UUID, before: UUID | None, limit: int
) -> list[InAppNotification]:
    query = select(InAppNotification).where(InAppNotification.user_id == user_id)
    if before:
        query = query.where(InAppNotification.id < before)
    rows = await session.execute(query.order_by(InAppNotification.id.desc()).limit(limit))
    return list(rows.scalars())


async def unread_count(session: AsyncSession, user_id: UUID) -> int:
    rows = await session.execute(
        select(func.count())
        .select_from(InAppNotification)
        .where(InAppNotification.user_id == user_id, InAppNotification.read_at.is_(None))
    )
    return int(rows.scalar_one())


async def mark_read(
    session: AsyncSession, *, user_id: UUID, notification_id: UUID | None, now: datetime
) -> None:
    query = update(InAppNotification).where(
        InAppNotification.user_id == user_id, InAppNotification.read_at.is_(None)
    )
    if notification_id:
        query = query.where(InAppNotification.id == notification_id)
    await session.execute(query.values(read_at=now))


async def open_window(session: AsyncSession, *, phone_hash: bytes, now: datetime) -> None:
    stmt = insert(WhatsappWindow).values(id=uuid7(), phone_hash=phone_hash, last_inbound_at=now)
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=["phone_hash"], set_={"last_inbound_at": now, "updated_at": now}
        )
    )


async def last_inbound(session: AsyncSession, phone_hash: bytes) -> datetime | None:
    return await session.scalar(
        select(WhatsappWindow.last_inbound_at).where(WhatsappWindow.phone_hash == phone_hash)
    )


async def subject_of_ref(
    session: AsyncSession, *, provider_ref: str, phone_hash: bytes
) -> str | None:
    return await session.scalar(
        select(NotificationLog.subject).where(
            NotificationLog.provider_ref == provider_ref,
            NotificationLog.phone_hash == phone_hash,
            NotificationLog.subject.is_not(None),
        )
    )


async def recent_subjects(
    session: AsyncSession, *, phone_hash: bytes, since: datetime
) -> list[str]:
    rows = await session.scalars(
        select(NotificationLog.subject)
        .where(
            NotificationLog.phone_hash == phone_hash,
            NotificationLog.subject.is_not(None),
            NotificationLog.created_at > since,
            NotificationLog.status.in_(("sent", "delivered", "read")),
        )
        .distinct()
    )
    return [r for r in rows if r is not None]
