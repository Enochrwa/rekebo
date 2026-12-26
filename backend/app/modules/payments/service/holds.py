"""Deposit and transfer rows (S17). Knows nothing about tickets or disputes beyond their ids:
`app/workers/holds.py` joins them. Runs inside the RLS system context."""

from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.core.public_code import new_public_code
from app.db.rls import system_context
from app.modules.payments.models.holds import LIVE as LIVE
from app.modules.payments.models.holds import Deposit as Deposit
from app.modules.payments.models.holds import MoneyTransfer as MoneyTransfer
from app.modules.payments.models.holds import ReconciliationItem as ReconciliationItem
from app.modules.payments.models.holds import ReconciliationRun as ReconciliationRun
from app.modules.payments.service import BACKOFF_SECONDS, OPEN, PHONE_KEPT


def new_reference(prefix: str) -> str:
    return f"{prefix}-{new_public_code()[:12]}"


async def get(session: AsyncSession, deposit_id: UUID, *, lock: bool = False) -> Deposit:
    stmt = select(Deposit).where(Deposit.id == deposit_id)
    if lock:
        stmt = stmt.with_for_update()
    row = (
        await session.execute(stmt.execution_options(populate_existing=True))
    ).scalar_one_or_none()
    if row is None:
        raise NotFound("deposit.not_found")
    return row


async def for_ticket(session: AsyncSession, ticket_id: UUID) -> list[Deposit]:
    rows = await session.execute(
        select(Deposit)
        .where(Deposit.ticket_id == ticket_id)
        .order_by(Deposit.created_at, Deposit.id)
        .execution_options(populate_existing=True)
    )
    return list(rows.scalars())


async def for_business(session: AsyncSession, business_id: UUID, *, limit: int) -> list[Deposit]:
    rows = await session.execute(
        select(Deposit)
        .where(Deposit.business_id == business_id)
        .order_by(Deposit.created_at.desc(), Deposit.id.desc())
        .limit(limit)
    )
    return list(rows.scalars())


async def totals(session: AsyncSession, business_id: UUID) -> tuple[int, int, int]:
    """(held now, released ever, refunded ever) for one shop."""
    row = (
        await session.execute(
            select(
                func.coalesce(
                    func.sum(
                        Deposit.funded_amount - Deposit.released_amount - Deposit.refunded_amount
                    ),
                    0,
                ),
                func.coalesce(func.sum(Deposit.released_amount), 0),
                func.coalesce(func.sum(Deposit.refunded_amount), 0),
            ).where(Deposit.business_id == business_id)
        )
    ).one()
    return int(row[0]), int(row[1]), int(row[2])


async def held_ids(session: AsyncSession, *, limit: int) -> list[UUID]:
    """Deposits the sweep should look at again, the longest untouched first."""
    rows = await session.execute(
        select(Deposit.id)
        .where(Deposit.status.in_(LIVE))
        .order_by(Deposit.updated_at, Deposit.id)
        .limit(limit)
    )
    return list(rows.scalars())


async def release_due_ids(session: AsyncSession, *, now: datetime, limit: int) -> list[UUID]:
    rows = await session.execute(
        select(Deposit.id)
        .where(Deposit.status == "held", Deposit.release_due_at <= now, Deposit.stuck.is_(None))
        .order_by(Deposit.updated_at, Deposit.id)
        .limit(limit)
    )
    return list(rows.scalars())


async def add(
    session: AsyncSession,
    *,
    business_id: UUID,
    kind: str,
    reason: str,
    provider: str,
    amount: int,
    currency: str,
    now: datetime,
    ttl: timedelta,
    deposit_id: UUID | None = None,
    intent_id: UUID | None = None,
    initiated_by: UUID | None = None,
    phone_last4: str = "",
) -> MoneyTransfer:
    transfer = MoneyTransfer(
        business_id=business_id,
        deposit_id=deposit_id,
        intent_id=intent_id,
        kind=kind,
        reason=reason,
        reference=new_reference("MOV"),
        provider=provider,
        amount=amount,
        currency=currency,
        status="created",
        phone_last4=phone_last4,
        initiated_by=initiated_by,
        expires_at=now + ttl,
        # A collection is sent by the request that made it; the rest leave with the next poll.
        next_check_at=now + timedelta(seconds=BACKOFF_SECONDS[0]) if kind == "collect" else now,
        created_at=now,
    )
    session.add(transfer)
    await session.flush()
    return transfer


