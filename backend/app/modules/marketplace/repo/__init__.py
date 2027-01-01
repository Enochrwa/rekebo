from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, func, or_, select, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.marketplace.models import DeviceListing, ListingReport, TradeIn, TradeInOffer


async def get(
    session: AsyncSession, listing_id: UUID, *, lock: bool = False
) -> DeviceListing | None:
    query = select(DeviceListing).where(DeviceListing.id == listing_id)
    if lock:
        query = query.with_for_update()
    return (await session.execute(query)).scalar_one_or_none()


async def of_business(
    session: AsyncSession,
    business_id: UUID,
    *,
    status: str | None,
    before: UUID | None,
    limit: int,
) -> list[DeviceListing]:
    query = select(DeviceListing).where(DeviceListing.business_id == business_id)
    if status:
        query = query.where(DeviceListing.status == status)
    if before:
        query = query.where(DeviceListing.id < before)
    query = query.order_by(DeviceListing.id.desc()).limit(limit)
    return list((await session.execute(query)).scalars())


async def open_count(session: AsyncSession, business_id: UUID) -> int:
    query = select(func.count()).where(
        DeviceListing.business_id == business_id,
        DeviceListing.status.in_(("draft", "published")),
    )
    return int((await session.execute(query)).scalar_one())


async def followed(
    session: AsyncSession,
    *,
    confirmed_after: datetime,
    shop_ids: list[UUID],
    category_ids: list[UUID],
    model_ids: list[UUID],
    before: tuple[datetime, UUID] | None,
    limit: int,
) -> list[DeviceListing]:
    matches = []
    if shop_ids:
        matches.append(DeviceListing.business_id.in_(shop_ids))
    if category_ids:
        matches.append(DeviceListing.category_id.in_(category_ids))
    if model_ids:
        matches.append(DeviceListing.device_model_id.in_(model_ids))
    if not matches:
        return []
    query = select(DeviceListing).where(
        DeviceListing.status == "published",
        DeviceListing.hidden_at.is_(None),
        DeviceListing.confirmed_at > confirmed_after,
        DeviceListing.published_at.is_not(None),
        or_(*matches),
    )
    if before:
        query = query.where(tuple_(DeviceListing.published_at, DeviceListing.id) < before)
    rows = await session.execute(
        query.order_by(DeviceListing.published_at.desc(), DeviceListing.id.desc()).limit(limit)
    )
    return list(rows.scalars())


async def browse(
    session: AsyncSession,
    *,
    confirmed_after: datetime,
    category_id: UUID | None,
    district_id: UUID | None,
    grades: tuple[str, ...],
    max_price: int | None,
    q: str | None,
    inspected_only: bool,
    before: UUID | None,
    limit: int,
) -> list[DeviceListing]:
    query = select(DeviceListing).where(
        DeviceListing.status == "published",
        DeviceListing.hidden_at.is_(None),
        DeviceListing.confirmed_at > confirmed_after,
    )
    if category_id:
        query = query.where(DeviceListing.category_id == category_id)
    if district_id:
        query = query.where(DeviceListing.district_id == district_id)
    if grades:
        # An inspection, when there is one, is what the grade filter goes by.
        shown = func.coalesce(DeviceListing.inspected_grade, DeviceListing.declared_grade)
        query = query.where(shown.in_(grades))
    if max_price:
        query = query.where(DeviceListing.price <= max_price)
    if q:
        query = query.where(DeviceListing.title.icontains(q, autoescape=True))
    if inspected_only:
        query = query.where(DeviceListing.inspected_grade.is_not(None))
    if before:
        query = query.where(DeviceListing.id < before)
    query = query.order_by(DeviceListing.id.desc()).limit(limit)
    return list((await session.execute(query)).scalars())


async def open_reports(session: AsyncSession, listing_ids: list[UUID]) -> dict[UUID, list[str]]:
    query = (
        select(ListingReport.listing_id, ListingReport.reason)
        .where(ListingReport.listing_id.in_(listing_ids), ListingReport.resolved_at.is_(None))
        .order_by(ListingReport.id)
    )
    out: dict[UUID, list[str]] = {}
    for listing_id, reason in await session.execute(query):
        out.setdefault(listing_id, []).append(reason)
    return out


async def resolve_reports(session: AsyncSession, listing_id: UUID, now: datetime) -> None:
    await session.execute(
        update(ListingReport)
        .where(ListingReport.listing_id == listing_id, ListingReport.resolved_at.is_(None))
        .values(resolved_at=now)
    )


async def moderation_queue(
    session: AsyncSession, *, state: str, before: UUID | None, limit: int
) -> list[DeviceListing]:
    if state == "hidden":
        query = select(DeviceListing).where(DeviceListing.hidden_at.is_not(None))
    else:
        reported = select(ListingReport.listing_id).where(ListingReport.resolved_at.is_(None))
        query = select(DeviceListing).where(DeviceListing.id.in_(reported))
    if before:
        query = query.where(DeviceListing.id < before)
    query = query.order_by(DeviceListing.id.desc()).limit(limit)
    return list((await session.execute(query)).scalars())


async def counts(session: AsyncSession) -> tuple[int, int]:
    query = select(DeviceListing.status, func.count()).group_by(DeviceListing.status)
    found = {status: int(n) for status, n in await session.execute(query)}
    return found.get("published", 0), found.get("sold", 0)


