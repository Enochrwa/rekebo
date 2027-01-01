"""New arrivals (Sprint 30, ADR-0047). The module is a leaf: shops, followers, devices and
notifications are passed in by the composition router and the worker.

Reads and writes of a shop's arrivals and of what people own around them run in the system
context; the caller has already decided who may do what."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFound
from app.db.outbox import enqueue
from app.db.rls import system_context
from app.db.uuid7 import uuid7
from app.modules.arrivals import repo
from app.modules.arrivals.models import (
    ALERT_REASONS,
    CONDITIONS,
    Arrival,
    ArrivalAlert,
    ArrivalPreference,
    ArrivalReport,
    ArrivalWatch,
)

Cursor = repo.Cursor

ANNOUNCE = "arrivals.announce"  # goes on sale: tell reminders, followers, upgrade opt-ins
CHANGED = "arrivals.changed"  # restocked or cheaper: tell the people who saved it

PHOTO_PURPOSE = "arrival_photo"
# Footwear and clothing live under `product` categories, phones and laptops under `device`.
CATEGORY_KINDS = ("device", "product")
MAX_DROP_AHEAD = timedelta(days=60)
WATCH_LIMIT = 200
FOLLOW_ALERTS_PER_DAY = 3
FOLLOW_ALERTS_PER_SHOP_PER_DAY = 1
DAY = timedelta(days=1)
ALERT_KEEP = timedelta(days=90)


@dataclass(frozen=True)
class Preferences:
    follow_alerts: bool = True
    # Following is not consent to be messaged (ADR-0046): the phone stays quiet until asked.
    push_new: bool = False
    upgrade_suggestions: bool = False


def availability(row: Arrival, now: datetime) -> str:
    if row.released_at > now:
        return "upcoming"
    return "in_stock" if row.quantity > 0 else "sold_out"


def clean_sizes(sizes: list[str]) -> list[str]:
    """Order kept, repeats dropped."""
    return list(dict.fromkeys(sizes))


def _check_drop(drops_at: datetime, now: datetime) -> None:
    if drops_at.tzinfo is None:
        raise AppError("arrivals.time_needs_zone", status=422, title="Send a time with its zone")
    if drops_at > now + MAX_DROP_AHEAD:
        raise AppError("arrivals.drop_too_far", status=422, title="Too far ahead")


def _check_photos(photo_ids: list[UUID]) -> None:
    if len(photo_ids) != len(set(photo_ids)):
        raise AppError("arrivals.duplicate_photo", status=422, title="A photo is listed twice")


async def create(
    session: AsyncSession,
    *,
    business_id: UUID,
    author_user_id: UUID,
    fields: dict[str, Any],
    drops_at: datetime | None,
    daily_limit: int,
    now: datetime,
) -> Arrival:
    """The caller has checked the shop may post and that the references exist."""
    _check_photos(fields["photo_ids"])
    is_drop = False
    if drops_at is not None:
        _check_drop(drops_at, now)
        is_drop = drops_at > now
    released_at = drops_at if is_drop and drops_at else now
    async with system_context(session):
        if await repo.created_since(session, business_id, now - DAY) >= daily_limit:
            raise AppError("arrivals.daily_limit", status=429, title="Too many arrivals today")
        row = Arrival(
            id=uuid7(),
            business_id=business_id,
            author_user_id=author_user_id,
            lowest_price=fields["price"],
            status="published",
            released_at=released_at,
            is_drop=is_drop,
            created_at=now,
            updated_at=now,
            **{**fields, "sizes": clean_sizes(fields["sizes"])},
        )
        session.add(row)
        await session.flush()
        await session.refresh(row)
    await enqueue(session, ANNOUNCE, {"arrival_id": str(row.id)}, available_at=released_at)
    return row


async def _owned(session: AsyncSession, business_id: UUID, arrival_id: UUID) -> Arrival:
    row = await repo.arrival(session, arrival_id, lock=True)
    if row is None or row.business_id != business_id or row.status == "removed":
        raise NotFound("arrivals.not_found")
    return row


async def update(
    session: AsyncSession,
    *,
    business_id: UUID,
    arrival_id: UUID,
    changes: dict[str, Any],
    now: datetime,
) -> Arrival:
    """Apply a shop's edit, and record a restock or a real price drop for the people waiting."""
    reasons: list[str] = []
    moved_to: datetime | None = None
    async with system_context(session):
        row = await _owned(session, business_id, arrival_id)
        live = row.released_at <= now
        if "photo_ids" in changes:
            _check_photos(changes["photo_ids"])
        if "sizes" in changes:
            changes = {**changes, "sizes": clean_sizes(changes["sizes"])}
        if "drops_at" in changes:
            drops_at = changes.pop("drops_at")
            if live:
                raise AppError("arrivals.already_released", status=409, title="Already on sale")
            _check_drop(drops_at, now)
            moved_to = max(drops_at, now)
            row.released_at = moved_to
        price = changes.pop("price", None)
        if price is not None and price != row.price:
            if price < row.lowest_price:
                # Before release nobody could buy at the old price, so it is not a "drop".
                row.previous_price = row.lowest_price if live else None
                row.lowest_price = price
                if live:
                    reasons.append("price_drop")
            else:
                row.previous_price = None
                if not live:
                    row.lowest_price = price
            row.price = price
        quantity = changes.get("quantity")
        never_announced = False
        if live and quantity and row.quantity == 0:
            never_announced = row.announced_at is None
            reasons.append("restock")
        for field, value in changes.items():
            setattr(row, field, value)
        row.updated_at = now
        await session.flush()
        await session.refresh(row)
    if moved_to is not None:
        await enqueue(session, ANNOUNCE, {"arrival_id": str(row.id)}, available_at=moved_to)
    if never_announced:
        await enqueue(session, ANNOUNCE, {"arrival_id": str(row.id)})
    for reason in reasons:
        await enqueue(session, CHANGED, {"arrival_id": str(row.id), "reason": reason})
    return row


