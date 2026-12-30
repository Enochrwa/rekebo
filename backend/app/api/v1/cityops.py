"""City operations and agent payouts (S23). A composition router."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field, StringConstraints

from app.api.deps import StaffPrincipal, require_permission
from app.core import csv_safe
from app.core.clock import utcnow
from app.db.replica import ReadDbSession
from app.db.rls import set_rls_context, system_context
from app.db.session import DbSession
from app.modules.audit import service as audit
from app.modules.cityops import service as cityops
from app.modules.payouts import service as payouts
from app.workers import payouts as flows

router = APIRouter(tags=["city-ops"])

LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$")]
Days = Annotated[int, Query(ge=7, le=180)]
Stage = Literal["planned", "pilot", "live"]
Flag = Literal["below_target", "demand_without_shops", "unanswered_requests", "slow_quotes"]
PayoutStatus = Literal["pending", "approved", "paid", "cancelled"]

Viewers = Annotated[StaffPrincipal, Depends(require_permission("stats.read"))]
Planners = Annotated[StaffPrincipal, Depends(require_permission("ops.manage"))]
Payers = Annotated[StaffPrincipal, Depends(require_permission("agent_payouts.manage"))]
Agents = Annotated[StaffPrincipal, Depends(require_permission("agent.onboard"))]


class CityOut(BaseModel):
    district_id: UUID
    name: str
    stage: Stage | None
    shop_target: int
    active: int
    verified: int
    working: int
    requests: int
    quoted: int
    median_minutes: int | None
    completed: int
    disputes: int
    inspectors: int
    flags: list[Flag]


class CityWeekOut(BaseModel):
    start: datetime
    requests: int
    quoted: int
    completed: int
    new_shops: int


class CityPlanIn(BaseModel):
    stage: Stage
    shop_target: Annotated[int, Field(ge=0, le=100_000)]


class AgentPayoutOut(BaseModel):
    id: UUID
    status: PayoutStatus
    amount: int
    currency: str
    shops: int
    created_at: datetime
    approved_at: datetime | None
    paid_at: datetime | None
    reference: str | None
    agent_name: str | None = None
    agent_phone: str | None = None


class PayoutTotalsOut(BaseModel):
    accrued: int
    batched: int
    paid: int


class AgentPayoutsStaffOut(BaseModel):
    enabled: bool
    amount_per_shop: int
    currency: str
    totals: PayoutTotalsOut
    payouts: list[AgentPayoutOut]


class AgentEarningOut(BaseModel):
    id: UUID
    shop: str | None
    amount: int
    currency: str
    status: Literal["accrued", "batched", "paid", "void"]
    accrued_at: datetime


class AgentWaitingShopOut(BaseModel):
    shop: str
    missing: Literal["claim", "inactive", "verification", "activity"]


class AgentEarningsOut(BaseModel):
    enabled: bool
    amount_per_shop: int
    currency: str
    totals: PayoutTotalsOut
    earnings: list[AgentEarningOut]
    waiting: list[AgentWaitingShopOut]
    payouts: list[AgentPayoutOut]


class AgentRunOut(BaseModel):
    voided: int
    accrued: int
    payouts: int


class AgentPayIn(BaseModel):
    reference: Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=40)]


def _who(who: dict[UUID, tuple[str, str]], user_id: UUID | None) -> tuple[str, str]:
    return who.get(user_id, ("", "")) if user_id else ("", "")


def _payout(row: object, who: tuple[str, str] | None = None) -> AgentPayoutOut:
    out = AgentPayoutOut.model_validate(row, from_attributes=True)
    if who:
        out.agent_name, out.agent_phone = who
    return out


async def _cities(
    session: ReadDbSession, staff: StaffPrincipal, lang: str, days: int
) -> list[CityOut]:
    await set_rls_context(session, user_id=staff.user_id)
    async with payouts.ops_context(session):
        rows = await cityops.overview(session, days=days, now=utcnow())
    out = [CityOut(name=r["names"].get(lang) or r["names"]["en"], **r) for r in rows]
    # Planned and struggling places first, then by demand.
    out.sort(key=lambda c: (-len(c.flags), c.stage is None, -c.requests, c.name))
    return out


@router.get("/admin/city-ops", response_model=list[CityOut])
async def city_overview(
    staff: Viewers, session: ReadDbSession, days: Days = 30, lang: LangQ = "en"
) -> object:
    return await _cities(session, staff, lang, days)


@router.get("/admin/city-ops/export", response_class=Response)
async def city_export(
    staff: Viewers, session: ReadDbSession, days: Days = 30, lang: LangQ = "en"
) -> Response:
    fields = [f for f in CityOut.model_fields if f not in ("district_id", "flags")]
    rows = await _cities(session, staff, lang, days)
    body = csv_safe.write(
        [*fields, "flags"],
        [[*(getattr(c, f) for f in fields), " ".join(c.flags)] for c in rows],
    )
    return Response(
        body,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="rekebo-cities.csv"'},
    )


@router.get("/admin/city-ops/{district_id}/trend", response_model=list[CityWeekOut])
async def city_trend(
    district_id: UUID,
    staff: Viewers,
    session: ReadDbSession,
    weeks: Annotated[int, Query(ge=2, le=26)] = 8,
) -> object:
    await set_rls_context(session, user_id=staff.user_id)
    async with payouts.ops_context(session):
        return await cityops.trend(session, district_id, weeks=weeks, now=utcnow())


@router.put("/admin/city-ops/{district_id}/plan", status_code=204)
async def set_city_plan(
    district_id: UUID, body: CityPlanIn, staff: Planners, session: DbSession
) -> None:
    async with system_context(session):
        await cityops.set_plan(
            session,
            district_id,
            stage=body.stage,
            shop_target=body.shop_target,
            staff_id=staff.user_id,
            now=utcnow(),
        )


async def _staff_view(
    request: Request, session: DbSession, status: str | None
) -> AgentPayoutsStaffOut:
    settings = request.app.state.settings
    async with payouts.ops_context(session):
        rows = await payouts.payouts(session, status=status)
        who = await payouts.phones(session, [r.agent_user_id for r in rows if r.agent_user_id])
        totals = await payouts.totals(session)
    return AgentPayoutsStaffOut(
        enabled=settings.agent_payouts_enabled,
        amount_per_shop=settings.agent_payout_rwf,
        currency="RWF",
        totals=PayoutTotalsOut(**totals),
        payouts=[_payout(r, _who(who, r.agent_user_id)) for r in rows],
    )


@router.get("/admin/agent-payouts", response_model=AgentPayoutsStaffOut)
async def staff_payouts(
    staff: Payers, request: Request, session: DbSession, status: PayoutStatus | None = None
) -> object:
    return await _staff_view(request, session, status)


@router.post("/admin/agent-payouts/run", response_model=AgentRunOut)
async def run_payouts(staff: Payers, request: Request, session: DbSession) -> object:
    """Accrue now and batch everything waiting, without waiting for the month to turn."""
    settings = request.app.state.settings
    now = utcnow()
    result = await flows.sweep(session, settings, now=now)
    if settings.agent_payouts_enabled:
        async with payouts.ops_context(session):
            made = await payouts.build(
                session, before=now, minimum=settings.agent_payout_min_rwf, now=now
            )
        result["payouts"] += len(made)
    return result


@router.get("/admin/agent-payouts/export", response_class=Response)
async def export_payouts(staff: Payers, session: DbSession) -> Response:
    """The approved run, for a bulk mobile-money upload. Holds phone numbers, so it is audited."""
    async with payouts.ops_context(session):
        rows = await payouts.payouts(session, status="approved")
        who = await payouts.phones(session, [r.agent_user_id for r in rows if r.agent_user_id])
    body = csv_safe.write(
        ["payout_id", "name", "phone", "amount", "currency"],
        [
            [
                r.id,
                _who(who, r.agent_user_id)[0],
                _who(who, r.agent_user_id)[1].lstrip("+"),
                r.amount,
                r.currency,
            ]
            for r in rows
        ],
    )
    for r in rows:
        await audit.record(
            session,
            action="agent.payout_exported",
            entity_type="agent_payout",
            entity_id=r.id,
            actor_user_id=staff.user_id,
        )
    return Response(
        body,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="rekebo-agent-payouts.csv"'},
    )


async def _act(session: DbSession, staff: StaffPrincipal, action: str, payout_id: UUID) -> None:
    await audit.record(
        session,
        action=f"agent.payout_{action}",
        entity_type="agent_payout",
        entity_id=payout_id,
        actor_user_id=staff.user_id,
    )


@router.post("/admin/agent-payouts/{payout_id}/approve", response_model=AgentPayoutOut)
async def approve_payout(payout_id: UUID, staff: Payers, session: DbSession) -> object:
    async with payouts.ops_context(session):
        row = await payouts.approve(session, payout_id, staff_id=staff.user_id, now=utcnow())
    await _act(session, staff, "approved", payout_id)
    return _payout(row)


@router.post("/admin/agent-payouts/{payout_id}/paid", response_model=AgentPayoutOut)
async def pay_payout(
    payout_id: UUID, body: AgentPayIn, staff: Payers, session: DbSession
) -> object:
    async with payouts.ops_context(session):
        row = await payouts.pay(
            session, payout_id, reference=body.reference, staff_id=staff.user_id, now=utcnow()
        )
    await flows.tell_paid(session, row.agent_user_id, row.id)
    await _act(session, staff, "paid", payout_id)
    return _payout(row)


@router.post("/admin/agent-payouts/{payout_id}/cancel", response_model=AgentPayoutOut)
async def cancel_payout(payout_id: UUID, staff: Payers, session: DbSession) -> object:
    async with payouts.ops_context(session):
        row = await payouts.cancel(session, payout_id, staff_id=staff.user_id, now=utcnow())
    await _act(session, staff, "cancelled", payout_id)
    return _payout(row)


@router.get("/agent/earnings", response_model=AgentEarningsOut)
async def my_earnings(agent: Agents, request: Request, session: DbSession) -> object:
    settings = request.app.state.settings
    async with payouts.ops_context(session):
        totals = await payouts.totals(session, agent_id=agent.user_id)
        found = await payouts.earnings(session, agent.user_id)
        waiting = await payouts.waiting_shops(session, agent.user_id, now=utcnow())
        rows = await payouts.payouts(session, agent_id=agent.user_id)
    return AgentEarningsOut(
        enabled=settings.agent_payouts_enabled,
        amount_per_shop=settings.agent_payout_rwf,
        currency="RWF",
        totals=PayoutTotalsOut(**totals),
        earnings=[AgentEarningOut(**e) for e in found],
        waiting=[AgentWaitingShopOut(**w) for w in waiting],
        payouts=[_payout(r) for r in rows],
    )