async def sold_transfer_ids(session: AsyncSession) -> list[UUID]:
    query = select(DeviceListing.transfer_id).where(
        DeviceListing.status == "sold", DeviceListing.transfer_id.is_not(None)
    )
    return [t for t in (await session.execute(query)).scalars() if t]


async def quiet(session: AsyncSession, *, confirmed_before: datetime) -> list[tuple[UUID, int]]:
    query = (
        select(DeviceListing.business_id, func.count())
        .where(
            DeviceListing.status == "published",
            DeviceListing.confirmed_at <= confirmed_before,
        )
        .group_by(DeviceListing.business_id)
    )
    return [(b, int(n)) for b, n in await session.execute(query)]


# --- prices seen (value tracker) --------------------------------------------------------------


async def priced_listings(
    session: AsyncSession, model_id: UUID, *, since: datetime, fresh_after: datetime
) -> list[DeviceListing]:
    """Sold, or still for sale and confirmed lately. Reported (hidden) listings never count."""
    query = (
        select(DeviceListing)
        .where(
            DeviceListing.device_model_id == model_id,
            DeviceListing.hidden_at.is_(None),
            or_(
                and_(DeviceListing.status == "sold", DeviceListing.sold_at > since),
                and_(
                    DeviceListing.status == "published",
                    DeviceListing.confirmed_at > fresh_after,
                ),
            ),
        )
        .order_by(DeviceListing.id.desc())
        .limit(500)
    )
    return list((await session.execute(query)).scalars())


async def completed_trade_ins(
    session: AsyncSession, model_id: UUID, *, since: datetime
) -> list[tuple[TradeIn, TradeInOffer]]:
    query = (
        select(TradeIn, TradeInOffer)
        .join(TradeInOffer, TradeInOffer.id == TradeIn.accepted_offer_id)
        .where(
            TradeIn.device_model_id == model_id,
            TradeIn.status == "completed",
            TradeIn.completed_at > since,
        )
        .order_by(TradeIn.id.desc())
        .limit(500)
    )
    return [(t, o) for t, o in await session.execute(query)]


# --- trade-ins --------------------------------------------------------------------------------


async def trade_in(
    session: AsyncSession, trade_in_id: UUID, *, lock: bool = False
) -> TradeIn | None:
    query = select(TradeIn).where(TradeIn.id == trade_in_id)
    if lock:
        query = query.with_for_update()
    return (await session.execute(query)).scalar_one_or_none()


async def trade_ins_of(
    session: AsyncSession, owner_ref: str, *, before: UUID | None, limit: int
) -> list[TradeIn]:
    query = select(TradeIn).where(TradeIn.owner_ref == owner_ref)
    if before:
        query = query.where(TradeIn.id < before)
    return list((await session.execute(query.order_by(TradeIn.id.desc()).limit(limit))).scalars())


async def trade_in_counts(
    session: AsyncSession, owner_ref: str, *, since: datetime
) -> tuple[int, int]:
    """(still running, started since `since`)."""
    query = select(
        func.count().filter(TradeIn.status.in_(("open", "accepted"))),
        func.count().filter(TradeIn.created_at > since),
    ).where(TradeIn.owner_ref == owner_ref)
    live, recent = (await session.execute(query)).one()
    return int(live), int(recent)


async def board(
    session: AsyncSession,
    *,
    district_id: UUID | None,
    category_ids: list[UUID],
    listing_ids_of: UUID,
    now: datetime,
    before: UUID | None,
    limit: int,
) -> list[TradeIn]:
    """Open trade-ins a shop may answer: near it in its kind of work, or aimed at its stock."""
    aimed = select(DeviceListing.id).where(DeviceListing.business_id == listing_ids_of)
    local = and_(
        TradeIn.target_listing_id.is_(None),
        TradeIn.district_id == district_id,
        TradeIn.category_id.in_(category_ids),
    )
    query = select(TradeIn).where(
        TradeIn.status == "open",
        TradeIn.expires_at > now,
        or_(local, TradeIn.target_listing_id.in_(aimed)),
    )
    if before:
        query = query.where(TradeIn.id < before)
    return list((await session.execute(query.order_by(TradeIn.id.desc()).limit(limit))).scalars())


async def answered_by(
    session: AsyncSession, business_id: UUID, *, before: UUID | None, limit: int
) -> list[TradeIn]:
    mine = select(TradeInOffer.trade_in_id).where(
        TradeInOffer.business_id == business_id, TradeInOffer.status != "withdrawn"
    )
    query = select(TradeIn).where(TradeIn.id.in_(mine))
    if before:
        query = query.where(TradeIn.id < before)
    return list((await session.execute(query.order_by(TradeIn.id.desc()).limit(limit))).scalars())


async def offers_of(session: AsyncSession, trade_in_ids: list[UUID]) -> list[TradeInOffer]:
    query = (
        select(TradeInOffer)
        .where(TradeInOffer.trade_in_id.in_(trade_in_ids))
        .order_by(TradeInOffer.id)
    )
    return list((await session.execute(query)).scalars())


async def lapsing(session: AsyncSession) -> list[TradeIn]:
    query = (
        select(TradeIn)
        .where(TradeIn.status.in_(("open", "accepted")))
        .order_by(TradeIn.expires_at)
        .limit(500)
        .with_for_update(skip_locked=True)
    )
    return list((await session.execute(query)).scalars())


async def completed_count(session: AsyncSession) -> int:
    query = select(func.count()).where(TradeIn.status == "completed")
    return int((await session.execute(query)).scalar_one())
