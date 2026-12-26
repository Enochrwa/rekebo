"""Deposit composition (S17, ADR-0036): joins money movements to tickets, disputes, the ledger
and notices.

Lock order is always deposit, then transfer. Network calls never happen under a lock. Every
function expects the system context unless it takes a session factory."""

from datetime import datetime, timedelta
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import utcnow
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.metrics import registry as metrics
from app.core.payments import (
    CollectionResult,
    PaymentProvider,
    ProviderStatus,
    ProviderUnavailable,
    TransferRequest,
)
from app.db.rls import set_rls_context, system_context
from app.modules.audit import service as audit
from app.modules.businesses import service as businesses
from app.modules.disputes import service as disputes
from app.modules.identity import service as identity
from app.modules.ledger import service as ledger
from app.modules.notifications import service as notifications
from app.modules.payments import service as payments
from app.modules.payments.service import commission as commissions
from app.modules.payments.service import commission_rules, holds
from app.modules.payments.service import hold_rules as rules
from app.modules.tickets import service as tickets

log = structlog.get_logger()
PAGE = 50
SEND_TTL = timedelta(days=1)
OPEN_DISPUTE = ("open", "in_mediation", "proposed")


# --- facts ---------------------------------------------------------------------------------------


async def blocking_dispute(session: AsyncSession, deposit: holds.Deposit) -> UUID | None:
    """An open case, or a decided one whose money nobody has shared out yet, freezes release."""
    for dispute in await disputes.for_ticket(session, deposit.ticket_id):
        if dispute.status in OPEN_DISPUTE:
            return dispute.id
        if (
            dispute.status == "resolved"
            and deposit.settled_dispute_id != dispute.id
            and deposit.funded_at is not None
            and dispute.resolved_at is not None
            and deposit.funded_at <= dispute.resolved_at
        ):
            return dispute.id
    return None


async def unallocated(session: AsyncSession, deposit: holds.Deposit) -> int:
    """Held money that no succeeded or running transfer has claimed."""
    running = sum(
        t.amount
        for t in await holds.transfers_of(session, deposit.id)
        if t.kind != "collect" and t.status in payments.OPEN
    )
    return deposit.funded_amount - deposit.released_amount - deposit.refunded_amount - running


# --- notices --------------------------------------------------------------------------------------


async def tell(
    session: AsyncSession,
    deposit: holds.Deposit,
    *,
    customer: str | None = None,
    shop: str | None = None,
    dedupe: str,
) -> None:
    ticket = await tickets.load_for_worker(session, deposit.ticket_id)
    if ticket is None:
        return
    base = {"ticket_id": str(ticket.id), "deposit_id": str(deposit.id), "amount": deposit.amount}
    if customer and deposit.customer_ref.startswith("u:"):
        await notifications.notify_in_app(
            session,
            user_id=UUID(deposit.customer_ref[2:]),
            kind=f"hold.{customer}",
            params={"request_id": str(ticket.request_id), **base},
            dedupe_key=f"hold.{customer}:{dedupe}",
        )
    if shop:
        await set_rls_context(session, business_id=deposit.business_id)
        for user_id in await businesses.member_ids(
            session, deposit.business_id, roles=("owner", "manager")
        ):
            await notifications.notify_in_app(
                session,
                user_id=user_id,
                kind=f"hold.shop_{shop}",
                params={"business_id": str(deposit.business_id), **base},
                dedupe_key=f"hold.shop_{shop}:{dedupe}:{user_id}",
            )


# --- instructions ---------------------------------------------------------------------------------


async def queue_out(
    session: AsyncSession,
    deposit: holds.Deposit,
    *,
    kind: str,
    amount: int,
    reason: str,
    provider: str,
    now: datetime,
    actor_id: UUID | None = None,
) -> holds.MoneyTransfer:
    """Order a release or a refund. The caller holds the deposit lock; the next poll sends it."""
    if amount <= 0 or amount > await unallocated(session, deposit):
        raise AppError("deposit.not_enough_held", status=409, title="Not that much is being held")
    share = 0
    if (
        kind == "release"
        and deposit.commission_bps
        and not await commissions.waived(session, deposit.ticket_id)
    ):
        counted = ("succeeded", *payments.OPEN)
        share = commission_rules.on_release(
            bps=deposit.commission_bps,
            amount=amount,
            earlier=[
                (t.amount, t.commission)
                for t in await holds.transfers_of(session, deposit.id)
                if t.kind == "release" and t.status in counted
            ],
        )
    deposit.stuck = None
    deposit.updated_at = now
    row = await holds.add(
        session,
        business_id=deposit.business_id,
        deposit_id=deposit.id,
        kind=kind,
        reason=reason,
        provider=provider,
        amount=amount,
        currency=deposit.currency,
        now=now,
        ttl=SEND_TTL,
        initiated_by=actor_id,
    )
    row.commission = share
    await audit.record(
        session,
        action=f"deposit.{kind}_ordered",
        entity_type="deposit",
        entity_id=deposit.id,
        actor_user_id=actor_id,
        actor_type="user" if actor_id else "system",
        meta={"amount": amount, "reason": reason},
    )
    return row