async def remove(
    session: AsyncSession, *, business_id: UUID, arrival_id: UUID, now: datetime
) -> None:
    async with system_context(session):
        row = await repo.arrival(session, arrival_id, lock=True)
        if row is None or row.business_id != business_id:
            raise NotFound("arrivals.not_found")
        if row.status != "removed":
            row.status, row.ended_at = "removed", now


async def find(session: AsyncSession, arrival_id: UUID) -> Arrival | None:
    async with system_context(session):
        return await repo.arrival(session, arrival_id)


async def published(session: AsyncSession, arrival_id: UUID) -> Arrival:
    row = await find(session, arrival_id)
    if row is None or row.status != "published":
        raise NotFound("arrivals.not_found")
    return row


async def by_ids(session: AsyncSession, ids: list[UUID]) -> list[Arrival]:
    async with system_context(session):
        return await repo.by_ids(session, ids)


async def of_shop(
    session: AsyncSession, business_id: UUID, *, before: Cursor | None, limit: int
) -> list[Arrival]:
    async with system_context(session):
        return await repo.of_shop(session, business_id, before=before, limit=limit)


async def browse(
    session: AsyncSession,
    *,
    now: datetime,
    upcoming: bool = False,
    category_ids: list[UUID] | None = None,
    condition: str | None = None,
    term: str | None = None,
    business_id: UUID | None = None,
    following: tuple[list[UUID], list[UUID], list[UUID]] | None = None,
    cursor: Cursor | None = None,
    limit: int,
) -> list[Arrival]:
    async with system_context(session):
        return await repo.browse(
            session,
            now=now,
            upcoming=upcoming,
            category_ids=category_ids,
            condition=condition,
            term=term,
            business_id=business_id,
            following=following,
            cursor=cursor,
            limit=limit,
        )


async def of_models(
    session: AsyncSession, model_ids: list[UUID], *, now: datetime, limit: int = 20
) -> list[Arrival]:
    """On sale and in stock, for these device models."""
    async with system_context(session):
        return await repo.newer_than(session, model_ids=model_ids, now=now, limit=limit)


