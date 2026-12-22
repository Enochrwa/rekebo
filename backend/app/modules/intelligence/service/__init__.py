"""Intelligence v1 public facade (S12, ADR-0031).

Device facts arrive as plain values from the composition layer: this module never imports the
devices module. Writes go through the system role after the caller has been authorised.
"""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFound
from app.db.rls import system_context
from app.modules.intelligence import repo
from app.modules.intelligence.models import (
    DeviceModelProfile,
    HealthCheck,
    Reminder,
    ReminderPref,
)
from app.modules.intelligence.service import pure

__all__ = [
    "DeviceHistory",
    "Due",
    "all_profiles",
    "checks_of",
    "dismiss",
    "due_reminders",
    "mark",
    "opted_in",
    "plan_for",
    "preferences",
    "profile_by_slug",
    "profile_for_model",
    "published_profiles",
    "pure",
    "record_check",
    "reminders_of",
    "save_profile",
    "set_preferences",
]


# --- model profiles ----------------------------------------------------------------------------


async def published_profiles(
    session: AsyncSession, *, model_ids: list[UUID] | None = None
) -> list[DeviceModelProfile]:
    return await repo.profiles(session, published_only=True, model_ids=model_ids)


async def profile_by_slug(session: AsyncSession, slug: str) -> DeviceModelProfile:
    found = await repo.profile_by_slug(session, slug)
    if found is None:
        raise NotFound("model.not_found")
    return found


async def profile_for_model(session: AsyncSession, model_id: UUID) -> DeviceModelProfile | None:
    """Curation path: includes drafts."""
    async with system_context(session):
        return await repo.profile_for_model(session, model_id)


async def all_profiles(session: AsyncSession) -> list[DeviceModelProfile]:
    async with system_context(session):
        return await repo.profiles(session, published_only=False)


async def save_profile(
    session: AsyncSession,
    *,
    model_id: UUID,
    brand: str,
    name: str,
    data: dict[str, Any],
    by: UUID,
    now: datetime,
) -> DeviceModelProfile:
    if data["truth_label"] == "manufacturer" and not (data.get("source_note") or "").strip():
        raise AppError("model.source_required", status=422, title="Say where the figures are from")
    async with system_context(session):
        row = await repo.profile_for_model(session, model_id)
        if row is None:
            slug = base = pure.slugify(brand, name)
            n = 2
            while await repo.slug_taken(session, slug):
                slug, n = f"{base}-{n}", n + 1
            row = DeviceModelProfile(model_id=model_id, slug=slug, created_at=now)
            session.add(row)
        for key, value in data.items():
            setattr(row, key, value)
        row.updated_by, row.updated_at = by, now
        await session.flush()
    return row


# --- guided health checks ----------------------------------------------------------------------


async def record_check(
    session: AsyncSession,
    *,
    device_id: UUID,
    owner_ref: str,
    answers: dict[str, str],
    screenshot_media_id: UUID | None,
    now: datetime,
) -> HealthCheck:
    """The caller has proved ownership of the device and of the screenshot."""
    overall, findings = pure.assess(answers)
    row = HealthCheck(
        device_id=device_id,
        owner_ref=owner_ref,
        answers=answers,
        findings=findings,
        overall=overall,
        screenshot_media_id=screenshot_media_id,
        created_at=now,
    )
    async with system_context(session):
        session.add(row)
        await session.flush()
    return row


async def checks_of(session: AsyncSession, device_id: UUID, owner_ref: str) -> list[HealthCheck]:
    async with system_context(session):
        return await repo.checks(session, device_id, owner_ref)


# --- reminders ---------------------------------------------------------------------------------


async def preferences(session: AsyncSession, user_id: UUID) -> ReminderPref:
    """A person who never chose gets an unsaved, everything-off row."""
    async with system_context(session):
        found = await repo.pref(session, user_id)
    return found or ReminderPref(
        user_id=user_id,
        warranty=False,
        battery=False,
        battery_interval_days=90,
        warranty_lead_days=14,
    )


