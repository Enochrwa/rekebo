from datetime import datetime
from uuid import UUID

from sqlalchemy import Text, cast, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.quotes.models import Quote, QuoteLine, QuoteSnapshot

LIVE = ("draft", "sent")


async def get(session: AsyncSession, quote_id: UUID, *, lock: bool = False) -> Quote | None:
    query = select(Quote).where(Quote.id == quote_id)
    if lock:
        # populate_existing: a row read before the lock was taken must not be served stale.
        query = query.with_for_update().execution_options(populate_existing=True)
    return (await session.execute(query)).scalar_one_or_none()


async def lines(session: AsyncSession, quote_ids: list[UUID]) -> dict[UUID, list[QuoteLine]]:
    out: dict[UUID, list[QuoteLine]] = {q: [] for q in quote_ids}
    if not quote_ids:
        return out
    rows = await session.execute(
        select(QuoteLine)
        .where(QuoteLine.quote_id.in_(quote_ids))
        .order_by(QuoteLine.quote_id, QuoteLine.position)
    )
    for line in rows.scalars():
        out[line.quote_id].append(line)
    return out


async def replace_lines(session: AsyncSession, quote: Quote, new_lines: list[QuoteLine]) -> None:
    await session.execute(delete(QuoteLine).where(QuoteLine.quote_id == quote.id))
    session.add_all(new_lines)
    await session.flush()


async def for_request(
    session: AsyncSession, request_id: UUID, *, statuses: tuple[str, ...] | None = None
) -> list[Quote]:
    query = select(Quote).where(Quote.request_id == request_id)
    if statuses:
        query = query.where(Quote.status.in_(statuses))
    rows = await session.execute(query.order_by(Quote.created_at, Quote.id))
    return list(rows.scalars())


async def live_for_shop(
    session: AsyncSession, *, request_id: UUID, business_id: UUID, status: str
) -> Quote | None:
    rows = await session.execute(
        select(Quote).where(
            Quote.request_id == request_id,
            Quote.business_id == business_id,
            Quote.status == status,
        )
    )
    return rows.scalar_one_or_none()


async def shop_page(
    session: AsyncSession,
    *,
    business_id: UUID,
    status: str | None,
    request_id: UUID | None,
    before: UUID | None,
    limit: int,
) -> list[Quote]:
    query = select(Quote).where(Quote.business_id == business_id)
    if status:
        query = query.where(Quote.status == status)
    if request_id:
        query = query.where(Quote.request_id == request_id)
    if before:
        query = query.where(Quote.id < before)
    rows = await session.execute(query.order_by(Quote.id.desc()).limit(limit))
    return list(rows.scalars())


async def count_sent_since(session: AsyncSession, business_id: UUID, since: datetime) -> int:
    rows = await session.execute(
        select(func.count())
        .select_from(Quote)
        .where(Quote.business_id == business_id, Quote.sent_at >= since)
    )
    return int(rows.scalar_one())


async def counts_for_requests(
    session: AsyncSession, request_ids: list[UUID]
) -> dict[UUID, tuple[int, UUID | None]]:
    """(number of quotes the customer can see, approved quote id) per request."""
    out: dict[UUID, tuple[int, UUID | None]] = {r: (0, None) for r in request_ids}
    if not request_ids:
        return out
    rows = await session.execute(
        select(
            Quote.request_id,
            func.count(),
            func.max(cast(Quote.id, Text)).filter(Quote.status == "approved"),
        )
        .where(Quote.request_id.in_(request_ids), Quote.status != "draft")
        .group_by(Quote.request_id)
    )
    for request_id, count, approved in rows.all():
        out[request_id] = (int(count), UUID(approved) if approved else None)
    return out


async def approved_snapshots_count(
    session: AsyncSession, business_ids: list[UUID], since: datetime
) -> dict[UUID, int]:
    if not business_ids:
        return {}
    rows = await session.execute(
        select(QuoteSnapshot.business_id, func.count())
        .where(QuoteSnapshot.business_id.in_(business_ids), QuoteSnapshot.approved_at >= since)
        .group_by(QuoteSnapshot.business_id)
    )
    return {r[0]: int(r[1]) for r in rows.all()}


async def snapshot_for_quote(session: AsyncSession, quote_id: UUID) -> QuoteSnapshot | None:
    rows = await session.execute(select(QuoteSnapshot).where(QuoteSnapshot.quote_id == quote_id))
    return rows.scalar_one_or_none()


