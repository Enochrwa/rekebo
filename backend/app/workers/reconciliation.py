"""Reconciliation composition (S17): the provider's file against attempts and transfers, and the
ledger against the rows it summarises. Runs inside the system context."""

import hashlib
from datetime import date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.metrics import registry as metrics
from app.modules.ledger import service as ledger
from app.modules.payments import service as payments
from app.modules.payments.service import commission as commissions
from app.modules.payments.service import reconcile
from app.modules.payments.service.holds import (
    Deposit,
    MoneyTransfer,
    ReconciliationItem,
    ReconciliationRun,
)

log = structlog.get_logger()
KIGALI = ZoneInfo("Africa/Kigali")


async def _ours(
    session: AsyncSession, provider: str, start: datetime, end: datetime
) -> dict[str, reconcile.Row]:
    rows: dict[str, reconcile.Row] = {}
    intent = payments.PaymentIntent
    found = await session.execute(
        select(intent).where(
            intent.provider == provider,
            intent.received.is_not(None),
            intent.completed_at >= start,
            intent.completed_at < end,
        )
    )
    for i in found.scalars():
        rows[i.reference] = reconcile.Row(
            i.reference, "collect", i.received or 0, i.fee, i.currency
        )
        if i.resolution == "refunded" and i.resolution_ref and i.resolution_ref[:4] != "MOV-":
            # Sent back by hand in the provider's dashboard: expect its transaction id.
            rows[i.resolution_ref] = reconcile.Row(
                i.resolution_ref, "refund", i.received or 0, 0, i.currency
            )
    moved = await session.execute(
        select(MoneyTransfer).where(
            MoneyTransfer.provider == provider,
            MoneyTransfer.status.in_(("succeeded", "review")),
            MoneyTransfer.completed_at >= start,
            MoneyTransfer.completed_at < end,
        )
    )
    for t in moved.scalars():
        amount = t.received if t.kind == "collect" and t.received is not None else t.amount
        rows[t.reference] = reconcile.Row(
            t.reference, t.kind, amount, t.fee, t.currency, t.commission
        )
    # Commission given back by hand in the provider's dashboard (S18).
    for r in await commissions.rebates(session, start=start, end=end):
        rows[r.provider_ref] = reconcile.Row(r.provider_ref, "refund", r.amount, 0, r.currency, 0)
    return rows


async def run(
    session: AsyncSession,
    *,
    provider: str,
    period_from: date,
    period_to: date,
    text: str,
    actor_id: UUID,
    now: datetime,
) -> ReconciliationRun:
    if period_to < period_from or (period_to - period_from).days > 31:
        raise AppError("reconciliation.period_invalid", status=422, title="Pick up to 31 days")
    try:
        theirs = reconcile.parse(text)
    except reconcile.BadFile as exc:
        raise AppError(
            "reconciliation.file_invalid",
            status=422,
            title="The file is not in the expected shape",
            extra={"at": str(exc)},
        ) from exc
    # Days are the provider's and ours: Kigali.
    start = datetime.combine(period_from, time.min, KIGALI)
    end = datetime.combine(period_to + timedelta(days=1), time.min, KIGALI)
    ours = await _ours(session, provider, start, end)
    known: set[str] = set()
    references = [r.reference for r in theirs if r.reference not in ours]
    if references:
        for model in (payments.PaymentIntent, MoneyTransfer):
            found = await session.execute(
                select(model.reference).where(model.reference.in_(references))
            )
            known |= set(found.scalars())
    matched, issues = reconcile.compare(ours, theirs, known=known)
    record = ReconciliationRun(
        provider=provider,
        period_from=period_from,
        period_to=period_to,
        file_sha256=hashlib.sha256(text.encode()).hexdigest(),
        matched=matched,
        issues=len(issues),
        created_by=actor_id,
        created_at=now,
    )
    session.add(record)
    await session.flush()
    session.add_all(
        ReconciliationItem(
            run_id=record.id, reference=i.reference, issue=i.issue, ours=i.ours, theirs=i.theirs
        )
        for i in issues
    )
    await session.flush()
    metrics.inc("rekebo_reconciliations_total", outcome="issues" if issues else "clean")
    return record


async def books(session: AsyncSession) -> list[tuple[str, int, int]]:
    """(check, expected, actual) in RWF. Any difference means the books need a person."""
    balance = {
        code: total
        for code, currency, total in await ledger.trial_balance(session)
        if currency == "RWF"
    }
    held = int(
        (
            await session.execute(
                select(
                    func.coalesce(
                        func.sum(
                            Deposit.funded_amount
                            - Deposit.released_amount
                            - Deposit.refunded_amount
                        ),
                        0,
                    )
                )
            )
        ).scalar_one()
    )
    intent = payments.PaymentIntent
    unapplied = int(
        (
            await session.execute(
                select(func.coalesce(func.sum(intent.received), 0)).where(
                    intent.status == "review",
                    intent.resolution.is_(None),
                    intent.currency == "RWF",
                )
            )
        ).scalar_one()
    )
    earned = sum(
        m.commission
        for m in await commissions.movements(session, charged_only=True)
        if m.currency == "RWF"
    )
    given_back = sum(r.amount for r in await commissions.rebates(session) if r.currency == "RWF")
    return [
        ("commission_revenue", earned - given_back, -balance.get("commission_revenue", 0)),
        ("ledger_balances", 0, sum(balance.values())),
        ("provider_holds", held, balance.get("psp_hold", 0)),
        ("hold_obligation", held, -balance.get("hold_obligation", 0)),
        ("unapplied_receipts", unapplied, -balance.get("unapplied_receipts", 0)),
    ]


async def report_books(session: AsyncSession) -> None:
    for name, expected, actual in await books(session):
        if expected != actual:
            metrics.inc("rekebo_books_mismatch_total", check=name)
            log.error("books_mismatch", check=name, expected=expected, actual=actual)
