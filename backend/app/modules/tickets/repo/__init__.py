from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.tickets.models import (
    ACTIVE_STATUSES,
    Ticket,
    TicketEvent,
    TicketMedia,
)

NOT_READY = ("quote_approved", "received", "diagnosed", "parts_ordered", "repaired", "tested")


async def get(session: AsyncSession, ticket_id: UUID, *, lock: bool = False) -> Ticket | None:
    query = select(Ticket).where(Ticket.id == ticket_id)
    if lock:
        # populate_existing: a row read before the lock was taken must not be served stale.
        query = query.with_for_update().execution_options(populate_existing=True)
    return (await session.execute(query)).scalar_one_or_none()


async def by_code(session: AsyncSession, code: str) -> Ticket | None:
    return (
        await session.execute(select(Ticket).where(Ticket.public_code == code))
    ).scalar_one_or_none()


async def by_quote(session: AsyncSession, quote_id: UUID) -> Ticket | None:
    return (
        await session.execute(select(Ticket).where(Ticket.quote_id == quote_id))
    ).scalar_one_or_none()


async def by_request(session: AsyncSession, request_id: UUID) -> Ticket | None:
    return (
        await session.execute(select(Ticket).where(Ticket.request_id == request_id))
    ).scalar_one_or_none()


async def by_requests(session: AsyncSession, request_ids: list[UUID]) -> dict[UUID, Ticket]:
    if not request_ids:
        return {}
    rows = await session.execute(select(Ticket).where(Ticket.request_id.in_(request_ids)))
    return {t.request_id: t for t in rows.scalars()}


async def collected_page(session: AsyncSession, *, after: UUID | None, limit: int) -> list[Ticket]:
    query = select(Ticket).where(Ticket.status == "collected")
    if after:
        query = query.where(Ticket.id > after)
    rows = await session.execute(query.order_by(Ticket.id).limit(limit))
    return list(rows.scalars())


async def shop_page(
    session: AsyncSession,
    *,
    business_id: UUID,
    statuses: tuple[str, ...] | None,
    before: UUID | None,
    limit: int,
) -> list[Ticket]:
    query = select(Ticket).where(Ticket.business_id == business_id)
    if statuses:
        query = query.where(Ticket.status.in_(statuses))
    if before:
        query = query.where(Ticket.id < before)
    rows = await session.execute(query.order_by(Ticket.id.desc()).limit(limit))
    return list(rows.scalars())


async def mine(
    session: AsyncSession, customer_ref: str, *, before: UUID | None, limit: int
) -> list[Ticket]:
    query = select(Ticket).where(Ticket.customer_ref == customer_ref)
    if before:
        query = query.where(Ticket.id < before)
    rows = await session.execute(query.order_by(Ticket.id.desc()).limit(limit))
    return list(rows.scalars())


async def events(session: AsyncSession, ticket_id: UUID) -> list[TicketEvent]:
    rows = await session.execute(
        select(TicketEvent)
        .where(TicketEvent.ticket_id == ticket_id)
        .order_by(TicketEvent.created_at, TicketEvent.id)
    )
    return list(rows.scalars())


async def media(
    session: AsyncSession, ticket_id: UUID, *, include_removed: bool = False
) -> list[TicketMedia]:
    query = select(TicketMedia).where(TicketMedia.ticket_id == ticket_id)
    if not include_removed:
        query = query.where(TicketMedia.removed_at.is_(None))
    rows = await session.execute(query.order_by(TicketMedia.created_at, TicketMedia.id))
    return list(rows.scalars())


async def media_item(session: AsyncSession, ticket_id: UUID, link_id: UUID) -> TicketMedia | None:
    return (
        await session.execute(
            select(TicketMedia).where(TicketMedia.ticket_id == ticket_id, TicketMedia.id == link_id)
        )
    ).scalar_one_or_none()


async def media_counts(session: AsyncSession, ticket_id: UUID) -> tuple[int, dict[str, int]]:
    rows = await session.execute(
        select(TicketMedia.stage, func.count())
        .where(TicketMedia.ticket_id == ticket_id, TicketMedia.removed_at.is_(None))
        .group_by(TicketMedia.stage)
    )
    per_stage = {stage: int(n) for stage, n in rows.all()}
    return sum(per_stage.values()), per_stage


async def evidence_counts(session: AsyncSession, ticket_ids: list[UUID]) -> dict[UUID, int]:
    if not ticket_ids:
        return {}
    rows = await session.execute(
        select(TicketMedia.ticket_id, func.count())
        .where(TicketMedia.ticket_id.in_(ticket_ids), TicketMedia.removed_at.is_(None))
        .group_by(TicketMedia.ticket_id)
    )
    return {t: int(n) for t, n in rows.all()}


async def status_counts(session: AsyncSession, business_id: UUID) -> dict[str, int]:
    rows = await session.execute(
        select(Ticket.status, func.count())
        .where(Ticket.business_id == business_id)
        .group_by(Ticket.status)
    )
    return {status: int(n) for status, n in rows.all()}


async def overdue_count(session: AsyncSession, business_id: UUID, now: datetime) -> int:
    rows = await session.execute(
        select(func.count())
        .select_from(Ticket)
        .where(
            Ticket.business_id == business_id,
            Ticket.status.in_(NOT_READY),
            Ticket.promised_ready_at < now,
        )
    )
    return int(rows.scalar_one())