# --- saved items and "Notify me" ----------------------------------------------------------------


async def set_watch(
    session: AsyncSession, *, user_id: UUID, arrival_id: UUID, kind: str, on: bool, now: datetime
) -> None:
    async with system_context(session):
        existing = await repo.watch(session, user_id, arrival_id, kind)
        if not on:
            if existing is not None:
                await session.delete(existing)
            return
        if existing is not None:
            return
        row = await repo.arrival(session, arrival_id)
        if row is None or row.status != "published":
            raise NotFound("arrivals.not_found")
        if kind == "reminder" and row.released_at <= now:
            raise AppError("arrivals.already_released", status=409, title="Already on sale")
        if await repo.watch_count(session, user_id) >= WATCH_LIMIT:
            raise AppError("arrivals.watch_limit", status=409, title="Your list is full")
        session.add(ArrivalWatch(id=uuid7(), user_id=user_id, arrival_id=arrival_id, kind=kind))
        await session.flush()


async def watches_of(session: AsyncSession, user_id: UUID) -> list[ArrivalWatch]:
    async with system_context(session):
        return await repo.watches_of(session, user_id, limit=WATCH_LIMIT)


async def watchers(
    session: AsyncSession, arrival_id: UUID, kind: str, *, after: UUID | None, limit: int
) -> list[UUID]:
    async with system_context(session):
        return await repo.watchers(session, arrival_id, kind, after=after, limit=limit)


async def watch_counts(session: AsyncSession, ids: list[UUID]) -> dict[tuple[UUID, str], int]:
    async with system_context(session):
        return await repo.watch_counts(session, ids)


# --- preferences and alerts -------------------------------------------------------------------


async def preferences(session: AsyncSession, user_id: UUID) -> Preferences:
    async with system_context(session):
        row = await repo.preference(session, user_id)
    if row is None:
        return Preferences()
    return Preferences(row.follow_alerts, row.push_new, row.upgrade_suggestions)


async def set_preferences(session: AsyncSession, user_id: UUID, wanted: Preferences) -> None:
    async with system_context(session):
        row = await repo.preference(session, user_id)
        if row is None:
            row = ArrivalPreference(id=uuid7(), user_id=user_id)
            session.add(row)
        row.follow_alerts = wanted.follow_alerts
        row.push_new = wanted.push_new
        row.upgrade_suggestions = wanted.upgrade_suggestions
        await session.flush()


async def upgrade_subscribers(
    session: AsyncSession, *, after: UUID | None, limit: int
) -> list[UUID]:
    async with system_context(session):
        return await repo.upgrade_subscribers(session, after=after, limit=limit)


async def claim_alert(
    session: AsyncSession, *, user_id: UUID, row: Arrival, reason: str, now: datetime
) -> bool:
    """Record that this person is about to be told, or say no: never twice for the same news,
    and follow alerts stay under the daily caps."""
    assert reason in ALERT_REASONS
    async with system_context(session):
        # Restocks and price drops can happen again another day; the rest are told once.
        if reason in ("restock", "price_drop"):
            seen = await repo.alerted(session, user_id, row.id, (reason,), now - DAY)
        else:
            seen = await repo.alerted(
                session, user_id, row.id, ("new", "drop", "upgrade"), now - ALERT_KEEP
            )
        if seen:
            return False
        if reason == "new":
            total, from_shop = await repo.follow_alerts_since(
                session, user_id, row.business_id, now - DAY
            )
            if total >= FOLLOW_ALERTS_PER_DAY or from_shop >= FOLLOW_ALERTS_PER_SHOP_PER_DAY:
                return False
        session.add(
            ArrivalAlert(id=uuid7(), user_id=user_id, arrival_id=row.id, reason=reason, sent_at=now)
        )
        await session.flush()
    return True


