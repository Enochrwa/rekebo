"""S15: which quote suits the customer, and whether repairing is worth it (ADR-0034).

A composition router: the engines are pure rules in the intelligence module and receive plain
facts from the quotes, devices and businesses facades."""

from datetime import timedelta
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field

from app.api.deps import BusinessCtx, OptionalPrincipal
from app.api.v1.quotes import Ctx, GuestHeader, _compare, _who
from app.core.clock import utcnow
from app.core.errors import Unauthorized
from app.db.rls import set_customer_ref
from app.db.session import DbSession
from app.modules.devices import service as devices
from app.modules.intelligence import service as intelligence
from app.modules.intelligence.service import advisor, recommend
from app.modules.quotes.schemas import CompareOut
from app.modules.quotes.service.pure import TIER_RANK
from app.modules.requests import service as requests

router = APIRouter(tags=["intelligence"])

Priority = Literal["balanced", "price", "quality", "speed", "nearby"]
Factor = Literal["price", "parts", "time", "warranty", "distance", "trust"]
LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$")]


class PickOut(BaseModel):
    quote_id: UUID
    strengths: list[Factor]
    tradeoffs: list[Factor]


class RecommendationOut(BaseModel):
    method: str = recommend.METHOD
    truth_label: Literal["estimated"] = "estimated"
    priority: Priority
    available: bool
    close_call: bool = False
    weights: dict[str, int] = {}
    picks: list[PickOut] = []


def _from_compare(view: CompareOut, priority: Priority) -> RecommendationOut:
    now = utcnow()
    live = [
        q
        for q in view.quotes
        if q.status == "sent" and q.valid_until is not None and q.valid_until > now
    ]
    found = recommend.recommend(
        [
            recommend.Candidate(
                quote_id=q.id,
                price=q.total_amount,
                part_rank=q.part_quality.rank if q.part_quality else None,
                hours=q.turnaround_hours,
                warranty_days=q.warranty_days,
                distance_m=q.shop.distance_m,
                tier_rank=TIER_RANK.get(q.shop.verification_tier, 0),
                approved_jobs=q.shop.approved_quotes_12m,
            )
            for q in live
        ],
        priority,
    )
    if found is None or view.approved_quote_id:
        return RecommendationOut(priority=priority, available=False)
    return RecommendationOut(
        priority=priority,
        available=True,
        close_call=found.close_call,
        weights=found.weights,
        picks=[PickOut.model_validate(p, from_attributes=True) for p in found.picks],
    )


@router.get(
    "/me/requests/{request_id}/recommendation",
    response_model=RecommendationOut,
    summary="Which of your quotes suits what matters to you (signed in or guest)",
)
async def my_recommendation(
    request_id: UUID,
    session: DbSession,
    ctx: Ctx,
    business_ctx: BusinessCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
    priority: Priority = "balanced",
    lang: LangQ = "rw",
) -> RecommendationOut:
    ref = await _who(session, ctx, principal, guest)
    view = await _compare(session, business_ctx, customer_ref=ref, request_id=request_id, lang=lang)
    return _from_compare(view, priority)


@router.get(
    "/public/requests/track/{token}/recommendation",
    response_model=RecommendationOut,
)
async def track_recommendation(
    token: str,
    session: DbSession,
    ctx: Ctx,
    business_ctx: BusinessCtx,
    priority: Priority = "balanced",
    lang: LangQ = "rw",
) -> RecommendationOut:
    request = await requests.by_track_token(session, ctx.requests, token=token)
    view = await _compare(
        session, business_ctx, customer_ref=request.customer_ref, request_id=request.id, lang=lang
    )
    return _from_compare(view, priority)


class AdviceIn(BaseModel):
    repair_cost: int = Field(ge=1, le=50_000_000)
    replacement_cost: int = Field(
        ge=1, le=50_000_000, description="What a comparable device would cost you today."
    )
    device_id: UUID | None = Field(default=None, description="One of your registered devices.")
    age_months: int | None = Field(default=None, ge=0, le=240)
    condition: Literal["works_well", "some_faults", "many_faults"] | None = None


class AdviceReasonOut(BaseModel):
    code: str
    favours: Literal["repair", "replace"]


class AdviceOut(BaseModel):
    method: str = advisor.METHOD
    truth_label: Literal["estimated"] = "estimated"
    verdict: Literal["repair", "consider", "replace"]
    cost_percent: int
    saving: int
    reasons: list[AdviceReasonOut]
    safety: list[str]
    confidence: Literal["low", "medium"]


async def _device_facts(
    session: DbSession, request: Request, principal: Any, ctx: Ctx, device_id: UUID
) -> dict[str, Any]:
    ref = await _who(session, ctx, principal, None)
    await set_customer_ref(session, ref)
    device, _ = await devices.get_mine(session, ref, device_id)
    now = utcnow()
    facts: dict[str, Any] = {}
    histories = await devices.care_histories(session, ref)
    for history in histories:
        if history.device_id == device.id:
            since = now - timedelta(days=730)
            facts["recent_repairs"] = sum(1 for _, at, _ in history.repairs if at >= since)
    if device.model_id:
        found = await intelligence.published_profiles(session, model_ids=[device.model_id])
        if found:
            facts["support_until"] = found[0].support_until
    checks = await intelligence.checks_of(session, device.id, ref)
    if checks:
        latest = max(checks, key=lambda c: c.created_at)
        facts["battery_swollen"] = latest.answers.get("battery") == "swollen"
    return facts


@router.post(
    "/advisor/repair-or-replace",
    response_model=AdviceOut,
    summary="Is this repair worth it? Figures you give, plus what Rekebo knows about your device",
)
async def repair_or_replace(
    body: AdviceIn,
    session: DbSession,
    ctx: Ctx,
    request: Request,
    principal: OptionalPrincipal,
) -> AdviceOut:
    facts: dict[str, Any] = {}
    if body.device_id:
        if principal is None:
            raise Unauthorized("auth.unauthorized")
        facts = await _device_facts(session, request, principal, ctx, body.device_id)
    advice = advisor.advise(
        advisor.Facts(
            repair_cost=body.repair_cost,
            replacement_cost=body.replacement_cost,
            today=utcnow().date(),
            age_months=body.age_months,
            condition=body.condition,
            **facts,
        )
    )
    return AdviceOut.model_validate(advice, from_attributes=True)
