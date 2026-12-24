"""Billing composition (S13): joins subscriptions to shops, enquiries and notices.

Used by the API and by the hourly sweep. Every function expects the RLS system context."""

from datetime import datetime
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.rls import set_rls_context
from app.modules.billing import service as entitlements
from app.modules.billing.models import ProofWindow
from app.modules.billing.service import subscriptions as billing
from app.modules.businesses import service as businesses
from app.modules.notifications import service as notifications
from app.modules.payments import service as payments
from app.modules.requests import service as requests

log = structlog.get_logger()
PAGE = 200


async def shop_context(session: AsyncSession, business_id: UUID) -> None:
    """Point tenant policies at one shop (platform roles already set are kept)."""
    await set_rls_context(session, business_id=business_id)


async def enquiries(
    session: AsyncSession,
    business_id: UUID,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
) -> int:
    await shop_context(session, business_id)
    members = await businesses.member_ids(
        session, business_id, roles=("owner", "manager", "technician", "cashier")
    )
    return await requests.genuine_enquiries(
        session,
        business_id=business_id,
        exclude_refs={f"u:{m}" for m in members},
        since=since,
        until=until,
    )


async def proof_progress(
    session: AsyncSession, business_id: UUID, *, now: datetime
) -> tuple[int, int, bool]:
    """(enquiries so far, needed, unlocked). Unlocking is permanent."""
    needed = (await billing.settings(session)).unlock_enquiries
    count = await enquiries(session, business_id)
    account = await billing.account(session, business_id)
    if account.proof_unlocked_at is None and count >= needed:
        account.proof_unlocked_at = now
        await session.flush()
    return count, needed, account.proof_unlocked_at is not None


async def notify(
    session: AsyncSession,
    business_id: UUID,
    kind: str,
    *,
    dedupe: str,
    **params: object,
) -> None:
    await shop_context(session, business_id)
    for owner in await businesses.member_ids(session, business_id, roles=("owner",)):
        await notifications.notify_in_app(
            session,
            user_id=owner,
            kind=kind,
            params={"business_id": str(business_id), **params},
            dedupe_key=f"{kind}:{dedupe}",
        )


async def apply_plan(session: AsyncSession, business_id: UUID, plan_code: str) -> None:
    plan = await billing.plan_named(session, plan_code)
    await shop_context(session, business_id)
    await businesses.set_plan(session, business_id=business_id, plan_id=plan.id)


async def apply_plan_id(session: AsyncSession, business_id: UUID, plan_id: UUID) -> None:
    await shop_context(session, business_id)
    await businesses.set_plan(session, business_id=business_id, plan_id=plan_id)


async def _settle_window(session: AsyncSession, window: ProofWindow, now: datetime) -> None:
    business_id = window.business_id
    count = await enquiries(session, business_id, since=window.starts_at, until=window.ends_at)
    if await billing.settle_window(session, window, enquiries=count):
        sub = await billing.subscription(session, business_id)
        if sub is not None:
            await apply_plan_id(session, business_id, sub.plan_id)
        await notify(
            session,
            business_id,
            "billing.proof_credit",
            dedupe=str(window.id),
            count=count,
            target=window.target,
        )


async def _advance(session: AsyncSession, sub_business_id: UUID, now: datetime) -> None:
    sub = await billing.subscription(session, sub_business_id)
    # Re-read: a free month credited in this same sweep may have moved the date.
    if sub is None or sub.status == "ended" or sub.period_end > now + billing.RENEW_AHEAD:
        return
    cfg = await billing.settings(session)
    key = f"{sub.id}:{sub.period_end.date()}"
    if now >= sub.period_end:
        pending = await billing.unpaid(session, sub.business_id)
        if pending is not None:  # hold it still: a provider callback may be settling it now
            pending = await billing.invoice_for_update(session, pending.id)
            if pending.status not in billing.UNPAID:
                return  # just paid; the next sweep sees the new period
        # A payment waiting for our check, or for the payer's answer, never costs the plan.
        checking = pending is not None and (
            pending.status == "submitted"
            or await payments.in_flight(session, pending.id) is not None
        )
        grace_over = (now - sub.period_end).days >= cfg.grace_days
        if not checking and (sub.cancel_at_period_end or grace_over):
            sub.status = "ended"
            if pending is not None and pending.status == "open":
                await billing.void(session, pending, now=now)
            await apply_plan(session, sub.business_id, "free")
            await notify(session, sub.business_id, "billing.ended", dedupe=key)
        elif sub.status == "active":
            sub.status = "past_due"
            await notify(session, sub.business_id, "billing.past_due", dedupe=key)
    elif (
        not sub.cancel_at_period_end
        and await billing.unpaid(session, sub.business_id) is None
        and not await billing.renewal_was_issued(session, sub)
    ):
        await shop_context(session, sub.business_id)
        if (await businesses.get_business(session, sub.business_id)).status != "active":
            return  # a suspended or closed shop is not billed
        plan = next(p for p in await billing.plans(session) if p.id == sub.plan_id)
        if plan.is_active and plan.price > 0:
            invoice = await billing.create_invoice(
                session, business_id=sub.business_id, plan=plan, months=1, now=now
            )
            await notify(
                session,
                sub.business_id,
                "billing.invoice_issued",
                dedupe=str(invoice.id),
                amount=invoice.amount,
            )
    await session.flush()


async def _end_pilot(session: AsyncSession, business_id: UUID, now: datetime) -> None:
    # "No pay until N genuine enquiries": an unproven shop stays on the generous pilot plan.
    _, _, unlocked = await proof_progress(session, business_id, now=now)
    if not unlocked:
        return
    account = await billing.account(session, business_id)
    sub = await billing.subscription(session, business_id)
    if sub is None or sub.status == "ended":
        await shop_context(session, business_id)
        shop = await businesses.get_business(session, business_id)
        if await entitlements.plan_code(session, plan_id=shop.plan_id) == "pilot":
            await apply_plan(session, business_id, "free")
            await notify(session, business_id, "billing.pilot_ended", dedupe=str(business_id))
    account.pilot_ends_at = None
    await session.flush()


async def sweep(session: AsyncSession, *, now: datetime) -> dict[str, int]:
    """Each item in its own savepoint: one bad row never stalls the others."""
    done = {"windows": 0, "subscriptions": 0, "pilots": 0, "failed": 0}
    jobs = (
        [
            ("windows", w, _settle_window)
            for w in await billing.due_windows(session, now=now, limit=PAGE)
        ],
        [
            ("subscriptions", s.business_id, _advance)
            for s in await billing.due_subscriptions(session, now=now, limit=PAGE)
        ],
    )
    for group in jobs:
        for name, item, job in group:
            await _run(session, done, name, job, item, now)
    for acct in await billing.pilot_ended(session, now=now, limit=PAGE):
        await _run(session, done, "pilots", _end_pilot, acct.business_id, now)
    return done


async def _run(session, done, name, job, item, now) -> None:  # type: ignore[no-untyped-def]
    try:
        async with session.begin_nested():
            await job(session, item, now)
        done[name] += 1
    except Exception as exc:
        done["failed"] += 1
        log.error("billing_item_failed", job=name, exc_type=type(exc).__name__)
