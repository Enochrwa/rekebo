"""Telling people about arrivals (S30-03 to S30-06). Kept in the worker layer because it joins
arrivals, social, shops, devices, intelligence and notifications.

Announcing walks three groups in turn, in batches: people who asked to be told about a drop,
then followers, then owners of an older model who switched suggestions on. One person hears
about one arrival once."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.outbox import enqueue
from app.db.rls import system_context
from app.modules.arrivals import service as arrivals
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.devices import service as devices
from app.modules.intelligence import service as intelligence
from app.modules.media import service as media
from app.modules.notifications import service as notifications
from app.modules.social import service as social

BATCH = 100
PHASES = ("reminders", "followers", "upgrades")


@dataclass(frozen=True)
class OwnedDevice:
    id: UUID
    name: str


async def _newer_models(session: AsyncSession, user_id: UUID) -> dict[UUID, OwnedDevice]:
    """Device model id -> the person's older device it would replace. "Newer" needs a published
    release year for both, same brand and same category; without one we say nothing."""
    async with system_context(session):
        mine = await devices.mine(session, f"u:{user_id}", before=None, limit=50)
    owned = [d for d, _ in mine if d.status == "active" and d.model_id]
    if not owned:
        return {}
    profiles = await intelligence.published_profiles(session)
    years = {p.model_id: p.release_year for p in profiles if p.release_year}
    models = await devices.models_by_id(session, list(years)) if years else {}
    out: dict[UUID, OwnedDevice] = {}
    for device in owned:
        old = models.get(device.model_id) if device.model_id else None
        if old is None:
            continue
        for model in models.values():
            if (
                model.category_id == old.category_id
                and model.brand.casefold() == old.brand.casefold()
                and years[model.id] > years[old.id]
            ):
                out.setdefault(model.id, OwnedDevice(device.id, f"{old.brand} {old.name}"))
    return out


async def upgrade_matches(
    session: AsyncSession, user_id: UUID, *, now: datetime
) -> list[tuple[OwnedDevice, arrivals.Arrival]]:
    newer = await _newer_models(session, user_id)
    if not newer:
        return []
    rows = await arrivals.of_models(session, list(newer), now=now)
    return [(newer[r.device_model_id], r) for r in rows if r.device_model_id in newer]


async def _tell(
    session: AsyncSession,
    *,
    user_id: UUID,
    row: arrivals.Arrival,
    reason: str,
    shop_name: str,
    now: datetime,
    push: bool,
    push_after: datetime | None = None,
    extra: dict[str, object] | None = None,
) -> None:
    if not await arrivals.claim_alert(session, user_id=user_id, row=row, reason=reason, now=now):
        return
    again = f":{now.date().isoformat()}" if reason in ("restock", "price_drop") else ""
    async with system_context(session):
        await notifications.notify_in_app(
            session,
            user_id=user_id,
            kind=f"arrival.{reason}",
            params={
                "arrival_id": str(row.id),
                "shop": shop_name,
                "title": row.title,
                **(extra or {}),
            },
            dedupe_key=f"arrival:{reason}:{row.id}:{user_id}{again}",
            push=push,
            push_after=push_after,
        )


async def _sellable(
    session: AsyncSession, arrival_id: UUID, now: datetime
) -> tuple[arrivals.Arrival, str] | None:
    row = await arrivals.find(session, arrival_id)
    if row is None or row.status != "published" or row.released_at > now or row.quantity == 0:
        return None
    shop = await businesses.get_business(session, row.business_id)
    if shop.status != "active" or shop.verification_tier not in social.POSTING_TIERS:
        return None
    return row, shop.name


def _next_phase(phase: str) -> str | None:
    i = PHASES.index(phase)
    return PHASES[i + 1] if i + 1 < len(PHASES) else None


async def announce(
    session: AsyncSession,
    *,
    arrival_id: UUID,
    phase: str | None,
    after: UUID | None,
    now: datetime,
) -> None:
    if phase is None:
        # A moved drop or a replayed event ends here.
        if not await arrivals.mark_announced(session, arrival_id, now):
            return
        phase = PHASES[0]
    found = await _sellable(session, arrival_id, now)
    if found is None:
        return
    row, shop_name = found
    people: list[UUID] = []
    if phase == "reminders":
        people = await arrivals.watchers(session, row.id, "reminder", after=after, limit=BATCH)
        for user_id in people:
            await _tell(
                session,
                user_id=user_id,
                row=row,
                reason="drop",
                shop_name=shop_name,
                now=now,
                push=True,
            )
    elif phase == "followers":
        # A follow is not consent to be messaged: no push unless asked for, and never at night.
        night_end = notifications.marketing.night_ends_at(now)
        audience = await social.alert_audience(
            session,
            shop_id=row.business_id,
            category_ids=await catalog.with_ancestors(session, [row.category_id]),
            model_id=row.device_model_id,
            after=after,
            limit=BATCH,
        )
        people = [user_id for user_id, _ in audience]
        for user_id, muted in audience:
            wanted = await arrivals.preferences(session, user_id)
            if muted or not wanted.follow_alerts:
                continue
            await _tell(
                session,
                user_id=user_id,
                row=row,
                reason="new",
                shop_name=shop_name,
                now=now,
                push=wanted.push_new,
                push_after=night_end,
            )
    elif row.device_model_id:
        people = await arrivals.upgrade_subscribers(session, after=after, limit=BATCH)
        for user_id in people:
            older = (await _newer_models(session, user_id)).get(row.device_model_id)
            if older:
                await _tell(
                    session,
                    user_id=user_id,
                    row=row,
                    reason="upgrade",
                    shop_name=shop_name,
                    now=now,
                    push=False,
                    extra={"device_id": str(older.id)},
                )
    if len(people) == BATCH:
        next_step = {"phase": phase, "after": str(people[-1])}
    elif following := _next_phase(phase):
        next_step = {"phase": following}
    else:
        return
    await enqueue(session, arrivals.ANNOUNCE, {"arrival_id": str(row.id), **next_step})


async def changed(
    session: AsyncSession, *, arrival_id: UUID, reason: str, after: UUID | None, now: datetime
) -> None:
    """Restocked or cheaper: the people who saved it asked to hear."""
    found = await _sellable(session, arrival_id, now)
    if found is None:
        return
    row, shop_name = found
    if reason == "price_drop" and row.previous_price is None:  # raised again meanwhile
        return
    people = await arrivals.watchers(session, row.id, "saved", after=after, limit=BATCH)
    for user_id in people:
        await _tell(
            session,
            user_id=user_id,
            row=row,
            reason=reason,
            shop_name=shop_name,
            now=now,
            push=True,
        )
    if len(people) == BATCH:
        await enqueue(
            session,
            arrivals.CHANGED,
            {"arrival_id": str(row.id), "reason": reason, "after": str(people[-1])},
        )


async def sweep(
    session: AsyncSession, media_ctx: media.MediaContext, settings: Settings, *, now: datetime
) -> int:
    removed, photos = await arrivals.sweep(
        session,
        keep_days=settings.arrival_retention_days,
        removed_days=settings.arrival_removed_retention_days,
        now=now,
    )
    await media.delete_assets(session, media_ctx, photos)
    return removed
