"""Queries over the intelligence tables. The service sets the RLS context."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.uuid7 import uuid7
from app.modules.intelligence.models import (
    DeviceModelProfile,
    HealthCheck,
    Reminder,
    ReminderPref,
)

Profile = DeviceModelProfile


async def profile_for_model(session: AsyncSession, model_id: UUID) -> Profile | None:
    stmt = select(Profile).where(Profile.model_id == model_id)
    return (await session.execute(stmt)).scalar_one_or_none()


async def profile_by_slug(session: AsyncSession, slug: str) -> Profile | None:
    stmt = select(Profile).where(Profile.slug == slug, Profile.status == "published")
    return (await session.execute(stmt)).scalar_one_or_none()


async def slug_taken(session: AsyncSession, slug: str) -> bool:
    stmt = select(Profile.id).where(Profile.slug == slug)
    return (await session.execute(stmt)).first() is not None


async def profiles(
    session: AsyncSession, *, published_only: bool, model_ids: list[UUID] | None = None
) -> list[Profile]:
    stmt = select(Profile).order_by(Profile.slug)
    if published_only:
        stmt = stmt.where(Profile.status == "published")
    if model_ids is not None:
        stmt = stmt.where(Profile.model_id.in_(model_ids))
    return list((await session.execute(stmt)).scalars())


async def checks(session: AsyncSession, device_id: UUID, owner_ref: str) -> list[HealthCheck]:
    stmt = (
        select(HealthCheck)
        .where(HealthCheck.device_id == device_id, HealthCheck.owner_ref == owner_ref)
        .order_by(HealthCheck.created_at.desc())
        .limit(20)
    )
    return list((await session.execute(stmt)).scalars())


async def pref(session: AsyncSession, user_id: UUID) -> ReminderPref | None:
    stmt = select(ReminderPref).where(ReminderPref.user_id == user_id)
    return (await session.execute(stmt)).scalar_one_or_none()


async def opted_in(session: AsyncSession, *, after: UUID | None, limit: int) -> list[ReminderPref]:
    stmt = (
        select(ReminderPref)
        .where(ReminderPref.warranty | ReminderPref.battery)
        .order_by(ReminderPref.id)
        .limit(limit)
    )
    if after:
        stmt = stmt.where(ReminderPref.id > after)
    return list((await session.execute(stmt)).scalars())


async def add_reminder(session: AsyncSession, values: dict[str, Any]) -> None:
    """A sent or dismissed reminder stays that way. A cancelled one (switched off, or retimed)
    is revived with the new timing."""
    stmt = insert(Reminder).values(id=uuid7(), **values)
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=["device_id", "owner_ref", "kind", "source_ref"],
            set_={
                "status": "scheduled",
                "due_at": stmt.excluded.due_at,
                "expires_on": stmt.excluded.expires_on,
                "updated_at": stmt.excluded.updated_at,
            },
            where=Reminder.status == "cancelled",
        )
    )


async def cancel_scheduled(
    session: AsyncSession,
    *,
    user_id: UUID,
    kinds: list[str],
    now: datetime,
    device_id: UUID | None = None,
    keep: list[str] | None = None,
) -> None:
    stmt = update(Reminder).where(
        Reminder.user_id == user_id, Reminder.kind.in_(kinds), Reminder.status == "scheduled"
    )
    if device_id:
        stmt = stmt.where(Reminder.device_id == device_id)
    if keep is not None:
        stmt = stmt.where(Reminder.source_ref.not_in(keep))
    await session.execute(stmt.values(status="cancelled", updated_at=now))


async def due(session: AsyncSession, now: datetime, limit: int) -> list[Reminder]:
    stmt = (
        select(Reminder)
        .where(Reminder.status == "scheduled", Reminder.due_at <= now)
        .order_by(Reminder.due_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    return list((await session.execute(stmt)).scalars())


async def mine(session: AsyncSession, owner_ref: str) -> list[Reminder]:
    stmt = (
        select(Reminder)
        .where(Reminder.owner_ref == owner_ref, Reminder.status.in_(("scheduled", "sent")))
        .order_by(Reminder.due_at)
        .limit(100)
    )
    return list((await session.execute(stmt)).scalars())


async def reminder(session: AsyncSession, reminder_id: UUID) -> Reminder | None:
    return await session.get(Reminder, reminder_id)