async def set_preferences(
    session: AsyncSession, user_id: UUID, changes: dict[str, Any], *, now: datetime
) -> ReminderPref:
    async with system_context(session):
        row = await repo.pref(session, user_id)
        if row is None:
            row = ReminderPref(
                user_id=user_id,
                warranty=False,
                battery=False,
                battery_interval_days=90,
                warranty_lead_days=14,
                created_at=now,
            )
            session.add(row)
        for key, value in changes.items():
            setattr(row, key, value)
        row.updated_at = now
        await session.flush()
        # Switching off, or changing the timing, drops what was planned; the sweep plans afresh.
        kinds = []
        if not row.warranty or "warranty_lead_days" in changes:
            kinds.append("warranty_expiry")
        if not row.battery or "battery_interval_days" in changes:
            kinds.append("battery_check")
        if kinds:
            await repo.cancel_scheduled(session, user_id=user_id, kinds=kinds, now=now)
    return row


@dataclass(frozen=True)
class DeviceHistory:
    """What planning needs from a device's Passport, as plain values."""

    device_id: UUID
    repairs: list[tuple[int, datetime, int]]  # (event seq, when, warranty days)
    last_check: tuple[int, datetime] | None  # (event seq, when)


async def opted_in(session: AsyncSession, *, after: UUID | None, limit: int) -> list[ReminderPref]:
    async with system_context(session):
        return await repo.opted_in(session, after=after, limit=limit)


async def plan_for(
    session: AsyncSession, pref: ReminderPref, history: DeviceHistory, *, now: datetime
) -> None:
    """Idempotent: the unique source key means a dismissed or sent reminder never returns."""
    plans: list[pure.Plan] = []
    if pref.warranty:
        for seq, when, days in history.repairs:
            plan = pure.warranty_plan(
                seq=seq,
                repaired_at=when,
                warranty_days=days,
                lead_days=pref.warranty_lead_days,
                now=now,
            )
            if plan:
                plans.append(plan)
    if pref.battery and history.last_check:
        seq, when = history.last_check
        plans.append(
            pure.battery_plan(
                seq=seq, checked_at=when, interval_days=pref.battery_interval_days, now=now
            )
        )
    async with system_context(session):
        # A newer check or cycle replaces the older scheduled battery reminder.
        await repo.cancel_scheduled(
            session,
            user_id=pref.user_id,
            device_id=history.device_id,
            kinds=["battery_check"],
            keep=[p.source_ref for p in plans if p.kind == "battery_check"],
            now=now,
        )
        for plan in plans:
            await repo.add_reminder(
                session,
                {
                    "device_id": history.device_id,
                    "user_id": pref.user_id,
                    "owner_ref": f"u:{pref.user_id}",
                    "kind": plan.kind,
                    "source_ref": plan.source_ref,
                    "due_at": plan.due_at,
                    "expires_on": plan.expires_on,
                    "created_at": now,
                    "updated_at": now,
                },
            )


@dataclass(frozen=True)
class Due:
    id: UUID
    device_id: UUID
    user_id: UUID
    owner_ref: str
    kind: str
    expires_on: date | None


async def due_reminders(session: AsyncSession, *, now: datetime, limit: int) -> list[Due]:
    async with system_context(session):
        rows = await repo.due(session, now, limit)
    return [Due(r.id, r.device_id, r.user_id, r.owner_ref, r.kind, r.expires_on) for r in rows]


async def mark(session: AsyncSession, reminder_id: UUID, status: str, *, now: datetime) -> None:
    async with system_context(session):
        row = await repo.reminder(session, reminder_id)
        assert row is not None
        row.status, row.updated_at = status, now
        if status == "sent":
            row.sent_at = now


async def reminders_of(session: AsyncSession, owner_ref: str) -> list[Reminder]:
    async with system_context(session):
        return await repo.mine(session, owner_ref)


async def dismiss(
    session: AsyncSession, reminder_id: UUID, owner_ref: str, *, now: datetime
) -> None:
    async with system_context(session):
        row = await repo.reminder(session, reminder_id)
        if row is None or row.owner_ref != owner_ref:
            raise NotFound("reminder.not_found")
        row.status, row.updated_at = "dismissed", now
