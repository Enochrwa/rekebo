"""Commission terms, payout reports, attribution challenges and the Stage 6 gate (S18, ADR-0037).

Shop money is for owners and managers. Staff with `billing.manage` decide challenges, never for a
shop they belong to."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from app.api.deps import (
    BusinessPrincipal,
    StaffPrincipal,
    require_membership,
    require_permission,
)
from app.core.clock import utcnow
from app.core.errors import AppError
from app.db.rls import system_context
from app.db.session import DbSession
from app.modules.audit import service as audit
from app.modules.businesses import service as businesses
from app.modules.notifications import service as notifications
from app.modules.payments.service import commission as rows
from app.modules.payments.service import commission_rules as rules
from app.modules.payments.service import holds
from app.modules.tickets import service as tickets
from app.workers import billing as flows
from app.workers import commission as flow
from app.workers import holds as deposits

router = APIRouter(tags=["commission"])

Members = Annotated[BusinessPrincipal, Depends(require_membership("owner", "manager"))]
Owners = Annotated[BusinessPrincipal, Depends(require_membership("owner"))]
Staff = Annotated[StaffPrincipal, Depends(require_permission("billing.manage"))]

Month = Annotated[str, Query(pattern=r"^20\d\d-(0[1-9]|1[0-2])$")]
Reason = Literal["own_customer", "walk_in", "repeat_customer", "other"]


class CommissionTermsOut(BaseModel):
    enabled: bool
    rate_bps: int
    version: str
    accepted: bool
    accepted_at: datetime | None
    can_accept: bool  # only an owner


class CommissionAcceptIn(BaseModel):
    version: str = Field(max_length=10)
    rate_bps: int = Field(ge=1, le=1000)


class CommissionReviewOut(BaseModel):
    id: UUID
    ticket_id: UUID
    business_id: UUID
    business_name: str
    reason: Reason
    note: str
    status: Literal["open", "upheld", "rejected"]
    created_at: datetime
    decided_at: datetime | None
    decision_note: str | None
    charged: int  # commission taken on this repair
    owed: int  # still to be given back


class TicketCommissionOut(BaseModel):
    attribution: Literal["platform", "shop_owned"]
    basis: str
    rate_bps: int  # what a deposit asked for now would carry
    charged: int
    terms_required: bool
    can_challenge: bool
    review: CommissionReviewOut | None


class CommissionChallengeIn(BaseModel):
    reason: Reason
    note: str = Field(min_length=10, max_length=300)


class CommissionDecisionIn(BaseModel):
    outcome: Literal["upheld", "rejected"]
    note: str = Field(min_length=3, max_length=300)


class CommissionRebateIn(BaseModel):
    provider_ref: str = Field(min_length=4, max_length=40, pattern=r"^[A-Za-z0-9._\-]+$")


class PayoutTotalsOut(BaseModel):
    gross: int
    commission: int
    rebated: int
    refunded: int
    net: int


class PayoutLineOut(BaseModel):
    at: datetime
    kind: Literal["release", "refund"]
    deposit_reference: str
    reference: str
    ticket_id: UUID
    milestone: Literal["parts", "completion"]
    amount: int
    commission: int
    net: int
    rate_bps: int


class PayoutReportOut(BaseModel):
    month: str
    currency: str
    totals: PayoutTotalsOut
    lines: list[PayoutLineOut]


class CsvOut(BaseModel):
    filename: str
    csv: str


class ShopCommissionRowOut(BaseModel):
    business_id: UUID
    business_name: str
    gross: int
    commission: int
    rebated: int


class AdminCommissionOut(BaseModel):
    month: str
    enabled: bool
    rate_bps: int
    totals: PayoutTotalsOut
    shops: list[ShopCommissionRowOut]


class AuditFindingOut(BaseModel):
    kind: str
    severity: Literal["fault", "check"]
    business_name: str
    reference: str
    expected: str
    actual: str


class AttributionAuditOut(BaseModel):
    checked: int
    faults: int
    problems: list[AuditFindingOut]


class GateCheckOut(BaseModel):
    key: str
    status: Literal["pass", "fail", "not_enough_data"]
    value: float | None
    target: float | None
    sample: int | None


class StageGateOut(BaseModel):
    passed: bool
    checks: list[GateCheckOut]


def _totals(t: flow.Totals) -> PayoutTotalsOut:
    return PayoutTotalsOut(
        gross=t.gross, commission=t.commission, rebated=t.rebated, refunded=t.refunded, net=t.net
    )


async def _name(session: DbSession, business_id: UUID) -> str:
    return (await businesses.get_business(session, business_id)).name


async def _review_out(session: DbSession, row: rows.CommissionReview) -> CommissionReviewOut:
    """Call inside the system context."""
    charged = sum(m.commission for m in await rows.movements(session, ticket_id=row.ticket_id))
    return CommissionReviewOut(
        id=row.id,
        ticket_id=row.ticket_id,
        business_id=row.business_id,
        business_name=await _name(session, row.business_id),
        reason=row.reason,
        note=row.note,
        status=row.status,
        created_at=row.created_at,
        decided_at=row.decided_at,
        decision_note=row.decision_note,
        charged=charged,
        owed=await flow.owed(session, row),
    )


# --- the shop -------------------------------------------------------------------------------------


async def _terms(session: DbSession, request: Request, me: BusinessPrincipal) -> CommissionTermsOut:
    settings = request.app.state.settings
    async with system_context(session):
        found = await rows.accepted(
            session, me.business_id, version=rules.TERMS_VERSION, rate_bps=settings.commission_bps
        )
    return CommissionTermsOut(
        enabled=settings.commission_enabled,
        rate_bps=settings.commission_bps,
        version=rules.TERMS_VERSION,
        accepted=found is not None,
        accepted_at=found.accepted_at if found else None,
        can_accept=settings.commission_enabled and found is None and me.role == "owner",
    )


@router.get("/businesses/{business_id}/commission", response_model=CommissionTermsOut)
async def commission_terms(
    business_id: UUID, me: Members, session: DbSession, request: Request
) -> CommissionTermsOut:
    return await _terms(session, request, me)


@router.post("/businesses/{business_id}/commission/accept", response_model=CommissionTermsOut)
async def accept_terms(
    business_id: UUID,
    body: CommissionAcceptIn,
    me: Owners,
    session: DbSession,
    request: Request,
) -> CommissionTermsOut:
    """The owner accepts exactly the wording and rate on the screen."""
    settings = request.app.state.settings
    if not settings.commission_enabled:
        raise AppError("commission.off", status=409, title="Commission is not switched on")
    if (body.version, body.rate_bps) != (rules.TERMS_VERSION, settings.commission_bps):
        raise AppError("commission.terms_changed", status=409, title="The terms have changed")
    async with system_context(session):
        found = await rows.accepted(
            session, business_id, version=body.version, rate_bps=body.rate_bps
        )
        if found is None:
            session.add(
                rows.CommissionTerms(
                    business_id=business_id,
                    version=body.version,
                    rate_bps=body.rate_bps,
                    accepted_by=me.user_id,
                    accepted_at=utcnow(),
                )
            )
            await session.flush()
            await audit.record(
                session,
                action="commission.terms_accepted",
                entity_type="business",
                entity_id=business_id,
                actor_user_id=me.user_id,
                meta={"version": body.version, "rate_bps": body.rate_bps},
            )
    return await _terms(session, request, me)


async def _ticket_commission(
    session: DbSession, request: Request, business_id: UUID, ticket_id: UUID
) -> TicketCommissionOut:
    settings = request.app.state.settings
    await tickets.shop_ticket(session, business_id, ticket_id)
    async with system_context(session):
        terms = await flow.terms_for(
            session, business_id=business_id, ticket_id=ticket_id, settings=settings
        )
        review = await rows.review_of(session, ticket_id)
        charged = sum(m.commission for m in await rows.movements(session, ticket_id=ticket_id))
        return TicketCommissionOut(
            attribution=terms.attribution,
            basis=terms.basis,
            rate_bps=terms.bps,
            charged=charged,
            terms_required=terms.bps > 0 and not terms.accepted,
            can_challenge=(
                review is None
                and terms.attribution == "platform"
                and (settings.commission_enabled or charged > 0)
            ),
            review=await _review_out(session, review) if review else None,
        )


@router.get(
    "/businesses/{business_id}/tickets/{ticket_id}/commission", response_model=TicketCommissionOut
)
async def ticket_commission(
    business_id: UUID, ticket_id: UUID, me: Members, session: DbSession, request: Request
) -> TicketCommissionOut:
    return await _ticket_commission(session, request, business_id, ticket_id)


@router.post(
    "/businesses/{business_id}/tickets/{ticket_id}/commission/challenge",
    response_model=TicketCommissionOut,
    status_code=201,
)
async def challenge(
    business_id: UUID,
    ticket_id: UUID,
    body: CommissionChallengeIn,
    me: Members,
    session: DbSession,
    request: Request,
) -> TicketCommissionOut:
    """ "This was my own customer." Staff decide; releases are charged as usual meanwhile."""
    view = await _ticket_commission(session, request, business_id, ticket_id)
    if not view.can_challenge:
        raise AppError("commission.not_challengeable", status=409, title="Nothing to challenge")
    async with system_context(session):
        row = rows.CommissionReview(
            business_id=business_id,
            ticket_id=ticket_id,
            reason=body.reason,
            note=body.note.strip(),
            status="open",
            opened_by=me.user_id,
            created_at=utcnow(),
        )
        session.add(row)
        await session.flush()
        await audit.record(
            session,
            action="commission.challenged",
            entity_type="commission_review",
            entity_id=row.id,
            actor_user_id=me.user_id,
            meta={"reason": body.reason},
        )
    return await _ticket_commission(session, request, business_id, ticket_id)


async def _report(session: DbSession, business_id: UUID, month: str) -> flow.Report:
    async with system_context(session):
        return await flow.report(session, month=month, business_id=business_id)


@router.get("/businesses/{business_id}/payouts", response_model=PayoutReportOut)
async def payouts(
    business_id: UUID, month: Month, me: Members, session: DbSession
) -> PayoutReportOut:
    data = await _report(session, business_id, month)
    return PayoutReportOut(
        month=month,
        currency="RWF",
        totals=_totals(data.totals),
        lines=[
            PayoutLineOut(
                at=m.at,
                kind=m.kind,
                deposit_reference=m.deposit_reference,
                reference=m.reference,
                ticket_id=m.ticket_id,
                milestone=m.milestone,
                amount=m.amount,
                commission=m.commission,
                net=m.amount - m.commission if m.kind == "release" else 0,
                rate_bps=m.bps if m.commission else 0,
            )
            for m in reversed(data.lines)
        ],
    )


@router.get("/businesses/{business_id}/payouts/export", response_model=CsvOut)
async def export_payouts(
    business_id: UUID, month: Month, me: Members, session: DbSession
) -> CsvOut:
    data = await _report(session, business_id, month)
    return CsvOut(filename=f"rekebo-payouts-{month}.csv", csv=flow.report_csv(data))


# --- staff ----------------------------------------------------------------------------------------


@router.get("/admin/billing/commission", response_model=AdminCommissionOut)
async def admin_commission(
    month: Month, me: Staff, session: DbSession, request: Request
) -> AdminCommissionOut:
    settings = request.app.state.settings
    async with system_context(session):
        data = await flow.report(session, month=month, business_id=None)
        per: dict[UUID, flow.Totals] = {}
        for line in data.lines:
            if line.kind == "release":
                t = per.setdefault(line.business_id, flow.Totals())
                t.gross += line.amount
                t.commission += line.commission
        for r in data.rebates:
            per.setdefault(r.business_id, flow.Totals()).rebated += r.amount
        shops = [
            ShopCommissionRowOut(
                business_id=business_id,
                business_name=await _name(session, business_id),
                gross=t.gross,
                commission=t.commission,
                rebated=t.rebated,
            )
            for business_id, t in per.items()
        ]
    return AdminCommissionOut(
        month=month,
        enabled=settings.commission_enabled,
        rate_bps=settings.commission_bps,
        totals=_totals(data.totals),
        shops=sorted(shops, key=lambda s: (-s.commission, s.business_name)),
    )


@router.get("/admin/billing/commission/export", response_model=CsvOut)
async def export_commission(month: Month, me: Staff, session: DbSession) -> CsvOut:
    async with system_context(session):
        data = await flow.report(session, month=month, business_id=None)
    return CsvOut(filename=f"rekebo-commission-{month}.csv", csv=flow.report_csv(data))


@router.get("/admin/billing/commission/audit", response_model=AttributionAuditOut)
async def attribution_audit(me: Staff, session: DbSession) -> AttributionAuditOut:
    async with system_context(session):
        result = await flow.audit(session, now=utcnow())
        return AttributionAuditOut(
            checked=result.checked,
            faults=result.faults,
            problems=[
                AuditFindingOut(
                    kind=f.kind,
                    severity=f.severity,
                    business_name=await _name(session, f.business_id),
                    reference=f.reference,
                    expected=f.expected,
                    actual=f.actual,
                )
                for f in result.findings[:200]
            ],
        )


@router.get("/admin/billing/commission/reviews", response_model=list[CommissionReviewOut])
async def commission_reviews(me: Staff, session: DbSession) -> list[CommissionReviewOut]:
    async with system_context(session):
        return [await _review_out(session, r) for r in await rows.reviews(session)]


async def _not_mine(session: DbSession, me: StaffPrincipal, business_id: UUID) -> None:
    await flows.shop_context(session, business_id)
    if await businesses.get_membership(session, user_id=me.user_id, business_id=business_id):
        raise AppError("billing.own_shop", status=403, title="Someone else must decide this")


@router.post(
    "/admin/billing/commission/reviews/{review_id}/decide", response_model=CommissionReviewOut
)
async def decide_review(
    review_id: UUID, body: CommissionDecisionIn, me: Staff, session: DbSession
) -> CommissionReviewOut:
    async with system_context(session):
        row = await rows.review(session, review_id, lock=True)
        await _not_mine(session, me, row.business_id)
        if row.status != "open":
            raise AppError("commission.already_decided", status=409, title="Already decided")
        row.status, row.decision_note = body.outcome, body.note.strip()
        row.decided_by, row.decided_at = me.user_id, utcnow()
        await session.flush()
        await audit.record(
            session,
            action=f"commission.{body.outcome}",
            entity_type="commission_review",
            entity_id=row.id,
            actor_user_id=me.user_id,
            actor_type="admin",
        )
        await flows.shop_context(session, row.business_id)
        for user_id in await businesses.member_ids(
            session, row.business_id, roles=("owner", "manager")
        ):
            await notifications.notify_in_app(
                session,
                user_id=user_id,
                kind=f"commission.{body.outcome}",
                params={"business_id": str(row.business_id), "ticket_id": str(row.ticket_id)},
                dedupe_key=f"commission.{body.outcome}:{row.id}:{user_id}",
            )
        return await _review_out(session, row)


@router.post(
    "/admin/billing/commission/reviews/{review_id}/rebate", response_model=CommissionReviewOut
)
async def record_rebate(
    review_id: UUID, body: CommissionRebateIn, me: Staff, session: DbSession
) -> CommissionReviewOut:
    """Record money already sent back in the provider's dashboard. Never before it was sent."""
    async with system_context(session):
        row = await rows.review(session, review_id, lock=True)
        await _not_mine(session, me, row.business_id)
        amount = await flow.owed(session, row)
        if amount <= 0:
            raise AppError("commission.nothing_owed", status=409, title="Nothing to give back")
        used = await holds.by_reference_anywhere(session, body.provider_ref)
        if used or any(r.provider_ref == body.provider_ref for r in await rows.rebates(session)):
            raise AppError("commission.reference_used", status=409, title="Reference already used")
        now = utcnow()
        rebate = rows.CommissionRebate(
            business_id=row.business_id,
            review_id=row.id,
            amount=amount,
            currency="RWF",
            provider_ref=body.provider_ref,
            recorded_by=me.user_id,
            created_at=now,
        )
        session.add(rebate)
        await session.flush()
        await deposits.book_rebate(session, rebate.id, amount=amount, currency="RWF", now=now)
        await audit.record(
            session,
            action="commission.rebate_recorded",
            entity_type="commission_review",
            entity_id=row.id,
            actor_user_id=me.user_id,
            actor_type="admin",
            meta={"amount": amount},
        )
        return await _review_out(session, row)


@router.get("/admin/billing/stage-gate", response_model=StageGateOut)
async def stage_gate(me: Staff, session: DbSession, request: Request) -> StageGateOut:
    async with system_context(session):
        checks = await flow.stage_gate(session, settings=request.app.state.settings, now=utcnow())
    return StageGateOut(
        passed=all(c.status == "pass" for c in checks),
        checks=[GateCheckOut(**c.__dict__) for c in checks],
    )
