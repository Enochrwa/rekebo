"""Online payment composition (S16): joins payment intents to invoices, the ledger and notices.

One function, `apply_status`, decides what a provider's answer means, whether it came from a
callback, a status check or a member of staff. It takes the invoice and intent locks in that order,
so repeats and races settle an invoice exactly once. Every function expects the system context
unless it takes a session factory."""

from datetime import datetime
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import utcnow
from app.core.errors import AppError
from app.core.metrics import registry as metrics
from app.core.payments import (
    CollectionResult,
    PaymentProvider,
    ProviderStatus,
    ProviderUnavailable,
)
from app.db.outbox import enqueue
from app.db.rls import system_context
from app.modules.audit import service as audit
from app.modules.billing.models import Invoice
from app.modules.billing.service import subscriptions as billing
from app.modules.ledger import service as ledger
from app.modules.payments import service as payments
from app.modules.payments.service import holds
from app.workers import billing as flows
from app.workers import holds as deposits

log = structlog.get_logger()
EVENT_TOPIC = "payments.event"
PAGE = 50


async def after_payment(session: AsyncSession, invoice: Invoice, plan_id: UUID) -> None:
    """What every confirmed payment does, however it arrived."""
    business_id = invoice.business_id
    await flows.apply_plan_id(session, business_id, plan_id)
    (await billing.account(session, business_id)).pilot_ends_at = None
    await flows.notify(
        session,
        business_id,
        "billing.payment_confirmed",
        dedupe=str(invoice.id),
        amount=invoice.amount,
    )


async def _post(
    session: AsyncSession,
    intent: payments.PaymentIntent,
    ref_type: str,
    debit: str,
    credit: str,
    amount: int,
    now: datetime,
) -> None:
    await ledger.post(
        session,
        lines=[ledger.Line(debit, "debit"), ledger.Line(credit, "credit")],
        amount=amount,
        currency=intent.currency,
        ref_type=ref_type,
        ref_id=intent.id,
        now=now,
    )


async def _post_fee(
    session: AsyncSession, intent: payments.PaymentIntent, fee: int, now: datetime
) -> None:
    fee = min(fee, intent.received or 0)
    if fee > 0:
        intent.fee = fee
        await _post(session, intent, "psp_fee", "psp_fees", "psp_clearing", fee, now)


async def apply_status(
    session: AsyncSession, intent_id: UUID, status: ProviderStatus, *, now: datetime
) -> str:
    """Returns what happened: 'paid', 'review', 'failed', 'pending' or 'ignored'."""
    peek = await payments.get(session, intent_id)
    invoice = await billing.invoice_for_update(session, peek.invoice_id)
    intent = await payments.get(session, intent_id, lock=True)
    if intent.status in ("succeeded", "review"):
        return "ignored"  # money is already accounted for; nothing later can undo it here
    if status.state == "pending":
        if intent.status == "created":
            intent.status = "pending"
        return "pending"
    if status.state == "failed":
        if intent.status not in payments.OPEN:
            return "ignored"
        payments.finish(intent, "failed", now)
        intent.failure_code = status.failure_code or "other"
        metrics.inc("rekebo_payments_total", outcome="failed")
        await flows.notify(
            session, intent.business_id, "billing.payment_failed", dedupe=str(intent.id)
        )
        return "failed"

    # Succeeded, even if we had given up on it: the money moved, so it must be on the books.
    if status.amount is None or status.amount <= 0:
        log.error("payment_success_without_amount", intent_id=str(intent.id))
        return "ignored"
    intent.received = status.amount
    reason = None
    if status.currency != intent.currency or status.amount != invoice.amount:
        reason = "amount_mismatch"
    elif invoice.status == "paid":
        reason = "already_paid"
    elif invoice.status == "void":
        reason = "invoice_cancelled"
    elif invoice.status == "submitted":
        reason = "manual_claim"  # the shop also says it paid by hand: it may have paid twice
    if reason:
        payments.finish(intent, "review", now)
        intent.review_reason = reason
        # A different currency cannot be booked in ours; staff read it from the provider.
        if status.currency == intent.currency:
            await _post(
                session,
                intent,
                "psp_unapplied",
                "psp_clearing",
                "unapplied_receipts",
                status.amount,
                now,
            )
            await _post_fee(session, intent, status.fee, now)
        metrics.inc("rekebo_payments_total", outcome="review")
        log.warning("payment_needs_review", intent_id=str(intent.id), reason=reason)
        await flows.notify(
            session, intent.business_id, "billing.payment_review", dedupe=str(intent.id)
        )
        return "review"

    payments.finish(intent, "succeeded", now)
    intent.failure_code = None
    sub = await billing.settle(
        session, invoice, clearing="psp_clearing", ref_type="psp_payment", ref_id=intent.id, now=now
    )
    await _post_fee(session, intent, status.fee, now)
    await after_payment(session, invoice, sub.plan_id)
    await audit.record(
        session,
        action="billing.payment_collected",
        entity_type="invoice",
        entity_id=invoice.id,
        actor_type="system",
        meta={"amount": invoice.amount, "provider": intent.provider},
    )
    metrics.inc("rekebo_payments_total", outcome="succeeded")
    return "paid"