async def mark_announced(session: AsyncSession, arrival_id: UUID, now: datetime) -> bool:
    """True once, for the run that gets to announce it."""
    async with system_context(session):
        row = await repo.arrival(session, arrival_id, lock=True)
        if row is None or row.status != "published" or row.released_at > now:
            return False
        # Nothing to announce until there is stock; the first restock announces it.
        if row.quantity == 0:
            return False
        if row.announced_at is not None:
            return False
        row.announced_at = now
        await session.flush()
    return True


# --- reports and moderation ---------------------------------------------------------------------


async def report(session: AsyncSession, *, arrival_id: UUID, user_id: UUID, reason: str) -> None:
    async with system_context(session):
        row = await repo.arrival(session, arrival_id)
        if row is None or row.status != "published":
            raise NotFound("arrivals.not_found")
        if await repo.report_by(session, arrival_id, user_id) is None:
            session.add(
                ArrivalReport(
                    id=uuid7(), arrival_id=arrival_id, reporter_user_id=user_id, reason=reason
                )
            )
            await session.flush()


async def moderation_queue(
    session: AsyncSession, *, limit: int = 200
) -> list[tuple[Arrival, list[str]]]:
    """Reported arrivals, and hidden ones so that hiding can be undone."""
    async with system_context(session):
        reasons: dict[UUID, list[str]] = {}
        for arrival_id, reason in await repo.open_reports(session, limit=limit):
            reasons.setdefault(arrival_id, []).append(reason)
        rows = {r.id: r for r in await repo.by_ids(session, list(reasons))}
        hidden = await repo.hidden(session, limit=limit)
    reported = [(rows[i], why) for i, why in reasons.items() if i in rows]
    return reported + [(r, []) for r in hidden if r.id not in rows]


async def moderate(
    session: AsyncSession, *, arrival_id: UUID, action: str, reason: str | None, now: datetime
) -> None:
    async with system_context(session):
        row = await repo.arrival(session, arrival_id, lock=True)
        if row is None or row.status == "removed":
            raise NotFound("arrivals.not_found")
        if action == "hide":
            if not reason:
                raise AppError("arrivals.reason_required", status=422, title="Say why")
            row.status, row.ended_at, row.hidden_reason = "hidden", now, reason
        elif action == "restore":
            row.status, row.ended_at, row.hidden_reason = "published", None, None
        for item in await repo.open_reports_of(session, arrival_id):
            item.resolved_at = now
        await session.flush()
    # A drop hidden past its time was never announced; restoring it announces it.
    if action == "restore" and row.announced_at is None:
        await enqueue(
            session,
            ANNOUNCE,
            {"arrival_id": str(arrival_id)},
            available_at=max(row.released_at, now),
        )


# --- retention ---------------------------------------------------------------------------------


async def sweep(
    session: AsyncSession, *, keep_days: int, removed_days: int, now: datetime, limit: int = 200
) -> tuple[int, list[UUID]]:
    """Delete stale and removed arrivals and old alert records. Returns how many arrivals, and
    their photos for the caller to erase."""
    async with system_context(session):
        rows = await repo.stale(
            session,
            untouched_before=now - timedelta(days=keep_days),
            ended_before=now - timedelta(days=removed_days),
            limit=limit,
        )
        photos = [p for r in rows for p in r.photo_ids]
        for row in rows:
            await session.delete(row)
        await session.flush()
        await repo.delete_alerts_before(session, now - ALERT_KEEP)
        kept = await repo.photos_in_use(session, photos)
    return len(rows), sorted(set(photos) - kept)


__all__ = [
    "ANNOUNCE",
    "CATEGORY_KINDS",
    "CHANGED",
    "CONDITIONS",
    "PHOTO_PURPOSE",
    "Arrival",
    "Cursor",
    "Preferences",
    "availability",
    "browse",
    "by_ids",
    "claim_alert",
    "create",
    "find",
    "mark_announced",
    "moderate",
    "moderation_queue",
    "of_models",
    "of_shop",
    "preferences",
    "published",
    "remove",
    "report",
    "set_preferences",
    "set_watch",
    "sweep",
    "update",
    "upgrade_subscribers",
    "watch_counts",
    "watchers",
    "watches_of",
]
