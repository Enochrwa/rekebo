"""Double-entry ledger (ADR-0013). Rekebo holds no customer funds. These books cover its own
subscription income, plus a memorandum pair that mirrors deposits the payment provider is holding
(ADR-0036). Callers run inside the RLS system context."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.uuid7 import uuid7
from app.modules.ledger.models import LedgerAccount, LedgerEntry

KINDS = {
    "receivable": "asset",
    "momo_clearing": "clearing",
    "subscription_revenue": "revenue",
    # S16: money the payment provider has collected for us and not yet settled.
    "psp_clearing": "clearing",
    "psp_fees": "expense",
    "unapplied_receipts": "liability",  # received, but no invoice could take it
    # S17: memorandum pair for deposits. The provider, not Rekebo, holds this money.
    "psp_hold": "clearing",
    "hold_obligation": "liability",
    # S18: Rekebo's share of released deposits; the provider owes it to us until settlement.
    "commission_revenue": "revenue",
    # S22 (Cheki): the customer pays the inspector directly. Rekebo's share is owed to it by the
    # inspector; the second pair is a memorandum of what the inspector kept.
    "inspector_receivable": "asset",
    "inspection_revenue": "revenue",
    "cheki_paid_direct": "clearing",
    "cheki_inspector_share": "clearing",
    # S23: what Rekebo owes field agents for verified, working shops.
    "agent_commission_expense": "expense",
    "agent_payable": "liability",
}


@dataclass(frozen=True)
class Line:
    code: str
    direction: str  # 'debit' | 'credit'
    business_id: UUID | None = None  # None and no inspector: a platform account
    inspector_id: UUID | None = None
    agent_id: UUID | None = None


async def _account(session: AsyncSession, line: Line, currency: str) -> UUID:
    owner_id = line.business_id or line.inspector_id or line.agent_id
    owner_type = (
        "business"
        if line.business_id
        else "inspector"
        if line.inspector_id
        else "agent"
        if line.agent_id
        else "platform"
    )
    found = (
        await session.execute(
            select(LedgerAccount.id).where(
                LedgerAccount.owner_type == owner_type,
                LedgerAccount.owner_id == owner_id,
                LedgerAccount.code == line.code,
                LedgerAccount.currency == currency,
            )
        )
    ).scalar_one_or_none()
    if found:
        return found
    account = LedgerAccount(
        owner_type=owner_type,
        owner_id=owner_id,
        code=line.code,
        kind=KINDS[line.code],
        currency=currency,
    )
    session.add(account)
    await session.flush()
    return account.id


async def post(
    session: AsyncSession,
    *,
    lines: list[Line],
    amount: int,
    currency: str,
    ref_type: str,
    ref_id: UUID,
    now: datetime,
) -> UUID:
    """One balanced transaction. A second posting for the same reference is refused by the DB."""
    txn = uuid7()
    for line in lines:
        session.add(
            LedgerEntry(
                txn_id=txn,
                account_id=await _account(session, line, currency),
                direction=line.direction,
                amount=amount,
                currency=currency,
                ref_type=ref_type,
                ref_id=ref_id,
                at=now,
            )
        )
    await session.flush()
    return txn


async def trial_balance(session: AsyncSession) -> list[tuple[str, str, int]]:
    """(account code, currency, debits minus credits), summed over all owners."""
    signed = case((LedgerEntry.direction == "debit", LedgerEntry.amount), else_=-LedgerEntry.amount)
    rows = await session.execute(
        select(LedgerAccount.code, LedgerEntry.currency, func.sum(signed))
        .join(LedgerEntry, LedgerEntry.account_id == LedgerAccount.id)
        .group_by(LedgerAccount.code, LedgerEntry.currency)
        .order_by(LedgerAccount.code)
    )
    return [(code, currency, int(total)) for code, currency, total in rows.all()]


async def inspector_balances(session: AsyncSession, ids: list[UUID]) -> dict[UUID, int]:
    """What each inspector owes Rekebo (negative: Rekebo owes them), from the books."""
    if not ids:
        return {}
    signed = case((LedgerEntry.direction == "debit", LedgerEntry.amount), else_=-LedgerEntry.amount)
    rows = await session.execute(
        select(LedgerAccount.owner_id, func.sum(signed))
        .join(LedgerEntry, LedgerEntry.account_id == LedgerAccount.id)
        .where(
            LedgerAccount.owner_type == "inspector",
            LedgerAccount.code == "inspector_receivable",
            LedgerAccount.owner_id.in_(ids),
        )
        .group_by(LedgerAccount.owner_id)
    )
    return {owner: int(total) for owner, total in rows.all()}
