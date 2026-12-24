"""Subscriptions paid by manual mobile money (S13). ADR-0032.

Everything here runs inside the RLS system context, after the caller has proved who is asking.
Facts that live in other modules (enquiry counts, shop membership) are passed in."""

import re
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFound
from app.core.public_code import new_public_code
from app.db.uuid7 import uuid7
from app.modules.billing.models import (
    BillingAccount,
    BillingSettings,
    Invoice,
    Plan,
    ProofWindow,
    Subscription,
)
from app.modules.ledger import service as ledger

MONTH = timedelta(days=30)
RENEW_AHEAD = timedelta(days=7)
MONTH_CHOICES = (1, 3, 12)
UNPAID = ("open", "submitted")
_TXN = re.compile(r"^[A-Z0-9.\-]{6,40}$")


def _fail(code: str, title: str, status: int = 409, **extra: object) -> AppError:
    return AppError(code, status=status, title=title, extra=dict(extra) or None)


async def settings(session: AsyncSession) -> BillingSettings:
    return (await session.execute(select(BillingSettings))).scalar_one()


async def account(
    session: AsyncSession, business_id: UUID, *, lock: bool = False
) -> BillingAccount:
    stmt = select(BillingAccount).where(BillingAccount.business_id == business_id)
    if lock:
        stmt = stmt.with_for_update()
    row = (await session.execute(stmt)).scalar_one_or_none()
    if row is None:  # two first visits at once must not collide
        await session.execute(
            insert(BillingAccount)
            .values(id=uuid7(), business_id=business_id)
            .on_conflict_do_nothing(index_elements=["business_id"])
        )
        row = (await session.execute(stmt)).scalar_one()
    return row


async def renewal_was_issued(session: AsyncSession, sub: Subscription) -> bool:
    """True once this period has had its renewal invoice, even if the owner cancelled it."""
    due_days = (await settings(session)).invoice_due_days
    cutoff = sub.period_end - RENEW_AHEAD + timedelta(days=due_days)
    found = await session.execute(
        select(Invoice.id)
        .where(Invoice.business_id == sub.business_id, Invoice.due_at >= cutoff)
        .limit(1)
    )
    return found.first() is not None


async def plans(session: AsyncSession) -> list[Plan]:
    rows = await session.execute(select(Plan).order_by(Plan.price, Plan.code))
    return list(rows.scalars())


async def plan_named(session: AsyncSession, code: str) -> Plan:
    plan = (await session.execute(select(Plan).where(Plan.code == code))).scalar_one_or_none()
    if plan is None:
        raise NotFound("billing.plan_not_found")
    return plan


async def set_plan_offer(session: AsyncSession, *, code: str, price: int, is_active: bool) -> Plan:
    plan = await plan_named(session, code)
    if code in ("free", "pilot") and price != 0:
        raise _fail("billing.plan_fixed", "This plan has no price", 422)
    if code not in ("free", "pilot") and is_active and price <= 0:
        raise _fail("billing.price_required", "Set a price before offering the plan", 422)
    if code not in ("free", "pilot"):
        await session.execute(
            text("SELECT rk_set_plan_offer(:c, :p, :a)"), {"c": code, "p": price, "a": is_active}
        )
        await session.refresh(plan)
    return plan


async def subscription(session: AsyncSession, business_id: UUID) -> Subscription | None:
    return (
        await session.execute(select(Subscription).where(Subscription.business_id == business_id))
    ).scalar_one_or_none()


async def invoices(session: AsyncSession, business_id: UUID, *, limit: int = 24) -> list[Invoice]:
    rows = await session.execute(
        select(Invoice)
        .where(Invoice.business_id == business_id)
        .order_by(Invoice.created_at.desc(), Invoice.id.desc())
        .limit(limit)
    )
    return list(rows.scalars())


async def invoices_by_status(
    session: AsyncSession, status: str, *, limit: int = 100
) -> list[Invoice]:
    rows = await session.execute(
        select(Invoice)
        .where(Invoice.status == status)
        .order_by(Invoice.submitted_at, Invoice.created_at)
        .limit(limit)
    )
    return list(rows.scalars())


