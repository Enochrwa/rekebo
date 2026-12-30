"""Field-agent payouts (Sprint 23, ADR-0042).

One earning per shop, ever, for the agent who onboarded it, once the shop is claimed, verified,
active and has done work recently. Earnings are grouped into one payout per agent, which staff
approve and then mark paid with the mobile-money reference. Rekebo pays from its own money; no
customer funds are involved. Every function runs in the context `ops_context` sets."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, Forbidden, NotFound
from app.db.rls import set_rls_context
from app.modules.ledger import service as ledger
from app.modules.payouts.models import AgentEarning, AgentPayout

ACTIVE_WITHIN = timedelta(days=30)

# What makes a shop worth paying for. Kept in one place: accrual and re-checks both use it.
ELIGIBLE = """
  o.status = 'claimed'
  AND b.status = 'active'
  AND b.verification_tier IN ('verified', 'trusted')
  AND o.claimed_by_user_id IS DISTINCT FROM o.agent_user_id
  AND (EXISTS (SELECT 1 FROM quotes q WHERE q.business_id = b.id AND q.sent_at >= :since)
       OR EXISTS (SELECT 1 FROM tickets t WHERE t.business_id = b.id AND t.created_at >= :since))
"""


@asynccontextmanager
async def ops_context(session: AsyncSession) -> AsyncIterator[None]:
    """Trusted server work that also needs the staff read policies (shops, quotes, tickets).
    Restores the previous roles on the way out."""
    previous = await session.scalar(text("SELECT current_setting('app.platform_roles', true)"))
    await session.execute(text("SELECT set_config('app.platform_roles', 'admin,system', true)"))
    try:
        yield
        await session.flush()
    finally:
        if session.is_active:
            await session.execute(
                text("SELECT set_config('app.platform_roles', :r, true)"), {"r": previous or ""}
            )


async def _is_member(session: AsyncSession, user_id: UUID, business_id: UUID) -> bool:
    previous = await session.scalar(text("SELECT current_setting('app.user_id', true)"))
    await set_rls_context(session, user_id=user_id)
    found = await session.scalar(
        text("SELECT 1 FROM memberships WHERE user_id = :u AND business_id = :b"),
        {"u": user_id, "b": business_id},
    )
    await set_rls_context(session, user_id=UUID(previous) if previous else None)
    return found is not None


def _post_lines(agent_id: UUID, *, reverse: bool = False) -> list[ledger.Line]:
    there, back = ("credit", "debit") if reverse else ("debit", "credit")
    return [
        ledger.Line("agent_commission_expense", there),
        ledger.Line("agent_payable", back, agent_id=agent_id),
    ]


async def accrue(session: AsyncSession, *, amount: int, currency: str, now: datetime) -> int:
    """Idempotent: a shop that already earned is skipped."""
    rows = await session.execute(
        text(
            "SELECT o.agent_user_id, b.id FROM agent_onboardings o "
            "JOIN businesses b ON b.id = o.business_id WHERE "
            + ELIGIBLE
            + " AND NOT EXISTS (SELECT 1 FROM agent_earnings e "
            "WHERE e.shop_id = b.id AND e.status <> 'void') ORDER BY o.id LIMIT 500"
        ),
        {"since": now - ACTIVE_WITHIN},
    )
    made = 0
    for agent_id, business_id in rows.all():
        if await _is_member(session, agent_id, business_id):
            continue  # nobody is paid for onboarding a shop they work in
        row = AgentEarning(
            agent_user_id=agent_id,
            shop_id=business_id,
            amount=amount,
            currency=currency,
            accrued_at=now,
        )
        session.add(row)
        await session.flush()
        await ledger.post(
            session,
            lines=_post_lines(agent_id),
            amount=amount,
            currency=currency,
            ref_type="agent_earn",
            ref_id=row.id,
            now=now,
        )
        made += 1
    return made


async def _void(session: AsyncSession, row: AgentEarning, *, now: datetime) -> None:
    row.status, row.payout_id, row.updated_at = "void", None, now
    if row.agent_user_id:
        await ledger.post(
            session,
            lines=_post_lines(row.agent_user_id, reverse=True),
            amount=row.amount,
            currency=row.currency,
            ref_type="agent_earn_void",
            ref_id=row.id,
            now=now,
        )


async def _lost_standing(session: AsyncSession, ids: list[UUID]) -> set[UUID]:
    """Shops no longer verified and active. Recent activity is not asked for twice."""
    if not ids:
        return set()
    rows = await session.execute(
        text(
            "SELECT id FROM businesses WHERE id = ANY(:ids) AND status = 'active' "
            "AND verification_tier IN ('verified', 'trusted')"
        ),
        {"ids": ids},
    )
    return set(ids) - set(rows.scalars())


async def void_ineligible(session: AsyncSession, *, now: datetime) -> int:
    """Unpaid, unbatched earnings for shops that lost verification or were suspended."""
    rows = (
        await session.scalars(
            select(AgentEarning).where(AgentEarning.status == "accrued").with_for_update()
        )
    ).all()
    lost = await _lost_standing(session, [r.shop_id for r in rows])
    for row in rows:
        if row.shop_id in lost:
            await _void(session, row, now=now)
    await session.flush()
    return sum(1 for r in rows if r.shop_id in lost)


async def build(
    session: AsyncSession, *, before: datetime, minimum: int, now: datetime
) -> list[AgentPayout]:
    """One pending payout per agent from what accrued before `before`."""
    rows = (
        await session.scalars(
            select(AgentEarning)
            .where(
                AgentEarning.status == "accrued",
                AgentEarning.accrued_at < before,
                AgentEarning.agent_user_id.is_not(None),
            )
            .with_for_update(skip_locked=True)
        )
    ).all()
    groups: dict[tuple[UUID, str], list[AgentEarning]] = {}
    for row in rows:
        assert row.agent_user_id is not None
        groups.setdefault((row.agent_user_id, row.currency), []).append(row)
    out = []
    for (agent_id, currency), earnings in groups.items():
        total = sum(e.amount for e in earnings)
        if total < minimum:
            continue
        payout = AgentPayout(
            agent_user_id=agent_id,
            amount=total,
            currency=currency,
            shops=len(earnings),
            status="pending",
        )
        session.add(payout)
        await session.flush()
        for row in earnings:
            row.status, row.payout_id, row.updated_at = "batched", payout.id, now
        out.append(payout)
    await session.flush()
    return out


async def _locked(session: AsyncSession, payout_id: UUID, staff_id: UUID) -> AgentPayout:
    row = await session.get(AgentPayout, payout_id, with_for_update=True)
    if row is None:
        raise NotFound("payout.not_found")
    if row.agent_user_id == staff_id:
        raise Forbidden("payout.own")
    return row


async def _earnings_of(session: AsyncSession, payout_id: UUID) -> list[AgentEarning]:
    rows = await session.scalars(select(AgentEarning).where(AgentEarning.payout_id == payout_id))
    return list(rows.all())


async def approve(
    session: AsyncSession, payout_id: UUID, *, staff_id: UUID, now: datetime
) -> AgentPayout:
    """Shops are checked again: any that lost standing since the run drop out first."""
    row = await _locked(session, payout_id, staff_id)
    if row.status != "pending":
        raise Conflict("payout.wrong_state")
    earnings = await _earnings_of(session, row.id)
    lost = await _lost_standing(session, [e.shop_id for e in earnings])
    for earning in earnings:
        if earning.shop_id in lost:
            row.amount -= earning.amount
            row.shops -= 1
            await _void(session, earning, now=now)
    if row.shops == 0:
        row.status = "cancelled"
    else:
        row.status, row.approved_by_user_id, row.approved_at = "approved", staff_id, now
    row.updated_at = now
    await session.flush()
    return row


async def pay(
    session: AsyncSession, payout_id: UUID, *, reference: str, staff_id: UUID, now: datetime
) -> AgentPayout:
    """Staff sent the money by mobile money and saw it on the statement."""
    row = await _locked(session, payout_id, staff_id)
    if row.status != "approved":
        raise Conflict("payout.wrong_state")
    if await session.scalar(select(AgentPayout.id).where(AgentPayout.reference == reference)):
        raise Conflict("payout.reference_used")
    row.status, row.reference, row.paid_by_user_id = "paid", reference, staff_id
    row.paid_at = row.updated_at = now
    for earning in await _earnings_of(session, row.id):
        earning.status, earning.updated_at = "paid", now
    if row.agent_user_id:
        await ledger.post(
            session,
            lines=[
                ledger.Line("agent_payable", "debit", agent_id=row.agent_user_id),
                ledger.Line("momo_clearing", "credit"),
            ],
            amount=row.amount,
            currency=row.currency,
            ref_type="agent_payout",
            ref_id=row.id,
            now=now,
        )
    await session.flush()
    return row


async def cancel(
    session: AsyncSession, payout_id: UUID, *, staff_id: UUID, now: datetime
) -> AgentPayout:
    """The earnings go back to waiting; nothing is lost."""
    row = await _locked(session, payout_id, staff_id)
    if row.status not in ("pending", "approved"):
        raise Conflict("payout.wrong_state")
    for earning in await _earnings_of(session, row.id):
        earning.status, earning.payout_id, earning.updated_at = "accrued", None, now
    row.status, row.updated_at = "cancelled", now
    await session.flush()
    return row


async def payouts(
    session: AsyncSession, *, status: str | None = None, agent_id: UUID | None = None
) -> list[AgentPayout]:
    query = select(AgentPayout).order_by(AgentPayout.id.desc()).limit(200)
    if status:
        query = query.where(AgentPayout.status == status)
    if agent_id:
        query = query.where(AgentPayout.agent_user_id == agent_id)
    return list((await session.scalars(query)).all())


async def totals(session: AsyncSession, *, agent_id: UUID | None = None) -> dict[str, int]:
    query = select(AgentEarning.status, func.sum(AgentEarning.amount)).group_by(AgentEarning.status)
    if agent_id:
        query = query.where(AgentEarning.agent_user_id == agent_id)
    found = {status: int(total) for status, total in (await session.execute(query)).all()}
    return {k: found.get(k, 0) for k in ("accrued", "batched", "paid")}


async def earnings(session: AsyncSession, agent_id: UUID) -> list[dict[str, Any]]:
    rows = await session.execute(
        text(
            "SELECT e.id, b.name AS shop, e.amount, e.currency, e.status, e.accrued_at "
            "FROM agent_earnings e LEFT JOIN businesses b ON b.id = e.shop_id "
            "WHERE e.agent_user_id = :u ORDER BY e.id DESC LIMIT 200"
        ),
        {"u": agent_id},
    )
    return [dict(r._mapping) for r in rows.all()]


async def waiting_shops(
    session: AsyncSession, agent_id: UUID, *, now: datetime
) -> list[dict[str, Any]]:
    """The agent's shops that have not earned yet, and the first thing still missing."""
    rows = await session.execute(
        text(
            "SELECT b.name AS shop, CASE "
            "WHEN o.status <> 'claimed' THEN 'claim' "
            "WHEN b.status <> 'active' THEN 'inactive' "
            "WHEN b.verification_tier NOT IN ('verified','trusted') THEN 'verification' "
            "ELSE 'activity' END AS missing "
            "FROM agent_onboardings o JOIN businesses b ON b.id = o.business_id "
            "WHERE o.agent_user_id = :u AND o.status <> 'declined' AND NOT EXISTS "
            "(SELECT 1 FROM agent_earnings e WHERE e.shop_id = b.id AND e.status <> 'void') "
            "ORDER BY o.id DESC LIMIT 100"
        ),
        {"u": agent_id},
    )
    return [dict(r._mapping) for r in rows.all()]


async def phones(session: AsyncSession, user_ids: list[UUID]) -> dict[UUID, tuple[str, str]]:
    """(name, verified phone) per agent, for the payment run. Staff only."""
    out: dict[UUID, tuple[str, str]] = {}
    previous = await session.scalar(text("SELECT current_setting('app.user_id', true)"))
    for user_id in set(user_ids):
        await set_rls_context(session, user_id=user_id)
        row = (
            await session.execute(
                text(
                    "SELECT u.display_name, i.value_normalised FROM users u "
                    "LEFT JOIN user_identifiers i ON i.user_id = u.id AND i.kind = 'phone' "
                    "AND i.verified_at IS NOT NULL WHERE u.id = :u "
                    "ORDER BY i.is_primary DESC NULLS LAST LIMIT 1"
                ),
                {"u": user_id},
            )
        ).first()
        if row:
            out[user_id] = (row[0] or "", row[1] or "")
    await set_rls_context(session, user_id=UUID(previous) if previous else None)
    return out