async def prior_approval_with_shop(
    session: AsyncSession,
    *,
    customer_ref: str,
    business_id: UUID,
    since: datetime,
    before: datetime | None = None,
) -> bool:
    """Whether the customer approved this shop before. Only the audit of snapshots written before
    S18 uses it: new approvals ask for a completed job."""
    rows = await session.execute(
        select(func.count())
        .select_from(QuoteSnapshot)
        .where(
            QuoteSnapshot.business_id == business_id,
            QuoteSnapshot.approved_by_ref == customer_ref,
            QuoteSnapshot.approved_at >= since,
            *([] if before is None else [QuoteSnapshot.approved_at < before]),
        )
    )
    return int(rows.scalar_one()) > 0


async def audit_rows(
    session: AsyncSession, *, since: datetime, limit: int
) -> list[tuple[QuoteSnapshot, bool, str]]:
    rows = await session.execute(
        select(QuoteSnapshot, Quote.walk_in, Quote.customer_ref)
        .join(Quote, Quote.id == QuoteSnapshot.quote_id)
        .where(QuoteSnapshot.approved_at >= since)
        .order_by(QuoteSnapshot.approved_at.desc())
        .limit(limit)
    )
    return [(s, walk_in, ref) for s, walk_in, ref in rows.all()]


async def close_others(
    session: AsyncSession, *, request_id: UUID, keep: UUID, now: datetime
) -> list[Quote]:
    """Every other sent quote of a request becomes `not_chosen`; returns them for notifying."""
    others = (
        (
            await session.execute(
                select(Quote)
                .where(Quote.request_id == request_id, Quote.id != keep, Quote.status == "sent")
                .with_for_update()
            )
        )
        .scalars()
        .all()
    )
    for q in others:
        q.status = "not_chosen"
        q.decided_at = now
    await session.flush()
    return list(others)


async def expire_due(session: AsyncSession, now: datetime) -> list[Quote]:
    due = (
        (
            await session.execute(
                select(Quote)
                .where(Quote.status == "sent", Quote.valid_until <= now)
                .with_for_update(skip_locked=True)
            )
        )
        .scalars()
        .all()
    )
    for q in due:
        q.status = "expired"
        q.decided_at = now
    await session.flush()
    return list(due)


async def withdraw_open_for_request(
    session: AsyncSession, request_id: UUID, now: datetime
) -> list[Quote]:
    open_quotes = (
        (
            await session.execute(
                select(Quote)
                .where(Quote.request_id == request_id, Quote.status.in_(LIVE))
                .with_for_update()
            )
        )
        .scalars()
        .all()
    )
    for q in open_quotes:
        q.status = "withdrawn"
        q.decided_at = now
    await session.flush()
    return list(open_quotes)


async def claim(session: AsyncSession, *, guest_ref: str, user_ref: str) -> int:
    result = await session.execute(
        update(Quote).where(Quote.customer_ref == guest_ref).values(customer_ref=user_ref)
    )
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


async def first_quote_seconds(
    session: AsyncSession, since: datetime
) -> tuple[int, float | None, float | None, int]:
    """(requests with a sent quote, median seconds to first, p90 seconds to first, quotes)."""
    first = (
        select(Quote.request_id, func.min(Quote.sent_after_seconds).label("s"))
        .where(
            Quote.sent_at >= since,
            Quote.sent_after_seconds.is_not(None),
            Quote.walk_in.is_(False),  # a counter visit says nothing about how fast shops answer
        )
        .group_by(Quote.request_id)
        .subquery()
    )
    row = (
        await session.execute(
            select(
                func.count(),
                func.percentile_cont(0.5).within_group(first.c.s),
                func.percentile_cont(0.9).within_group(first.c.s),
            ).select_from(first)
        )
    ).one()
    total = (
        await session.execute(select(func.count()).select_from(Quote).where(Quote.sent_at >= since))
    ).scalar_one()
    return int(row[0]), row[1], row[2], int(total)


async def quotes_per_request(session: AsyncSession, since: datetime) -> list[int]:
    rows = await session.execute(
        select(func.count())
        .where(Quote.sent_at >= since, Quote.walk_in.is_(False))
        .group_by(Quote.request_id)
    )
    return [int(r[0]) for r in rows.all()]


async def status_counts(session: AsyncSession, since: datetime) -> dict[str, int]:
    rows = await session.execute(
        select(Quote.status, func.count()).where(Quote.sent_at >= since).group_by(Quote.status)
    )
    return {r[0]: int(r[1]) for r in rows.all()}


async def shop_status_counts(
    session: AsyncSession, business_id: UUID, since: datetime
) -> dict[str, int]:
    rows = await session.execute(
        select(Quote.status, func.count())
        .where(Quote.business_id == business_id, Quote.sent_at >= since)
        .group_by(Quote.status)
    )
    return {r[0]: int(r[1]) for r in rows.all()}


async def shop_sent_count(session: AsyncSession, business_id: UUID) -> int:
    rows = await session.execute(
        select(func.count())
        .select_from(Quote)
        .where(Quote.business_id == business_id, Quote.status == "sent")
    )
    return int(rows.scalar_one())