async def advance(
    session: AsyncSession,
    deposit_id: UUID,
    *,
    settings: Settings,
    provider: str | None,
    now: datetime,
) -> None:
    """Bring one deposit in line with its repair: expire the request, schedule or order a release,
    or return the money when the repair is cancelled. Safe to run any number of times."""
    deposit = await holds.get(session, deposit_id, lock=True)
    if deposit.status not in holds.LIVE:
        return
    ticket = await tickets.load_for_worker(session, deposit.ticket_id)
    if ticket is None:
        return
    open_collect = any(
        t.kind == "collect" and t.status in payments.OPEN
        for t in await holds.transfers_of(session, deposit.id)
    )
    if deposit.status == "requested":
        over = ticket.status in ("cancelled", "collected") or now >= deposit.expires_at
        if over and not open_collect:  # an open prompt is answered first
            deposit.status, deposit.updated_at = "cancelled", now
        return
    free = await unallocated(session, deposit)
    if provider is None or free <= 0 or deposit.stuck:
        return
    if ticket.status == "cancelled":
        if await blocking_dispute(session, deposit) is None:
            await queue_out(
                session,
                deposit,
                kind="refund",
                amount=free,
                reason="cancelled",
                provider=provider,
                now=now,
            )
        return
    if deposit.release_due_at is None:
        media = await tickets.parts_evidence(session, ticket.id)
        due = rules.release_at(
            deposit.milestone,
            status=ticket.status,
            parts_evidence=media,
            now=now,
            grace=timedelta(hours=settings.hold_release_grace_hours),
        )
        if due is None:
            return
        deposit.release_due_at, deposit.updated_at = due, now
        if due > now:
            await tell(session, deposit, customer="release_scheduled", dedupe=str(deposit.id))
    # Collection releases at once, even if a later date had been set.
    if ticket.status != "collected" and deposit.release_due_at > now:
        return
    if await blocking_dispute(session, deposit) is not None:
        return
    await queue_out(
        session,
        deposit,
        kind="release",
        amount=free,
        reason="collected" if ticket.status == "collected" else "milestone",
        provider=provider,
        now=now,
    )


async def advance_ticket(
    session: AsyncSession, ticket_id: UUID, *, settings: Settings, provider: str | None
) -> None:
    async with system_context(session):
        for deposit in await holds.for_ticket(session, ticket_id):
            await advance(session, deposit.id, settings=settings, provider=provider, now=utcnow())


# --- answers from the provider --------------------------------------------------------------------


async def _post(
    session: AsyncSession,
    row: holds.MoneyTransfer,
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
        currency=row.currency,
        ref_type=ref_type,
        ref_id=row.intent_id if row.intent_id and row.kind == "refund" else row.id,
        now=now,
    )