async def unpaid(session: AsyncSession, business_id: UUID) -> Invoice | None:
    return (
        await session.execute(
            select(Invoice).where(Invoice.business_id == business_id, Invoice.status.in_(UNPAID))
        )
    ).scalar_one_or_none()


async def invoice_for_update(
    session: AsyncSession, invoice_id: UUID, *, business_id: UUID | None = None, fresh: bool = True
) -> Invoice:
    """Locked, and re-read even if this session saw the row before it was locked."""
    stmt = (
        select(Invoice)
        .where(Invoice.id == invoice_id)
        .with_for_update()
        .execution_options(populate_existing=fresh)
    )
    if business_id:
        stmt = stmt.where(Invoice.business_id == business_id)
    row = (await session.execute(stmt)).scalar_one_or_none()
    if row is None:
        raise NotFound("billing.invoice_not_found")
    return row


async def invoice(session: AsyncSession, invoice_id: UUID) -> Invoice:
    row = await session.get(Invoice, invoice_id)
    if row is None:
        raise NotFound("billing.invoice_not_found")
    return row


async def create_invoice(
    session: AsyncSession, *, business_id: UUID, plan: Plan, months: int, now: datetime
) -> Invoice:
    if months not in MONTH_CHOICES:
        raise _fail("billing.months_invalid", "Choose 1, 3 or 12 months", 422)
    if not plan.is_active or plan.price <= 0:
        raise _fail("billing.plan_unavailable", "This plan is not on sale", 422)
    await account(session, business_id, lock=True)  # one invoice at a time per shop
    if await unpaid(session, business_id):
        raise _fail("billing.invoice_open", "Pay or cancel the open invoice first")
    cfg = await settings(session)
    invoice = Invoice(
        business_id=business_id,
        plan_id=plan.id,
        reference=f"RKB-{new_public_code()[:8]}",
        months=months,
        amount=plan.price * months,
        currency=plan.currency,
        status="open",
        due_at=now + timedelta(days=cfg.invoice_due_days),
    )
    session.add(invoice)
    await session.flush()
    await ledger.post(
        session,
        lines=[
            ledger.Line("receivable", "debit", business_id),
            ledger.Line("subscription_revenue", "credit"),
        ],
        amount=invoice.amount,
        currency=invoice.currency,
        ref_type="invoice",
        ref_id=invoice.id,
        now=now,
    )
    return invoice


async def void(session: AsyncSession, invoice: Invoice, *, now: datetime) -> None:
    if invoice.status != "open":  # a submitted payment must be decided, not discarded
        raise _fail("billing.invoice_state", "Only an unpaid invoice can be cancelled")
    invoice.status = "void"
    await ledger.post(
        session,
        lines=[
            ledger.Line("subscription_revenue", "debit"),
            ledger.Line("receivable", "credit", invoice.business_id),
        ],
        amount=invoice.amount,
        currency=invoice.currency,
        ref_type="invoice_void",
        ref_id=invoice.id,
        now=now,
    )


async def submit_payment(
    session: AsyncSession, invoice: Invoice, *, momo_txn_id: str, now: datetime
) -> None:
    txn = "".join(momo_txn_id.split()).upper()
    if not _TXN.fullmatch(txn):
        raise _fail("billing.txn_invalid", "That is not a transaction ID", 422)
    if invoice.status != "open":
        raise _fail("billing.invoice_state", "This invoice is not waiting for payment")
    try:
        async with session.begin_nested():
            invoice.status, invoice.momo_txn_id = "submitted", txn
            invoice.submitted_at, invoice.reject_reason = now, None
            await session.flush()
    except IntegrityError as exc:
        raise _fail("billing.txn_used", "That transaction ID was already used") from exc


async def confirm(
    session: AsyncSession,
    invoice: Invoice,
    *,
    amount_received: int,
    actor_id: UUID,
    now: datetime,
) -> Subscription:
    """Staff confirm a manual mobile-money payment."""
    if invoice.status != "submitted":
        raise _fail("billing.invoice_state", "There is no payment to confirm")
    if amount_received != invoice.amount:
        raise _fail("billing.amount_mismatch", "The amount received differs", 422)
    invoice.decided_by = actor_id
    return await settle(
        session, invoice, clearing="momo_clearing", ref_type="payment", ref_id=invoice.id, now=now
    )