async def resolve(
    session: AsyncSession,
    intent_id: UUID,
    *,
    action: str,
    refund_ref: str | None,
    actor_id: UUID,
    now: datetime,
) -> payments.PaymentIntent:
    """Staff close a payment that could not be applied: put it on the invoice, or record that it
    was sent back by hand (`order_refund` sends it through the provider instead)."""
    peek = await payments.get(session, intent_id)
    invoice = await billing.invoice_for_update(session, peek.invoice_id)
    intent = await payments.get(session, intent_id, lock=True)
    if intent.status != "review" or intent.resolution or intent.received is None:
        raise AppError("payment.not_in_review", status=409, title="Nothing to resolve")
    if await holds.open_refund_of_intent(session, intent.id):
        raise AppError("payment.refund_in_progress", status=409, title="A refund is on its way")
    if action == "apply":
        if invoice.status not in billing.UNPAID or intent.received != invoice.amount:
            raise AppError(
                "payment.cannot_apply", status=409, title="This money does not fit the invoice"
            )
        sub = await billing.settle(
            session,
            invoice,
            clearing="unapplied_receipts",
            ref_type="psp_apply",
            ref_id=intent.id,
            now=now,
        )
        invoice.decided_by = actor_id
        intent.status, intent.resolution = "succeeded", "applied"
        await after_payment(session, invoice, sub.plan_id)
    else:
        await _post(
            session,
            intent,
            "psp_refund",
            "unapplied_receipts",
            "psp_clearing",
            intent.received,
            now,
        )
        intent.resolution, intent.resolution_ref = "refunded", refund_ref
    intent.resolved_by = actor_id
    await session.flush()
    return intent


async def order_refund(
    session: AsyncSession, intent_id: UUID, *, actor_id: UUID, now: datetime
) -> None:
    """S17: send unapplied money back through the provider. It is marked refunded, and booked,
    only when the provider confirms."""
    intent = await payments.get(session, intent_id, lock=True)
    if intent.status != "review" or intent.resolution or intent.received is None:
        raise AppError("payment.not_in_review", status=409, title="Nothing to resolve")
    if intent.currency != "RWF" or intent.review_reason is None:
        raise AppError("payment.cannot_refund", status=409, title="Refund this one by hand")
    if await holds.open_refund_of_intent(session, intent.id):
        raise AppError("payment.refund_in_progress", status=409, title="A refund is on its way")
    await holds.add(
        session,
        business_id=intent.business_id,
        intent_id=intent.id,
        kind="refund",
        reason="staff",
        provider=intent.provider,
        amount=intent.received,
        currency=intent.currency,
        now=now,
        ttl=deposits.SEND_TTL,
        initiated_by=actor_id,
    )


