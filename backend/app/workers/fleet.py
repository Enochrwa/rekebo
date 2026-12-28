"""Fleet composition (S21): who hears what, the Passport entry for confirmed work, and what the
hourly sweep closes."""

import hashlib
from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict
from app.db.rls import set_rls_context, system_context
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.devices import service as devices
from app.modules.fleet import service as fleet
from app.modules.geo import service as geo
from app.modules.notifications import service as notifications
from app.workers import marketplace as shop_notices
from app.workers import tradein

QUOTING_TIERS = tradein.OFFERING_TIERS
NOTIFY_SHOPS = 15


async def shop_of(session: AsyncSession, business_id: UUID) -> fleet.Shop:
    found = await tradein.shop_of(session, business_id)
    return fleet.Shop(business_id, found.district_id, found.category_ids)


async def check_award(session: AsyncSession, business_id: UUID, organisation_id: UUID) -> None:
    """The shop must still be fit to take work, and be somebody else's."""
    async with system_context(session):
        await set_rls_context(session, business_id=business_id)
        shop = await businesses.get_business(session, business_id)
        if shop.status != "active" or shop.verification_tier not in QUOTING_TIERS:
            raise Conflict("fleet.shop_unavailable")
        theirs = await businesses.member_ids(
            session, business_id, roles=("owner", "manager", "technician", "cashier")
        )
        for user_id in theirs:
            if await fleet.is_member(session, organisation_id, user_id):
                raise Conflict("fleet.own_request")


async def tell_organisation(
    session: AsyncSession,
    organisation_id: UUID,
    kind: str,
    request_id: UUID,
    *,
    dedupe: str,
) -> None:
    """Admins and managers: the people who can act on it."""
    async with system_context(session):
        for user_id in await fleet.writers_of(session, organisation_id):
            await notifications.notify_in_app(
                session,
                user_id=user_id,
                kind=kind,
                params={"organization_id": str(organisation_id), "request_id": str(request_id)},
                dedupe_key=f"{kind}:{dedupe}:{user_id}",
            )


async def tell_shop(
    session: AsyncSession, business_id: UUID, kind: str, request_id: UUID, *, dedupe: str
) -> None:
    await shop_notices.notify(session, business_id, kind, dedupe=dedupe, request_id=str(request_id))


async def announce(
    session: AsyncSession,
    *,
    request_id: UUID,
    category_ids: list[UUID],
    district_id: UUID,
    author_user_id: UUID,
) -> int:
    """Tell verified shops in the district that do this kind of work. Only ids travel."""
    async with system_context(session):
        wanted: list[UUID] = []
        for category_id in dict.fromkeys(category_ids):
            wanted += await catalog.with_ancestors(session, [category_id])
            wanted += await catalog.with_descendants(session, category_id)
        found = await businesses.request_candidates(
            session,
            category_ids=list(dict.fromkeys(wanted)),
            area_ids=await geo.area_ids_within(session, district_id),
            point=None,
            radius_m=0,
            limit=200,
        )
    # More shops may fit than are told: a different order per request, so it is not always the
    # ones that joined first.
    found = sorted(
        found, key=lambda c: hashlib.sha256(request_id.bytes + c.business_id.bytes).digest()
    )
    told = 0
    for candidate in found:
        if told >= NOTIFY_SHOPS:
            break
        if candidate.verification_tier not in QUOTING_TIERS:
            continue
        await set_rls_context(session, user_id=author_user_id)
        if await businesses.get_membership(
            session, user_id=author_user_id, business_id=candidate.business_id
        ):
            continue
        await tell_shop(
            session, candidate.business_id, "fleet.shop_new", request_id, dedupe=str(request_id)
        )
        told += 1
    await set_rls_context(session, user_id=author_user_id)
    return told


async def record_work(
    session: AsyncSession, ctx: devices.DevicesContext, work: list[fleet.Work], *, now: datetime
) -> None:
    """Confirmed work goes on each device's Passport, under the shop that did it."""
    for item in work:
        async with system_context(session):
            shop = await businesses.get_business(session, item.business_id)
        await devices.record_group_repair(
            session,
            ctx,
            device_id=item.device_id,
            job_ref=item.line_id,
            business_id=item.business_id,
            shop_tier=shop.verification_tier,
            warranty_days=item.warranty_days,
            confirmed=item.by_org,
            occurred_at=item.done_at,
            now=now,
        )


async def sweep(session: AsyncSession, ctx: devices.DevicesContext, *, now: datetime) -> int:
    """Close what ran out of time and say so. Requires the system context."""
    items = await fleet.due(session, now=now)
    for item in items:
        row = item.request
        if item.outcome == "expired":
            await tell_organisation(
                session, row.organization_id, "fleet.expired", row.id, dedupe=str(row.id)
            )
            for business_id in item.shops:
                await tell_shop(
                    session,
                    business_id,
                    "fleet.shop_closed",
                    row.id,
                    dedupe=f"{row.id}:{business_id}",
                )
            continue
        await record_work(session, ctx, item.work, now=now)
        for business_id in item.shops:
            await tell_shop(
                session,
                business_id,
                "fleet.shop_confirmed",
                row.id,
                dedupe=f"{row.id}:{now.date().isoformat()}",
            )
    return len(items)