async def transfer(
    session: AsyncSession, transfer_id: UUID, *, lock: bool = False
) -> MoneyTransfer:
    stmt = select(MoneyTransfer).where(MoneyTransfer.id == transfer_id)
    if lock:
        stmt = stmt.with_for_update()
    row = (
        await session.execute(stmt.execution_options(populate_existing=True))
    ).scalar_one_or_none()
    if row is None:
        raise NotFound("transfer.not_found")
    return row


async def by_reference(
    session: AsyncSession, provider: str, reference: str
) -> MoneyTransfer | None:
    return (
        await session.execute(
            select(MoneyTransfer).where(
                MoneyTransfer.provider == provider, MoneyTransfer.reference == reference
            )
        )
    ).scalar_one_or_none()


async def by_reference_anywhere(session: AsyncSession, reference: str) -> bool:
    """Whether a provider reference is already one of ours."""
    found = await session.execute(
        select(MoneyTransfer.id).where(MoneyTransfer.reference == reference).limit(1)
    )
    return found.first() is not None


async def transfers_of(session: AsyncSession, deposit_id: UUID) -> list[MoneyTransfer]:
    rows = await session.execute(
        select(MoneyTransfer)
        .where(MoneyTransfer.deposit_id == deposit_id)
        .order_by(MoneyTransfer.created_at, MoneyTransfer.id)
        .execution_options(populate_existing=True)
    )
    return list(rows.scalars())


async def open_refund_of_intent(session: AsyncSession, intent_id: UUID) -> MoneyTransfer | None:
    return (
        await session.execute(
            select(MoneyTransfer).where(
                MoneyTransfer.intent_id == intent_id, MoneyTransfer.status.in_(OPEN)
            )
        )
    ).scalar_one_or_none()


async def failed(session: AsyncSession, *, limit: int = 100) -> list[MoneyTransfer]:
    """Releases and refunds a person must look at: the failure is the newest word on them."""
    rows = await session.execute(
        select(MoneyTransfer)
        .join(Deposit, Deposit.id == MoneyTransfer.deposit_id)
        .where(
            MoneyTransfer.kind != "collect",
            MoneyTransfer.status.in_(("failed", "review")),
            Deposit.stuck.is_not(None),
        )
        .order_by(MoneyTransfer.completed_at, MoneyTransfer.id)
        .limit(limit)
    )
    return list(rows.scalars())


async def due_ids(session: AsyncSession, *, now: datetime, limit: int) -> list[UUID]:
    rows = await session.execute(
        select(MoneyTransfer.id)
        .where(MoneyTransfer.status.in_(OPEN), MoneyTransfer.next_check_at <= now)
        .order_by(MoneyTransfer.next_check_at, MoneyTransfer.id)
        .limit(limit)
    )
    return list(rows.scalars())


def schedule_next(row: MoneyTransfer, now: datetime) -> None:
    row.checks += 1
    delay = BACKOFF_SECONDS[min(row.checks, len(BACKOFF_SECONDS) - 1)]
    row.next_check_at = now + timedelta(seconds=delay)


def finish(row: MoneyTransfer, status: str, now: datetime) -> None:
    row.status, row.completed_at, row.next_check_at = status, now, None


async def forget_phones(session: AsyncSession, *, now: datetime) -> int:
    result = await session.execute(
        update(MoneyTransfer)
        .where(MoneyTransfer.phone_last4 != "", MoneyTransfer.created_at < now - PHONE_KEPT)
        .values(phone_last4="")
    )
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


async def claim_guest(session: AsyncSession, *, guest_ref: str, user_ref: str) -> None:
    async with system_context(session):
        await session.execute(
            update(Deposit).where(Deposit.customer_ref == guest_ref).values(customer_ref=user_ref)
        )