# --- talking to the provider ---------------------------------------------------------------------
# Network calls are never made while holding a database lock.


async def record_collection(
    session: AsyncSession, intent_id: UUID, result: CollectionResult, *, now: datetime
) -> None:
    peek = await payments.get(session, intent_id)
    await billing.invoice_for_update(session, peek.invoice_id)
    intent = await payments.get(session, intent_id, lock=True)
    intent.provider_ref = intent.provider_ref or result.provider_ref
    if intent.status != "created":
        return  # a callback beat us to it
    if result.accepted:
        intent.status = "pending"
    else:
        await apply_status(
            session,
            intent.id,
            ProviderStatus(state="failed", failure_code=result.failure_code),
            now=now,
        )


async def check(
    sessions: async_sessionmaker[AsyncSession], provider: PaymentProvider, intent_id: UUID
) -> str:
    """Ask the provider about one open intent, then apply the answer. Expires it when the time is
    up and the provider still has nothing."""
    async with sessions() as session, session.begin(), system_context(session):
        intent = await payments.get(session, intent_id)
        if intent.status not in payments.OPEN or intent.provider != provider.name:
            return "ignored"
        reference, provider_ref = intent.reference, intent.provider_ref
    try:
        status = await provider.status(reference=reference, provider_ref=provider_ref)
    except ProviderUnavailable:
        status = None
    now = utcnow()
    async with sessions() as session, session.begin(), system_context(session):
        outcome = await apply_status(session, intent_id, status, now=now) if status else "pending"
        if outcome == "pending":
            intent = await payments.get(session, intent_id, lock=True)
            if intent.status in payments.OPEN:
                # Never expire on silence from a provider we could not reach.
                if status is not None and now >= intent.expires_at:
                    payments.finish(intent, "expired", now)
                    intent.failure_code = "timeout"
                    metrics.inc("rekebo_payments_total", outcome="expired")
                    await flows.notify(
                        session,
                        intent.business_id,
                        "billing.payment_failed",
                        dedupe=str(intent.id),
                    )
                    return "expired"
                payments.schedule_next(intent, now)
    return outcome


async def poll(
    sessions: async_sessionmaker[AsyncSession], provider: PaymentProvider | None
) -> dict[str, int]:
    done = {"checked": 0, "failed": 0}
    if provider is None:
        return done
    async with sessions() as session, session.begin(), system_context(session):
        ids = await payments.due_ids(session, now=utcnow(), limit=PAGE)
    for intent_id in ids:  # one bad intent never stalls the others
        try:
            await check(sessions, provider, intent_id)
            done["checked"] += 1
        except Exception as exc:
            done["failed"] += 1
            log.error("payment_check_failed", exc_type=type(exc).__name__)
    money = await deposits.poll(sessions, provider)  # S17: holds, releases and refunds
    return {k: done[k] + money[k] for k in done}


async def queue_event(session: AsyncSession, row_id: UUID) -> None:
    await enqueue(session, EVENT_TOPIC, {"event_row_id": str(row_id)})


async def process_event(session: AsyncSession, row_id: UUID) -> None:
    """Outbox handler for one stored callback. Safe to run twice."""
    now = utcnow()
    async with system_context(session):
        record = await payments.event_for_update(session, row_id)
        if record is None or record.processed_at is not None:
            return
        intent = await payments.by_reference(session, record.provider, record.reference)
        moved = (
            None if intent else await holds.by_reference(session, record.provider, record.reference)
        )
        if moved is not None:
            record.outcome = await deposits.apply_status(
                session, moved.id, payments.status_of(record), now=now
            )
        elif intent is None:
            record.outcome = "unknown_reference"
            log.warning("payment_event_unknown_reference", provider=record.provider)
        else:
            record.outcome = await apply_status(
                session, intent.id, payments.status_of(record), now=now
            )
        record.processed_at = now


async def sweep(session: AsyncSession, *, now: datetime) -> int:
    return await payments.forget_phones(session, now=now)