async def apply_status(
    session: AsyncSession, transfer_id: UUID, status: ProviderStatus, *, now: datetime
) -> str:
    """Returns 'held', 'released', 'refunded', 'review', 'failed', 'pending' or 'ignored'."""
    peek = await holds.transfer(session, transfer_id)
    deposit = await holds.get(session, peek.deposit_id, lock=True) if peek.deposit_id else None
    intent = await payments.get(session, peek.intent_id, lock=True) if peek.intent_id else None
    row = await holds.transfer(session, transfer_id, lock=True)
    if row.status in ("succeeded", "review"):
        return "ignored"
    if status.state == "pending":
        if row.status == "created":
            row.status = "pending"
        return "pending"
    if status.state == "failed":
        if row.status not in payments.OPEN:
            return "ignored"
        holds.finish(row, "failed", now)
        row.failure_code = status.failure_code or "other"
        metrics.inc("rekebo_money_transfers_total", kind=row.kind, outcome="failed")
        if deposit is not None and row.kind == "collect":
            await tell(session, deposit, customer="payment_failed", dedupe=str(row.id))
        elif deposit is not None:
            # Never retried by itself: the money stays on hold until a person looks.
            deposit.stuck, deposit.updated_at = f"{row.kind}_failed", now
            await tell(session, deposit, shop="problem", dedupe=str(row.id))
        return "failed"

    if row.kind != "collect":
        holds.finish(row, "succeeded", now)
        row.failure_code = None
        metrics.inc("rekebo_money_transfers_total", kind=row.kind, outcome="succeeded")
        if intent is not None:  # an unapplied invoice payment (S16) has gone back
            await _post(
                session, row, "psp_refund", "unapplied_receipts", "psp_clearing", row.amount, now
            )
            intent.resolution, intent.resolution_ref = "refunded", row.reference
            intent.resolved_by = row.initiated_by
            return "refunded"
        assert deposit is not None
        released = row.kind == "release"
        if released:
            deposit.released_amount += row.amount
        else:
            deposit.refunded_amount += row.amount
        await _post(
            session, row, f"hold_{row.kind}", "hold_obligation", "psp_hold", row.amount, now
        )
        if released and row.commission:
            await _post(
                session,
                row,
                "commission",
                "psp_clearing",
                "commission_revenue",
                row.commission,
                now,
            )
            metrics.inc("rekebo_commission_charges_total")
        deposit.updated_at = now
        left = deposit.funded_amount - deposit.released_amount - deposit.refunded_amount
        if deposit.status == "held" and left == 0:
            deposit.status, deposit.stuck = "closed", None
        word = "released" if released else "refunded"
        await tell(session, deposit, customer=word, shop=word, dedupe=str(row.id))
        return word

    # A collection succeeded. Even if we had given up on it, the money moved.
    assert deposit is not None
    if status.amount is None or status.amount <= 0:
        log.error("hold_success_without_amount", transfer_id=str(row.id))
        return "ignored"
    row.received = status.amount
    if status.currency != deposit.currency:
        holds.finish(row, "review", now)  # cannot be booked; staff read it from the provider
        log.warning("hold_needs_review", transfer_id=str(row.id), reason="currency")
        return "review"
    holds.finish(row, "succeeded", now)
    row.failure_code = None
    deposit.funded_amount += status.amount
    deposit.updated_at = now
    await _post(session, row, "hold_collect", "psp_hold", "hold_obligation", status.amount, now)
    fee = min(status.fee, status.amount)
    if fee > 0:  # Rekebo bears the provider's charge; commission comes at release
        row.fee = fee
        await _post(session, row, "psp_fee", "psp_fees", "psp_clearing", fee, now)
    metrics.inc("rekebo_money_transfers_total", kind="collect", outcome="succeeded")
    ticket = await tickets.load_for_worker(session, deposit.ticket_id)
    wrong = status.amount != deposit.amount
    if wrong or deposit.status != "requested" or (ticket and ticket.status == "cancelled"):
        # Money that should not be here goes straight back, without waiting for staff.
        if deposit.status == "cancelled":
            deposit.status = "held"  # until the refund lands it is being held
        await queue_out(
            session,
            deposit,
            kind="refund",
            amount=status.amount,
            reason="mismatch" if wrong else "late",
            provider=row.provider,
            now=now,
        )
        return "held"
    deposit.status, deposit.funded_at = "held", now
    await tell(session, deposit, customer="funded", shop="funded", dedupe=str(row.id))
    return "held"


async def record_sent(
    session: AsyncSession, transfer_id: UUID, result: CollectionResult, *, now: datetime
) -> None:
    """The provider accepted or refused an instruction."""
    row = await holds.transfer(session, transfer_id)
    if not result.accepted:
        if row.status == "created":
            await apply_status(
                session,
                transfer_id,
                ProviderStatus(state="failed", failure_code=result.failure_code),
                now=now,
            )
        return
    if row.deposit_id:
        await holds.get(session, row.deposit_id, lock=True)
    row = await holds.transfer(session, transfer_id, lock=True)
    row.provider_ref = row.provider_ref or result.provider_ref
    if row.status == "created":
        row.status = "pending"


async def book_rebate(
    session: AsyncSession, rebate_id: UUID, *, amount: int, currency: str, now: datetime
) -> None:
    """Commission given back by hand reduces revenue and what the provider owes us."""
    await ledger.post(
        session,
        lines=[
            ledger.Line("commission_revenue", "debit"),
            ledger.Line("psp_clearing", "credit"),
        ],
        amount=amount,
        currency=currency,
        ref_type="commission_rebate",
        ref_id=rebate_id,
        now=now,
    )


# --- the poll -------------------------------------------------------------------------------------


async def _collection_ref(session: AsyncSession, row: holds.MoneyTransfer) -> str:
    if row.intent_id:
        return (await payments.get(session, row.intent_id)).provider_ref or ""
    assert row.deposit_id
    funded = [
        t
        for t in await holds.transfers_of(session, row.deposit_id)
        if t.kind == "collect" and t.status == "succeeded"
    ]
    # The newest collection of at least this size is the money being moved.
    fitting = [t for t in funded if (t.received or 0) >= row.amount] or funded
    return (fitting[-1].provider_ref or "") if fitting else ""


