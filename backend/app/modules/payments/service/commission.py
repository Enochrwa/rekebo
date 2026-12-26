"""Commission rows (S18). Knows nothing of quotes or tickets beyond their ids:
`app/workers/commission.py` joins them. Runs inside the RLS system context."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.modules.payments.models.commission import CommissionRebate as CommissionRebate
from app.modules.payments.models.commission import CommissionReview as CommissionReview
from app.modules.payments.models.commission import CommissionTerms as CommissionTerms
from app.modules.payments.models.holds import Deposit, MoneyTransfer


@dataclass(frozen=True)
class Movement:
    """A release or refund that happened, with the deposit it came from."""

    transfer_id: UUID
    kind: str
    amount: int
    commission: int
    currency: str
    reference: str
    deposit_id: UUID
    deposit_reference: str
    ticket_id: UUID
    business_id: UUID
    milestone: str
    bps: int
    basis: str | None
    at: datetime


async def movements(
    session: AsyncSession,
    *,
    business_id: UUID | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    charged_only: bool = False,
    ticket_id: UUID | None = None,
) -> list[Movement]:
    stmt = (
        select(MoneyTransfer, Deposit)
        .join(Deposit, Deposit.id == MoneyTransfer.deposit_id)
        .where(MoneyTransfer.kind != "collect", MoneyTransfer.status == "succeeded")
        .order_by(MoneyTransfer.completed_at, MoneyTransfer.id)
    )
    if business_id is not None:
        stmt = stmt.where(MoneyTransfer.business_id == business_id)
    if ticket_id is not None:
        stmt = stmt.where(Deposit.ticket_id == ticket_id)
    if start is not None:
        stmt = stmt.where(MoneyTransfer.completed_at >= start)
    if end is not None:
        stmt = stmt.where(MoneyTransfer.completed_at < end)
    if charged_only:
        stmt = stmt.where(MoneyTransfer.commission > 0)
    return [
        Movement(
            transfer_id=t.id,
            kind=t.kind,
            amount=t.amount,
            commission=t.commission,
            currency=t.currency,
            reference=t.reference,
            deposit_id=d.id,
            deposit_reference=d.reference,
            ticket_id=d.ticket_id,
            business_id=d.business_id,
            milestone=d.milestone,
            bps=d.commission_bps,
            basis=d.commission_basis,
            at=t.completed_at or t.updated_at,
        )
        for t, d in (await session.execute(stmt)).all()
    ]


async def accepted(
    session: AsyncSession, business_id: UUID, *, version: str, rate_bps: int
) -> CommissionTerms | None:
    return (
        await session.execute(
            select(CommissionTerms).where(
                CommissionTerms.business_id == business_id,
                CommissionTerms.version == version,
                CommissionTerms.rate_bps == rate_bps,
            )
        )
    ).scalar_one_or_none()


async def review_of(session: AsyncSession, ticket_id: UUID) -> CommissionReview | None:
    return (
        await session.execute(
            select(CommissionReview).where(CommissionReview.ticket_id == ticket_id)
        )
    ).scalar_one_or_none()


async def review(session: AsyncSession, review_id: UUID, *, lock: bool = False) -> CommissionReview:
    stmt = select(CommissionReview).where(CommissionReview.id == review_id)
    if lock:
        stmt = stmt.with_for_update()
    row = (
        await session.execute(stmt.execution_options(populate_existing=True))
    ).scalar_one_or_none()
    if row is None:
        raise NotFound("commission.review_not_found")
    return row


async def reviews(session: AsyncSession, *, limit: int = 100) -> list[CommissionReview]:
    """Open ones first, then the newest decisions."""
    rows = await session.execute(
        select(CommissionReview)
        .order_by((CommissionReview.status == "open").desc(), CommissionReview.created_at.desc())
        .limit(limit)
    )
    return list(rows.scalars())


async def waived(session: AsyncSession, ticket_id: UUID) -> bool:
    found = await review_of(session, ticket_id)
    return found is not None and found.status == "upheld"


async def rebated(session: AsyncSession, review_id: UUID) -> int:
    return int(
        (
            await session.execute(
                select(func.coalesce(func.sum(CommissionRebate.amount), 0)).where(
                    CommissionRebate.review_id == review_id
                )
            )
        ).scalar_one()
    )


async def rebates(
    session: AsyncSession,
    *,
    business_id: UUID | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
) -> list[CommissionRebate]:
    stmt = select(CommissionRebate).order_by(CommissionRebate.created_at, CommissionRebate.id)
    if business_id is not None:
        stmt = stmt.where(CommissionRebate.business_id == business_id)
    if start is not None:
        stmt = stmt.where(CommissionRebate.created_at >= start)
    if end is not None:
        stmt = stmt.where(CommissionRebate.created_at < end)
    return list((await session.execute(stmt)).scalars())


async def funded_tickets(session: AsyncSession) -> list[UUID]:
    """Repairs where money was really put on hold: the Stage 6 sample."""
    rows = await session.execute(
        select(Deposit.ticket_id).where(Deposit.funded_at.is_not(None)).distinct()
    )
    return list(rows.scalars())


async def stuck_count(session: AsyncSession) -> int:
    return int(
        (
            await session.execute(
                select(func.count()).select_from(Deposit).where(Deposit.stuck.is_not(None))
            )
        ).scalar_one()
    )