async def settle(
    session: AsyncSession,
    invoice: Invoice,
    *,
    clearing: str,
    ref_type: str,
    ref_id: UUID,
    now: datetime,
) -> Subscription:
    """Mark an unpaid invoice paid from money already received, and extend the subscription."""
    if invoice.status not in UNPAID:
        raise _fail("billing.invoice_state", "This invoice is not waiting for payment")
    invoice.status, invoice.paid_at, invoice.reject_reason = "paid", now, None
    await ledger.post(
        session,
        lines=[
            ledger.Line(clearing, "debit"),
            ledger.Line("receivable", "credit", invoice.business_id),
        ],
        amount=invoice.amount,
        currency=invoice.currency,
        ref_type=ref_type,
        ref_id=ref_id,
        now=now,
    )
    sub = await subscription(session, invoice.business_id)
    running = sub is not None and sub.status != "ended"
    start = sub.period_end if sub is not None and running else now
    end = start + MONTH * invoice.months
    if sub is None:
        sub = Subscription(business_id=invoice.business_id, period_start=start, period_end=end)
        session.add(sub)
    elif not running:
        sub.period_start = start
    sub.plan_id, sub.period_end, sub.cancel_at_period_end = invoice.plan_id, end, False
    sub.status = "active" if end > now else "past_due"
    target = (await settings(session)).monthly_guarantee
    for month in range(invoice.months):
        session.add(
            ProofWindow(
                business_id=invoice.business_id,
                invoice_id=invoice.id,
                starts_at=start + MONTH * month,
                ends_at=start + MONTH * (month + 1),
                target=target,
                status="pending",
            )
        )
    await session.flush()
    return sub


async def reject(session: AsyncSession, invoice: Invoice, *, reason: str, actor_id: UUID) -> None:
    if invoice.status != "submitted":
        raise _fail("billing.invoice_state", "There is no payment to reject")
    invoice.status, invoice.momo_txn_id, invoice.submitted_at = "open", None, None
    invoice.reject_reason, invoice.decided_by = reason, actor_id
    await session.flush()


async def due_windows(session: AsyncSession, *, now: datetime, limit: int) -> list[ProofWindow]:
    rows = await session.execute(
        select(ProofWindow)
        .where(ProofWindow.status == "pending", ProofWindow.ends_at <= now)
        .order_by(ProofWindow.ends_at, ProofWindow.id)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    return list(rows.scalars())


async def windows(
    session: AsyncSession, business_id: UUID, *, limit: int = 12
) -> list[ProofWindow]:
    rows = await session.execute(
        select(ProofWindow)
        .where(ProofWindow.business_id == business_id)
        .order_by(ProofWindow.starts_at.desc())
        .limit(limit)
    )
    return list(rows.scalars())


async def settle_window(session: AsyncSession, window: ProofWindow, *, enquiries: int) -> bool:
    """Record the count; a missed target adds one free month. Returns True when credited."""
    window.enquiries = enquiries
    if enquiries >= window.target:
        window.status = "met"
        return False
    window.status = "credited"
    sub = await subscription(session, window.business_id)
    if sub is not None:  # a lapsed subscription comes back for the month it is owed
        base = max(sub.period_end, window.ends_at) if sub.status == "ended" else sub.period_end
        sub.period_end = base + MONTH
        sub.status = "active"
    await session.flush()
    return True


async def due_subscriptions(
    session: AsyncSession, *, now: datetime, limit: int
) -> list[Subscription]:
    rows = await session.execute(
        select(Subscription)
        .where(Subscription.status != "ended", Subscription.period_end <= now + RENEW_AHEAD)
        .order_by(Subscription.period_end, Subscription.id)
        .limit(limit)
    )
    return list(rows.scalars())


async def pilot_ended(session: AsyncSession, *, now: datetime, limit: int) -> list[BillingAccount]:
    rows = await session.execute(
        select(BillingAccount).where(BillingAccount.pilot_ends_at <= now).limit(limit)
    )
    return list(rows.scalars())