async def _instruction(session: AsyncSession, transfer_id: UUID) -> TransferRequest | None:
    """What to send for an unsent release or refund, after a last look at whether we still may."""
    row = await holds.transfer(session, transfer_id)
    deposit = await holds.get(session, row.deposit_id, lock=True) if row.deposit_id else None
    phone = None
    if row.kind == "release":
        assert deposit is not None
        # A case opened after the release was ordered stops it, unless a settlement ordered it.
        if row.reason != "dispute" and await blocking_dispute(session, deposit) is not None:
            row = await holds.transfer(session, transfer_id, lock=True)
            holds.finish(row, "failed", utcnow())
            row.failure_code = "disputed"
            return None
        phone = (
            await identity.phone_of(session, deposit.payee_user_id)
            if deposit.payee_user_id
            else None
        )
        if phone is None:
            await apply_status(
                session,
                transfer_id,
                ProviderStatus(state="failed", failure_code="unreachable"),
                now=utcnow(),
            )
            return None
    assert row.kind != "collect"
    return TransferRequest(
        reference=row.reference,
        kind="release" if row.kind == "release" else "refund",
        collection_ref=await _collection_ref(session, row),
        amount=row.amount,
        currency=row.currency,
        phone=phone,
        commission=row.commission,
    )


async def check(
    sessions: async_sessionmaker[AsyncSession], provider: PaymentProvider, transfer_id: UUID
) -> str:
    """Send an unsent instruction, or ask about a sent one and apply the answer."""
    async with sessions() as session, session.begin(), system_context(session):
        row = await holds.transfer(session, transfer_id)
        if row.status not in payments.OPEN or row.provider != provider.name:
            return "ignored"
        kind, status_now = row.kind, row.status
        reference, provider_ref = row.reference, row.provider_ref
        ask = None
        if kind != "collect" and status_now == "created":
            ask = await _instruction(session, transfer_id)
            if ask is None:
                return "ignored"
    status: ProviderStatus | None = None
    result: CollectionResult | None = None
    try:
        if ask is not None:
            result = await provider.transfer(ask)  # same reference on every resend
        else:
            status = await provider.status(reference=reference, provider_ref=provider_ref)
    except ProviderUnavailable:
        pass
    now = utcnow()
    async with sessions() as session, session.begin(), system_context(session):
        if result is not None:
            await record_sent(session, transfer_id, result, now=now)
        outcome = "pending"
        if status is not None:
            outcome = await apply_status(session, transfer_id, status, now=now)
        if outcome == "pending":
            row = await holds.transfer(session, transfer_id)
            if row.deposit_id:
                await holds.get(session, row.deposit_id, lock=True)
            row = await holds.transfer(session, transfer_id, lock=True)
            if row.status in payments.OPEN:
                # Only a collection expires, and never on silence from an unreachable provider.
                if row.kind == "collect" and status is not None and now >= row.expires_at:
                    holds.finish(row, "expired", now)
                    row.failure_code = "timeout"
                    return "expired"
                holds.schedule_next(row, now)
    return outcome


async def poll(
    sessions: async_sessionmaker[AsyncSession],
    provider: PaymentProvider | None,
    settings: Settings | None = None,
) -> dict[str, int]:
    """Order the releases that have come due, then push every open instruction forward."""
    done = {"checked": 0, "failed": 0}
    if provider is None:
        return done
    settings = settings or get_settings()
    async with sessions() as session, session.begin(), system_context(session):
        due = await holds.release_due_ids(session, now=utcnow(), limit=PAGE)
    for deposit_id in due:
        try:
            async with sessions() as session, session.begin(), system_context(session):
                await advance(
                    session, deposit_id, settings=settings, provider=provider.name, now=utcnow()
                )
        except Exception as exc:
            done["failed"] += 1
            log.error("deposit_advance_failed", exc_type=type(exc).__name__)
    async with sessions() as session, session.begin(), system_context(session):
        ids = await holds.due_ids(session, now=utcnow(), limit=PAGE)
    for transfer_id in ids:
        try:
            await check(sessions, provider, transfer_id)
            done["checked"] += 1
        except Exception as exc:
            done["failed"] += 1
            log.error("transfer_check_failed", exc_type=type(exc).__name__)
    return done


async def sweep(
    sessions: async_sessionmaker[AsyncSession], settings: Settings, provider: str | None
) -> int:
    """Hourly: catch anything a lost event or late evidence photo left behind."""
    async with sessions() as session, session.begin(), system_context(session):
        ids = await holds.held_ids(session, limit=500)
        await holds.forget_phones(session, now=utcnow())
    for deposit_id in ids:
        async with sessions() as session, session.begin(), system_context(session):
            await advance(session, deposit_id, settings=settings, provider=provider, now=utcnow())
    return len(ids)
