"""Second-Life II composition (S20): who hears about a trade-in, which shops may, what a device
is worth here, and what the hourly sweep closes."""

from dataclasses import asdict
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.rls import set_rls_context, system_context
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.geo import service as geo
from app.modules.marketplace import service as marketplace
from app.modules.notifications import service as notifications
from app.workers import marketplace as shop_notices

tradein = marketplace.tradein
valuation = marketplace.valuation
OFFERING_TIERS = ("verified", "trusted")
NOTIFY_SHOPS = 10


async def tell_owner(
    session: AsyncSession, user_id: UUID | None, kind: str, trade_in_id: UUID, *, dedupe: str
) -> None:
    if user_id is None:
        return
    async with system_context(session):
        await notifications.notify_in_app(
            session,
            user_id=user_id,
            kind=kind,
            params={"trade_in_id": str(trade_in_id)},
            dedupe_key=f"{kind}:{dedupe}",
        )


async def tell_shop(
    session: AsyncSession, business_id: UUID, kind: str, trade_in_id: UUID, *, dedupe: str
) -> None:
    await shop_notices.notify(
        session, business_id, kind, dedupe=dedupe, trade_in_id=str(trade_in_id)
    )


async def shop_of(session: AsyncSession, business_id: UUID) -> marketplace.tradein.Shop:
    """The acting shop's district and kinds of work (its own categories, broader and narrower)."""
    shop = await businesses.get_business(session, business_id)
    mine = await businesses.category_ids(session, business_id)
    wide = set(await catalog.with_ancestors(session, mine))
    for category_id in mine:
        wide.update(await catalog.with_descendants(session, category_id))
    return tradein.Shop(
        business_id, await geo.district_id_of(session, shop.admin_area_id), tuple(wide)
    )


async def announce(
    session: AsyncSession,
    *,
    trade_in_id: UUID,
    category_id: UUID,
    district_id: UUID,
    target_business_id: UUID | None,
    owner_user_id: UUID,
) -> int:
    """Tell the shops that may answer. Only ids travel."""
    if target_business_id is not None:
        chosen = [target_business_id]
    else:
        async with system_context(session):
            categories = list(
                dict.fromkeys(
                    await catalog.with_ancestors(session, [category_id])
                    + await catalog.with_descendants(session, category_id)
                )
            )
            found = await businesses.request_candidates(
                session,
                category_ids=categories,
                area_ids=await geo.area_ids_within(session, district_id),
                point=None,
                radius_m=0,
                limit=200,
            )
        chosen = [c.business_id for c in found if c.verification_tier in OFFERING_TIERS]
    told = 0
    for business_id in chosen:
        if told >= NOTIFY_SHOPS:
            break
        await set_rls_context(session, user_id=owner_user_id)
        if await businesses.get_membership(session, user_id=owner_user_id, business_id=business_id):
            continue
        await tell_shop(
            session, business_id, "tradein.shop_new", trade_in_id, dedupe=str(trade_in_id)
        )
        told += 1
    await set_rls_context(session, user_id=owner_user_id)
    return told


async def device_value(
    session: AsyncSession,
    *,
    model_id: UUID | None,
    grade: str | None,
    now: datetime,
    exclude_device: UUID | None = None,
) -> dict[str, Any]:
    """Ranges with their confidence and date (value-v1). Always an estimate, never a price."""
    out: dict[str, Any] = {
        "state": "no_model",
        "truth_label": "estimated",
        "method": "value-v1",
        "as_of": now.date(),
        "grade": grade,
        "resale": None,
        "trade_in": None,
        "history": [],
        "minimum_observations": valuation.MIN_OBSERVATIONS,
    }
    if model_id is None:
        return out
    seen = await marketplace.price_observations(
        session, model_id, now=now, exclude_device=exclude_device
    )
    resale = [o for o in seen if o.kind != "trade"]
    for name, rows in (("resale", resale), ("trade_in", [o for o in seen if o.kind == "trade"])):
        found = valuation.estimate(rows, grade=grade, asof=now)
        out[name] = asdict(found) if found else None
    for point in valuation.month_points(now):
        then = valuation.estimate(resale, grade=grade, asof=point)
        if then:
            out["history"].append(
                {"on": point.date(), "low": then.low, "mid": then.mid, "high": then.high}
            )
    out["state"] = "ok" if out["resale"] or out["trade_in"] else "not_enough_data"
    return out


async def sweep(session: AsyncSession, *, now: datetime) -> int:
    """Close what ran out of time or moved on, and say so. Requires the system context."""
    items = await tradein.due(session, now=now)
    for item in items:
        row = item.row
        if item.outcome == "taken":
            holder = item.new_holder or ""
            by_shop = False
            if holder.startswith("u:") and item.shops:
                user_id = UUID(holder[2:])
                await set_rls_context(session, user_id=user_id)
                by_shop = bool(
                    await businesses.get_membership(
                        session, user_id=user_id, business_id=item.shops[0]
                    )
                )
            await tradein.settle_taken(session, item, by_the_shop=by_shop, now=now)
        kind = "tradein.completed" if row.status == "completed" else "tradein.closed"
        await tell_owner(session, row.user_id, kind, row.id, dedupe=f"{row.id}:{row.status}")
        if row.status != "completed":
            for business_id in item.shops:
                await tell_shop(
                    session,
                    business_id,
                    "tradein.shop_closed",
                    row.id,
                    dedupe=f"{row.id}:{business_id}",
                )
    return len(items)