async def completed_with_shop(
    session: AsyncSession, *, customer_ref: str, business_id: UUID, since: datetime
) -> bool:
    rows = await session.execute(
        select(func.count())
        .select_from(Ticket)
        .where(
            Ticket.customer_ref == customer_ref,
            Ticket.business_id == business_id,
            Ticket.status == "collected",
            Ticket.collected_at >= since,
        )
    )
    return int(rows.scalar_one()) > 0


async def completed_counts(
    session: AsyncSession, business_ids: list[UUID], since: datetime
) -> dict[UUID, int]:
    if not business_ids:
        return {}
    rows = await session.execute(
        select(Ticket.business_id, func.count())
        .where(
            Ticket.business_id.in_(business_ids),
            Ticket.status == "collected",
            Ticket.collected_at >= since,
        )
        .group_by(Ticket.business_id)
    )
    return {b: int(n) for b, n in rows.all()}


async def handover_due(session: AsyncSession, cutoff: datetime) -> list[Ticket]:
    rows = await session.execute(
        select(Ticket).where(
            Ticket.status == "ready",
            Ticket.handed_over_at.is_not(None),
            Ticket.handed_over_at <= cutoff,
        )
    )
    return list(rows.scalars())


async def platform_stats(session: AsyncSession, since: datetime) -> dict[str, object]:
    """Platform numbers for the pilot report (caller holds the system context)."""
    by_status = {
        s: int(n)
        for s, n in (
            await session.execute(
                select(Ticket.status, func.count())
                .where(Ticket.approved_at >= since)
                .group_by(Ticket.status)
            )
        ).all()
    }
    with_evidence = (
        await session.execute(
            select(func.count(func.distinct(TicketMedia.ticket_id)))
            .select_from(TicketMedia)
            .join(Ticket, Ticket.id == TicketMedia.ticket_id)
            .where(Ticket.approved_at >= since, TicketMedia.removed_at.is_(None))
        )
    ).scalar_one()
    median = (
        await session.execute(
            select(
                func.percentile_cont(0.5).within_group(
                    func.extract("epoch", Ticket.ready_at - Ticket.approved_at)
                )
            ).where(Ticket.approved_at >= since, Ticket.ready_at.is_not(None))
        )
    ).scalar_one()
    return {
        "created": sum(by_status.values()),
        "by_status": by_status,
        "with_evidence": int(with_evidence),
        "median_seconds_to_ready": float(median) if median is not None else None,
        "active": sum(by_status.get(s, 0) for s in ACTIVE_STATUSES),
    }


async def shop_insights(
    session: AsyncSession, business_id: UUID, since: datetime
) -> dict[str, object]:
    """Counts over tickets APPROVED since `since` (plain numbers, nothing predicted)."""
    base = (Ticket.business_id == business_id, Ticket.approved_at >= since)
    completed = (
        await session.execute(
            select(
                func.count(),
                func.coalesce(func.sum(Ticket.total_amount), 0),
                func.count().filter(Ticket.ready_at <= Ticket.promised_ready_at),
            ).where(*base, Ticket.status == "collected")
        )
    ).one()
    cancelled = (
        await session.execute(
            select(func.count()).select_from(Ticket).where(*base, Ticket.status == "cancelled")
        )
    ).scalar_one()
    median = (
        await session.execute(
            select(
                func.percentile_cont(0.5).within_group(
                    func.extract("epoch", Ticket.ready_at - Ticket.approved_at)
                )
            ).where(*base, Ticket.ready_at.is_not(None))
        )
    ).scalar_one()
    top = (
        await session.execute(
            select(Ticket.category_id, func.count())
            .where(*base, Ticket.status != "cancelled")
            .group_by(Ticket.category_id)
            .order_by(func.count().desc())
            .limit(5)
        )
    ).all()
    return {
        "completed": int(completed[0]),
        "revenue": int(completed[1]),
        "on_time": int(completed[2]),
        "cancelled": int(cancelled),
        "median_seconds_to_ready": float(median) if median is not None else None,
        "top_categories": [(c, int(n)) for c, n in top],
    }


async def awaiting_confirmation(session: AsyncSession, business_id: UUID) -> int:
    rows = await session.execute(
        select(func.count())
        .select_from(Ticket)
        .where(
            Ticket.business_id == business_id,
            Ticket.status == "ready",
            Ticket.handed_over_at.is_not(None),
        )
    )
    return int(rows.scalar_one())


async def has_stage(session: AsyncSession, ticket_id: UUID, stage: str) -> bool:
    found = await session.execute(
        select(TicketMedia.id)
        .where(
            TicketMedia.ticket_id == ticket_id,
            TicketMedia.stage == stage,
            TicketMedia.removed_at.is_(None),
        )
        .limit(1)
    )
    return found.first() is not None


async def active_mine(
    session: AsyncSession, customer_ref: str, *, statuses: tuple[str, ...], limit: int
) -> tuple[list[Ticket], int]:
    """The newest unfinished repairs of one customer, and how many there are in all."""
    where = (Ticket.customer_ref == customer_ref, Ticket.status.in_(statuses))
    rows = await session.execute(
        select(Ticket).where(*where).order_by(Ticket.id.desc()).limit(limit)
    )
    total = await session.execute(select(func.count()).select_from(Ticket).where(*where))
    return list(rows.scalars()), int(total.scalar_one())
