"""Part request queries. Callers decide the RLS context (see the service)."""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, case, func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.parts.models import PartRequest, PartRequestLine, SupplierPart

ACTIVE = ("open", "reserved")


async def request(
    session: AsyncSession, request_id: UUID, *, lock: bool = False
) -> PartRequest | None:
    stmt = select(PartRequest).where(PartRequest.id == request_id)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    return (await session.execute(stmt)).scalar_one_or_none()


async def line(session: AsyncSession, line_id: UUID) -> PartRequestLine | None:
    stmt = select(PartRequestLine).where(PartRequestLine.id == line_id)
    return (await session.execute(stmt)).scalar_one_or_none()


async def lines_of(
    session: AsyncSession, request_ids: Sequence[UUID], *, lock: bool = False
) -> list[PartRequestLine]:
    stmt = select(PartRequestLine).where(PartRequestLine.request_id.in_(request_ids))
    stmt = stmt.order_by(PartRequestLine.id)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    return list((await session.execute(stmt)).scalars())


async def locked_part(session: AsyncSession, part_id: UUID) -> SupplierPart | None:
    stmt = select(SupplierPart).where(SupplierPart.id == part_id).with_for_update()
    stmt = stmt.execution_options(populate_existing=True)
    return (await session.execute(stmt)).scalar_one_or_none()


async def parts_by_id(session: AsyncSession, ids: Sequence[UUID]) -> dict[UUID, SupplierPart]:
    rows = await session.execute(select(SupplierPart).where(SupplierPart.id.in_(ids)))
    return {p.id: p for p in rows.scalars()}


async def active_count(session: AsyncSession, business_id: UUID) -> int:
    stmt = select(func.count()).select_from(PartRequest)
    stmt = stmt.where(PartRequest.business_id == business_id, PartRequest.status.in_(ACTIVE))
    return int((await session.execute(stmt)).scalar_one())


async def created_since(session: AsyncSession, business_id: UUID, since: datetime) -> int:
    stmt = select(func.count()).select_from(PartRequest)
    stmt = stmt.where(PartRequest.business_id == business_id, PartRequest.created_at >= since)
    return int((await session.execute(stmt)).scalar_one())


async def own_requests(
    session: AsyncSession,
    business_id: UUID,
    *,
    active: bool,
    after: tuple[datetime, UUID] | None,
    limit: int,
) -> list[PartRequest]:
    wanted = PartRequest.status.in_(ACTIVE)
    stmt = select(PartRequest).where(
        PartRequest.business_id == business_id, wanted if active else ~wanted
    )
    if after:
        stmt = stmt.where(tuple_(PartRequest.created_at, PartRequest.id) < after)
    stmt = stmt.order_by(PartRequest.created_at.desc(), PartRequest.id.desc()).limit(limit)
    return list((await session.execute(stmt)).scalars())


async def supplier_lines(
    session: AsyncSession,
    business_id: UUID,
    *,
    active: bool,
    after: tuple[datetime, UUID] | None,
    limit: int,
) -> list[PartRequestLine]:
    wanted = PartRequestLine.status.in_(("asked", "held", "chosen"))
    stmt = select(PartRequestLine).where(
        PartRequestLine.business_id == business_id, wanted if active else ~wanted
    )
    if after:
        stmt = stmt.where(tuple_(PartRequestLine.created_at, PartRequestLine.id) < after)
    stmt = stmt.order_by(PartRequestLine.created_at.desc(), PartRequestLine.id.desc())
    return list((await session.execute(stmt.limit(limit))).scalars())


async def requests_by_id(session: AsyncSession, ids: Sequence[UUID]) -> dict[UUID, PartRequest]:
    rows = await session.execute(select(PartRequest).where(PartRequest.id.in_(ids)))
    return {r.id: r for r in rows.scalars()}


async def due_requests(session: AsyncSession, *, now: datetime, limit: int) -> list[UUID]:
    """Open requests past their time, and any with a hold that has run out."""
    lapsed_hold = (
        select(PartRequestLine.request_id)
        .where(
            PartRequestLine.status.in_(("held", "chosen")),
            PartRequestLine.hold_until <= now,
        )
        .scalar_subquery()
    )
    stmt = (
        select(PartRequest.id)
        .where(
            PartRequest.status.in_(ACTIVE),
            or_(
                and_(PartRequest.status == "open", PartRequest.expires_at <= now),
                PartRequest.id.in_(lapsed_hold),
            ),
        )
        .order_by(PartRequest.id)
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars())


async def answer_counts(
    session: AsyncSession, business_ids: Sequence[UUID], *, since: datetime, cutoff: datetime
) -> dict[UUID, tuple[int, int]]:
    """(asked, answered) per supplier. An unanswered line only counts once it is older than
    `cutoff`, so a supplier is not marked down for a question that just arrived; a line the
    asking shop withdrew before an answer is not counted at all."""
    answered = PartRequestLine.answered_at.is_not(None)
    waiting = and_(PartRequestLine.status == "asked", PartRequestLine.created_at <= cutoff)
    stmt = (
        select(
            PartRequestLine.business_id,
            func.count(),
            func.sum(case((answered, 1), else_=0)),
        )
        .where(
            PartRequestLine.business_id.in_(business_ids),
            PartRequestLine.created_at >= since,
            or_(answered, waiting),
        )
        .group_by(PartRequestLine.business_id)
    )
    return {b: (int(n), int(a)) for b, n, a in (await session.execute(stmt)).all()}
