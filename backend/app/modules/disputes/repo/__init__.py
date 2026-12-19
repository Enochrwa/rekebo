"""Queries over disputes. RLS decides what each caller sees; staff and the system see all."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.disputes.models import OPEN_STATUSES, Dispute, DisputeEvent


async def get(session: AsyncSession, dispute_id: UUID, *, lock: bool = False) -> Dispute | None:
    stmt = select(Dispute).where(Dispute.id == dispute_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def open_for_ticket(session: AsyncSession, ticket_id: UUID) -> Dispute | None:
    return (
        await session.execute(
            select(Dispute).where(Dispute.ticket_id == ticket_id, Dispute.status.in_(OPEN_STATUSES))
        )
    ).scalar_one_or_none()


async def for_ticket(session: AsyncSession, ticket_id: UUID) -> list[Dispute]:
    rows = await session.execute(
        select(Dispute).where(Dispute.ticket_id == ticket_id).order_by(Dispute.created_at.desc())
    )
    return list(rows.scalars())


async def events(session: AsyncSession, dispute_id: UUID, *, staff: bool) -> list[DisputeEvent]:
    stmt = select(DisputeEvent).where(DisputeEvent.dispute_id == dispute_id)
    if not staff:
        stmt = stmt.where(DisputeEvent.visibility == "parties")
    rows = await session.execute(stmt.order_by(DisputeEvent.created_at, DisputeEvent.id))
    return list(rows.scalars())


async def count_events(session: AsyncSession, dispute_id: UUID, actor_kind: str) -> int:
    return int(
        (
            await session.execute(
                select(func.count())
                .select_from(DisputeEvent)
                .where(
                    DisputeEvent.dispute_id == dispute_id,
                    DisputeEvent.actor_kind == actor_kind,
                    DisputeEvent.kind.in_(("message", "response")),
                )
            )
        ).scalar_one()
    )


async def page(
    session: AsyncSession,
    *,
    business_id: UUID | None = None,
    customer_ref: str | None = None,
    statuses: tuple[str, ...] | None = None,
    mediator: UUID | None = None,
    unassigned: bool = False,
    before: UUID | None = None,
    limit: int = 20,
) -> list[Dispute]:
    stmt = select(Dispute)
    if business_id is not None:
        stmt = stmt.where(Dispute.business_id == business_id)
    if customer_ref is not None:
        stmt = stmt.where(Dispute.customer_ref == customer_ref)
    if statuses:
        stmt = stmt.where(Dispute.status.in_(statuses))
    if mediator is not None:
        stmt = stmt.where(Dispute.mediator_user_id == mediator)
    if unassigned:
        stmt = stmt.where(Dispute.mediator_user_id.is_(None))
    if before is not None:
        stmt = stmt.where(Dispute.id < before)
    rows = await session.execute(stmt.order_by(Dispute.id.desc()).limit(limit))
    return list(rows.scalars())


async def queue(
    session: AsyncSession, *, statuses: tuple[str, ...], mediator: UUID | None, limit: int
) -> list[Dispute]:
    """Oldest deadline first: what is closest to breaking the seven-day target comes first."""
    stmt = select(Dispute).where(Dispute.status.in_(statuses))
    if mediator is not None:
        stmt = stmt.where(Dispute.mediator_user_id == mediator)
    rows = await session.execute(stmt.order_by(Dispute.due_at, Dispute.id).limit(limit))
    return list(rows.scalars())


async def due_for_escalation(session: AsyncSession, now: datetime) -> list[Dispute]:
    rows = await session.execute(
        select(Dispute).where(Dispute.status == "open", Dispute.response_due_at <= now).limit(200)
    )
    return list(rows.scalars())


async def stale_proposals(session: AsyncSession, cutoff: datetime) -> list[Dispute]:
    rows = await session.execute(
        select(Dispute)
        .where(Dispute.status == "proposed", Dispute.proposed_at <= cutoff)
        .limit(200)
    )
    return list(rows.scalars())


async def stats(session: AsyncSession, since: datetime, now: datetime) -> dict[str, Any]:
    opened = int(
        (
            await session.execute(
                select(func.count()).select_from(Dispute).where(Dispute.created_at >= since)
            )
        ).scalar_one()
    )
    open_now = int(
        (
            await session.execute(
                select(func.count()).select_from(Dispute).where(Dispute.status.in_(OPEN_STATUSES))
            )
        ).scalar_one()
    )
    overdue = int(
        (
            await session.execute(
                select(func.count())
                .select_from(Dispute)
                .where(Dispute.status.in_(OPEN_STATUSES), Dispute.due_at < now)
            )
        ).scalar_one()
    )
    resolved = (
        await session.execute(
            select(
                func.count(),
                func.count().filter(Dispute.resolved_at <= Dispute.due_at),
                func.percentile_cont(0.5).within_group(
                    func.extract("epoch", Dispute.resolved_at - Dispute.created_at)
                ),
            ).where(Dispute.status == "resolved", Dispute.created_at >= since)
        )
    ).one()
    by_outcome = (
        await session.execute(
            select(Dispute.outcome, func.count())
            .where(Dispute.outcome.is_not(None), Dispute.created_at >= since)
            .group_by(Dispute.outcome)
        )
    ).all()
    return {
        "opened": opened,
        "open_now": open_now,
        "overdue": overdue,
        "resolved": int(resolved[0]),
        "resolved_in_target": int(resolved[1]),
        "median_resolution_seconds": float(resolved[2]) if resolved[2] is not None else None,
        "outcomes": {str(o): int(n) for o, n in by_outcome},
    }
