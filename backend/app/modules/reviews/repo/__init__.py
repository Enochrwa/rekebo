from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.reviews.models import Report, Review


async def get(session: AsyncSession, review_id: UUID, *, lock: bool = False) -> Review | None:
    query = select(Review).where(Review.id == review_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    return (await session.execute(query)).scalar_one_or_none()


async def by_ticket(session: AsyncSession, ticket_id: UUID) -> Review | None:
    return (
        await session.execute(select(Review).where(Review.ticket_id == ticket_id))
    ).scalar_one_or_none()


async def by_tickets(session: AsyncSession, ticket_ids: list[UUID]) -> dict[UUID, Review]:
    if not ticket_ids:
        return {}
    rows = await session.execute(select(Review).where(Review.ticket_id.in_(ticket_ids)))
    return {r.ticket_id: r for r in rows.scalars()}


async def page(
    session: AsyncSession,
    *,
    business_id: UUID,
    published_only: bool,
    before: UUID | None,
    limit: int,
) -> list[Review]:
    query = select(Review).where(Review.business_id == business_id)
    if published_only:
        query = query.where(Review.status == "published")
    if before:
        query = query.where(Review.id < before)
    rows = await session.execute(query.order_by(Review.id.desc()).limit(limit))
    return list(rows.scalars())


async def summaries(
    session: AsyncSession, business_ids: list[UUID]
) -> dict[UUID, tuple[int, float, dict[int, int]]]:
    """count, average, histogram of PUBLISHED reviews per shop."""
    if not business_ids:
        return {}
    rows = await session.execute(
        select(Review.business_id, Review.rating, func.count())
        .where(Review.business_id.in_(business_ids), Review.status == "published")
        .group_by(Review.business_id, Review.rating)
    )
    hist: dict[UUID, dict[int, int]] = {}
    for business_id, rating, n in rows.all():
        hist.setdefault(business_id, {})[int(rating)] = int(n)
    out: dict[UUID, tuple[int, float, dict[int, int]]] = {}
    for business_id, h in hist.items():
        count = sum(h.values())
        out[business_id] = (count, sum(r * n for r, n in h.items()) / count, h)
    return out


async def unanswered(session: AsyncSession, business_id: UUID) -> int:
    rows = await session.execute(
        select(func.count())
        .select_from(Review)
        .where(
            Review.business_id == business_id,
            Review.status == "published",
            Review.reply_text.is_(None),
        )
    )
    return int(rows.scalar_one())


async def get_report(
    session: AsyncSession, report_id: UUID, *, lock: bool = False
) -> Report | None:
    query = select(Report).where(Report.id == report_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    return (await session.execute(query)).scalar_one_or_none()


async def report_exists(
    session: AsyncSession, reporter: UUID, subject_type: str, subject_id: UUID
) -> bool:
    rows = await session.execute(
        select(func.count())
        .select_from(Report)
        .where(
            Report.reporter_user_id == reporter,
            Report.subject_type == subject_type,
            Report.subject_id == subject_id,
        )
    )
    return int(rows.scalar_one()) > 0


async def report_page(
    session: AsyncSession,
    *,
    subjects: tuple[str, ...],
    status: str | None,
    before: UUID | None,
    limit: int,
) -> list[Report]:
    query = select(Report).where(Report.subject_type.in_(subjects))
    if status:
        query = query.where(Report.status == status)
    if before:
        query = query.where(Report.id < before)
    rows = await session.execute(query.order_by(Report.id.desc()).limit(limit))
    return list(rows.scalars())


async def open_subjects(session: AsyncSession, subject_type: str, ids: list[UUID]) -> set[UUID]:
    if not ids:
        return set()
    rows = await session.execute(
        select(Report.subject_id).where(
            Report.subject_type == subject_type,
            Report.status == "open",
            Report.subject_id.in_(ids),
        )
    )
    return set(rows.scalars())


async def open_report_count(session: AsyncSession, subjects: tuple[str, ...]) -> int:
    rows = await session.execute(
        select(func.count())
        .select_from(Report)
        .where(Report.status == "open", Report.subject_type.in_(subjects))
    )
    return int(rows.scalar_one())


async def platform_stats(session: AsyncSession, since: datetime) -> dict[str, object]:
    rows = await session.execute(
        select(func.count(), func.avg(Review.rating))
        .select_from(Review)
        .where(Review.created_at >= since)
    )
    count, avg = rows.one()
    return {"reviews": int(count), "average_rating": float(avg) if avg is not None else None}
