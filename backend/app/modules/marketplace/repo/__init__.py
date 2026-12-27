from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.marketplace.models import DeviceListing, ListingReport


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
