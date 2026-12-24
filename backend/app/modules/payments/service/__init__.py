"""Payment intents and provider callbacks (S16). ADR-0035.

This module knows nothing about plans or invoices beyond an id: `app/workers/payments.py` joins it
to billing. Everything here runs inside the RLS system context."""

from dataclasses import asdict
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFound
from app.core.payments import ProviderEvent, ProviderStatus
from app.core.public_code import new_public_code
from app.db.uuid7 import uuid7
from app.modules.payments.models import PaymentIntent as PaymentIntent
from app.modules.payments.models import ProviderEventRecord as ProviderEventRecord

OPEN = ("created", "pending")  # the payer may still be asked, or be answering
BACKOFF_SECONDS = (10, 15, 30, 60, 120, 300)
PHONE_KEPT = timedelta(days=90)


async def create(
    session: AsyncSession,
    *,
    business_id: UUID,
    invoice_id: UUID,
    provider: str,
    amount: int,
    currency: str,
    phone_last4: str,
    initiated_by: UUID,
    ttl: timedelta,
    now: datetime,
) -> PaymentIntent:
    intent = PaymentIntent(
        business_id=business_id,
        invoice_id=invoice_id,
        provider=provider,
        reference=f"PAY-{new_public_code()[:12]}",
        amount=amount,
        currency=currency,
        status="created",
        phone_last4=phone_last4,
        initiated_by=initiated_by,
        expires_at=now + ttl,
        next_check_at=now + timedelta(seconds=BACKOFF_SECONDS[0]),
        created_at=now,
    )
    session.add(intent)
    await session.flush()
    return intent


async def recent_count(session: AsyncSession, business_id: UUID, *, since: datetime) -> int:
    return int(
        (
            await session.execute(
                select(func.count())
                .select_from(PaymentIntent)
                .where(PaymentIntent.business_id == business_id, PaymentIntent.created_at > since)
            )
        ).scalar_one()
    )


async def in_flight(session: AsyncSession, invoice_id: UUID) -> PaymentIntent | None:
    """The attempt that is still waiting for an answer, if any."""
    return (
        await session.execute(
            select(PaymentIntent).where(
                PaymentIntent.invoice_id == invoice_id, PaymentIntent.status.in_(OPEN)
            )
        )
    ).scalar_one_or_none()


async def require_not_in_flight(session: AsyncSession, invoice_id: UUID) -> None:
    if await in_flight(session, invoice_id):
        raise AppError(
            "payment.in_progress", status=409, title="An online payment is still being confirmed"
        )


async def get(
    session: AsyncSession,
    intent_id: UUID,
    *,
    business_id: UUID | None = None,
    lock: bool = False,
) -> PaymentIntent:
    stmt = select(PaymentIntent).where(PaymentIntent.id == intent_id)
    if business_id:
        stmt = stmt.where(PaymentIntent.business_id == business_id)
    if lock:
        stmt = stmt.with_for_update()
    row = (
        await session.execute(stmt.execution_options(populate_existing=True))
    ).scalar_one_or_none()
    if row is None:
        raise NotFound("payment.not_found")
    return row


async def by_reference(
    session: AsyncSession, provider: str, reference: str
) -> PaymentIntent | None:
    return (
        await session.execute(
            select(PaymentIntent).where(
                PaymentIntent.provider == provider, PaymentIntent.reference == reference
            )
        )
    ).scalar_one_or_none()


async def for_business(
    session: AsyncSession, business_id: UUID, *, limit: int = 10
) -> list[PaymentIntent]:
    rows = await session.execute(
        select(PaymentIntent)
        .where(PaymentIntent.business_id == business_id)
        .order_by(PaymentIntent.created_at.desc(), PaymentIntent.id.desc())
        .limit(limit)
    )
    return list(rows.scalars())


async def by_status(session: AsyncSession, status: str, *, limit: int = 100) -> list[PaymentIntent]:
    """Staff lists. "pending" is every open attempt; "review" is what still needs a decision."""
    stmt = select(PaymentIntent)
    if status == "review":  # oldest first: a queue
        stmt = stmt.where(
            PaymentIntent.status == "review", PaymentIntent.resolution.is_(None)
        ).order_by(PaymentIntent.completed_at, PaymentIntent.id)
    else:
        wanted = OPEN if status == "pending" else (status,)
        stmt = stmt.where(PaymentIntent.status.in_(wanted)).order_by(
            PaymentIntent.created_at.desc(), PaymentIntent.id.desc()
        )
    return list((await session.execute(stmt.limit(limit))).scalars())


async def paid_online(session: AsyncSession, invoice_ids: list[UUID]) -> set[UUID]:
    """Which of these invoices were settled by an online payment (for receipts)."""
    rows = await session.execute(
        select(PaymentIntent.invoice_id).where(
            PaymentIntent.invoice_id.in_(invoice_ids), PaymentIntent.status == "succeeded"
        )
    )
    return set(rows.scalars())


async def due_ids(session: AsyncSession, *, now: datetime, limit: int) -> list[UUID]:
    rows = await session.execute(
        select(PaymentIntent.id)
        .where(PaymentIntent.status.in_(OPEN), PaymentIntent.next_check_at <= now)
        .order_by(PaymentIntent.next_check_at, PaymentIntent.id)
        .limit(limit)
    )
    return list(rows.scalars())


def schedule_next(intent: PaymentIntent, now: datetime) -> None:
    intent.checks += 1
    delay = BACKOFF_SECONDS[min(intent.checks, len(BACKOFF_SECONDS) - 1)]
    intent.next_check_at = now + timedelta(seconds=delay)


def finish(intent: PaymentIntent, status: str, now: datetime) -> None:
    intent.status, intent.completed_at, intent.next_check_at = status, now, None


async def forget_phones(session: AsyncSession, *, now: datetime) -> int:
    """Retention: the last digits help settle a query, and not for ever."""
    result = await session.execute(
        update(PaymentIntent)
        .where(PaymentIntent.phone_last4 != "", PaymentIntent.created_at < now - PHONE_KEPT)
        .values(phone_last4="")
    )
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


# --- provider callbacks -------------------------------------------------------------------------


async def record_event(
    session: AsyncSession, *, provider: str, event: ProviderEvent, now: datetime
) -> UUID | None:
    """Returns the row id, or None when this event id was already received."""
    data = {"provider_ref": event.provider_ref, **asdict(event.status)}
    result = await session.execute(
        insert(ProviderEventRecord)
        .values(
            id=uuid7(),
            provider=provider,
            event_id=event.event_id,
            reference=event.reference,
            data=data,
            received_at=now,
        )
        .on_conflict_do_nothing(index_elements=["provider", "event_id"])
        .returning(ProviderEventRecord.id)
    )
    return result.scalar_one_or_none()


async def event_for_update(session: AsyncSession, row_id: UUID) -> ProviderEventRecord | None:
    return await session.get(ProviderEventRecord, row_id, with_for_update=True)


def status_of(record: ProviderEventRecord) -> ProviderStatus:
    data = dict(record.data)
    data.pop("provider_ref", None)
    return ProviderStatus(**data)  # type: ignore[arg-type]
