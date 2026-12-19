"""Disputes API (S8-03): open, answer, message, accept a proposal; the mediation queue for staff.

One set of rules serves both parties: `_Actor` says who is acting (customer or shop) and the
service checks what that side may do. A composition router: it reads the ticket, the approved
quote's snapshot, the evidence photos and the device to freeze the case's evidence bundle."""

from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.encoders import jsonable_encoder
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import OptionalPrincipal, StaffPrincipal, require_permission
from app.api.v1.quotes import _before, _who
from app.api.v1.tickets import Ctx, GuestHeader, Managers, QuotesCtx, _names
from app.core.clock import utcnow
from app.core.errors import NotFound
from app.core.pagination import encode_cursor
from app.db.rls import system_context
from app.db.session import DbSession
from app.modules.devices import service as devices
from app.modules.disputes import service
from app.modules.disputes.models import OPEN_STATUSES, Dispute, DisputeEvent
from app.modules.disputes.schemas import (
    AnswerIn,
    BundleOut,
    DecideIn,
    DisputeOut,
    DisputePage,
    DisputeStatsOut,
    DisputeSummaryOut,
    EventOut,
    OpenIn,
    ProposeIn,
    StaffDisputeOut,
    StaffNoteIn,
    StatementIn,
)
from app.modules.disputes.service import pure
from app.modules.quotes import service as quotes
from app.modules.reviews import service as reviews
from app.modules.tickets import service as tickets

router = APIRouter(tags=["disputes"])
LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$")]
Mediators = Annotated[StaffPrincipal, Depends(require_permission("business.moderate"))]


@dataclass(frozen=True)
class _Actor:
    side: str  # 'customer' | 'shop' | 'staff'
    user_id: UUID | None


async def _bundle(session: AsyncSession, ctx: Any, ticket: Any, lang: str) -> dict[str, Any]:
    categories, shops = await _names(session, [ticket], lang)
    snapshot = await quotes.snapshot_of(session, ticket.quote_id)
    events = await tickets.events_of(session, ticket.id)
    evidence = await tickets.evidence_out(session, ctx, ticket.id)
    stages: dict[str, int] = {}
    for item in evidence:
        stages[item["stage"]] = stages.get(item["stage"], 0) + 1
    device = await devices.device_for_ticket(session, ticket.id)
    review = await reviews.for_ticket(session, ticket.id)
    encoded: dict[str, Any] = jsonable_encoder(
        {
            "quote_sha256": snapshot.sha256.hex() if snapshot else None,
            "attribution": snapshot.attribution if snapshot else None,
            "total_amount": ticket.total_amount,
            "currency": "RWF",
            "warranty_days": ticket.warranty_days,
            "ticket_status": ticket.status,
            "ticket_code": ticket.public_code,
            "approved_at": ticket.approved_at,
            "promised_ready_at": ticket.promised_ready_at,
            "ready_at": ticket.ready_at,
            "collected_at": ticket.collected_at,
            "collection_basis": ticket.collection_basis,
            "shop_name": shops[ticket.business_id].name,
            "item": categories.get(ticket.category_id, ""),
            "timeline": [
                {
                    "to_status": e.to_status,
                    "kind": e.kind,
                    "actor_kind": e.actor_kind,
                    "at": e.created_at,
                    "note": e.note,
                }
                for e in events
            ],
            "evidence": [{"stage": s, "count": n} for s, n in sorted(stages.items())],
            "device_code": device.public_code if device else None,
            "review_rating": review.rating if review else None,
        }
    )
    return encoded


def _event(e: DisputeEvent, side: str) -> EventOut:
    return EventOut(
        id=e.id,
        kind=e.kind,
        actor_kind=e.actor_kind,
        mine=e.actor_kind == side,
        body=e.body,
        data=e.data,
        visibility=e.visibility,
        created_at=e.created_at,
    )


def _needs(d: Dispute, side: str) -> bool:
    if d.status == "open":
        return side != d.opened_by and d.responded_at is None
    if d.status == "proposed":
        if side == "customer":
            return d.customer_accepted_at is None
        return side == "shop" and d.shop_accepted_at is None
    return False


def _summary(d: Dispute, side: str, now: Any) -> DisputeSummaryOut:
    return DisputeSummaryOut(
        id=d.id,
        public_code=d.public_code,
        ticket_id=d.ticket_id,
        status=d.status,
        outcome=d.outcome,
        opened_by=d.opened_by,
        reason=d.reason,
        wanted=d.wanted,
        shop_name=str(d.bundle.get("shop_name", "")),
        item=str(d.bundle.get("item", "")),
        created_at=d.created_at,
        response_due_at=d.response_due_at,
        due_at=d.due_at,
        overdue=pure.overdue(d.due_at, d.status, now),
        mediator_assigned=d.mediator_user_id is not None,
        needs_my_answer=_needs(d, side) if side in ("customer", "shop") else False,
    )


async def _out(
    session: AsyncSession, d: Dispute, side: str, *, staff_view: bool = False
) -> DisputeOut:
    now = utcnow()
    events = await service.case_file(session, d.id, staff=staff_view)
    is_open = d.status in OPEN_STATUSES
    party = side in ("customer", "shop")
    bundle = BundleOut(sha256=d.bundle_sha256.hex(), **d.bundle)
    return DisputeOut(
        **_summary(d, side, now).model_dump(),
        description=d.description,
        responded_at=d.responded_at,
        escalated_reason=d.escalated_reason,
        proposal_outcome=d.proposal_outcome,
        proposal_note=d.proposal_note,
        proposed_at=d.proposed_at,
        customer_accepted_at=d.customer_accepted_at,
        shop_accepted_at=d.shop_accepted_at,
        resolution_note=d.resolution_note,
        resolved_at=d.resolved_at,
        bundle=bundle,
        events=[_event(e, side) for e in events],
        can_respond=party and is_open and side != d.opened_by and d.responded_at is None,
        can_withdraw=party and is_open and side == d.opened_by,
        can_message=party and is_open,
        can_answer_proposal=party and d.status == "proposed" and _needs(d, side),
        can_request_mediation=party and d.status == "open",
    )


async def _page(session: AsyncSession, rows: list[Dispute], limit: int, side: str) -> DisputePage:
    now = utcnow()
    shown = rows[:limit]
    more = len(rows) > limit
    return DisputePage(
        items=[_summary(d, side, now) for d in shown],
        next_cursor=encode_cursor({"id": str(shown[-1].id)}) if more and shown else None,
    )


async def _mine_or_404(session: AsyncSession, dispute_id: UUID, side: str, key: Any) -> Dispute:
    d = await service.load(session, dispute_id)
    if (side == "customer" and d.customer_ref != key) or (side == "shop" and d.business_id != key):
        raise NotFound("dispute.not_found")
    return d


# --- the customer -------------------------------------------------------------------------------


@router.post("/me/tickets/{ticket_id}/dispute", response_model=DisputeOut, status_code=201)
async def customer_open(
    ticket_id: UUID,
    body: OpenIn,
    session: DbSession,
    ctx: Ctx,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
    lang: LangQ = "rw",
) -> DisputeOut:
    ref = await _who(session, quotes_ctx, principal, guest)
    ticket = await tickets.customer_ticket(session, ref, ticket_id)
    d = await service.open_dispute(
        session,
        side="customer",
        ticket=ticket,
        user_id=principal.user_id if principal else None,
        reason=body.reason,
        wanted=body.wanted,
        description=body.description,
        bundle=await _bundle(session, ctx, ticket, lang),
        now=utcnow(),
    )
    return await _out(session, d, "customer")


@router.get("/me/tickets/{ticket_id}/disputes", response_model=list[DisputeSummaryOut])
async def customer_ticket_disputes(
    ticket_id: UUID,
    session: DbSession,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
) -> list[DisputeSummaryOut]:
    ref = await _who(session, quotes_ctx, principal, guest)
    await tickets.customer_ticket(session, ref, ticket_id)
    now = utcnow()
    return [_summary(d, "customer", now) for d in await service.for_ticket(session, ticket_id)]


@router.get("/me/disputes", response_model=DisputePage)
async def customer_list(
    session: DbSession,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> DisputePage:
    ref = await _who(session, quotes_ctx, principal, guest)
    rows = await service.page(session, customer_ref=ref, before=_before(cursor), limit=limit + 1)
    return await _page(session, rows, limit, "customer")


@router.get("/me/disputes/{dispute_id}", response_model=DisputeOut)
async def customer_get(
    dispute_id: UUID,
    session: DbSession,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
) -> DisputeOut:
    ref = await _who(session, quotes_ctx, principal, guest)
    return await _out(session, await _mine_or_404(session, dispute_id, "customer", ref), "customer")


async def _customer_action(
    dispute_id: UUID,
    session: AsyncSession,
    quotes_ctx: Any,
    principal: Any,
    guest: str | None,
) -> tuple[Dispute, _Actor]:
    ref = await _who(session, quotes_ctx, principal, guest)
    d = await _mine_or_404(session, dispute_id, "customer", ref)
    return d, _Actor("customer", principal.user_id if principal else None)


@router.post("/me/disputes/{dispute_id}/respond", response_model=DisputeOut)
async def customer_respond(
    dispute_id: UUID,
    body: StatementIn,
    session: DbSession,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
) -> DisputeOut:
    d, who = await _customer_action(dispute_id, session, quotes_ctx, principal, guest)
    await service.respond(
        session, side="customer", dispute=d, user_id=who.user_id, body=body.body, now=utcnow()
    )
    return await _out(session, d, "customer")


@router.post("/me/disputes/{dispute_id}/messages", response_model=DisputeOut, status_code=201)
async def customer_message(
    dispute_id: UUID,
    body: StatementIn,
    session: DbSession,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
) -> DisputeOut:
    d, who = await _customer_action(dispute_id, session, quotes_ctx, principal, guest)
    await service.post_message(
        session, side="customer", dispute=d, user_id=who.user_id, body=body.body, now=utcnow()
    )
    return await _out(session, d, "customer")


@router.post("/me/disputes/{dispute_id}/mediation", response_model=DisputeOut)
async def customer_mediation(
    dispute_id: UUID,
    session: DbSession,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
) -> DisputeOut:
    d, who = await _customer_action(dispute_id, session, quotes_ctx, principal, guest)
    await service.request_mediation(
        session, side="customer", dispute=d, user_id=who.user_id, now=utcnow()
    )
    return await _out(session, d, "customer")


@router.post("/me/disputes/{dispute_id}/withdraw", response_model=DisputeOut)
async def customer_withdraw(
    dispute_id: UUID,
    session: DbSession,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
) -> DisputeOut:
    d, who = await _customer_action(dispute_id, session, quotes_ctx, principal, guest)
    await service.withdraw(session, side="customer", dispute=d, user_id=who.user_id, now=utcnow())
    return await _out(session, d, "customer")


@router.post("/me/disputes/{dispute_id}/proposal", response_model=DisputeOut)
async def customer_proposal(
    dispute_id: UUID,
    body: AnswerIn,
    session: DbSession,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
) -> DisputeOut:
    d, who = await _customer_action(dispute_id, session, quotes_ctx, principal, guest)
    await service.answer_proposal(
        session,
        side="customer",
        dispute=d,
        user_id=who.user_id,
        accept=body.accept,
        now=utcnow(),
    )
    return await _out(session, d, "customer")


# --- the shop -----------------------------------------------------------------------------------


@router.post(
    "/businesses/{business_id}/tickets/{ticket_id}/dispute",
    response_model=DisputeOut,
    status_code=201,
)
async def shop_open(
    business_id: UUID,
    ticket_id: UUID,
    body: OpenIn,
    p: Managers,
    session: DbSession,
    ctx: Ctx,
    lang: LangQ = "rw",
) -> DisputeOut:
    ticket = await tickets.shop_ticket(session, p.business_id, ticket_id)
    d = await service.open_dispute(
        session,
        side="shop",
        ticket=ticket,
        user_id=p.user_id,
        reason=body.reason,
        wanted=body.wanted,
        description=body.description,
        bundle=await _bundle(session, ctx, ticket, lang),
        now=utcnow(),
    )
    return await _out(session, d, "shop")


@router.get("/businesses/{business_id}/disputes", response_model=DisputePage)
async def shop_list(
    business_id: UUID,
    p: Managers,
    session: DbSession,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> DisputePage:
    rows = await service.page(
        session, business_id=p.business_id, before=_before(cursor), limit=limit + 1
    )
    return await _page(session, rows, limit, "shop")


@router.get(
    "/businesses/{business_id}/tickets/{ticket_id}/disputes", response_model=list[DisputeSummaryOut]
)
async def shop_ticket_disputes(
    business_id: UUID, ticket_id: UUID, p: Managers, session: DbSession
) -> list[DisputeSummaryOut]:
    await tickets.shop_ticket(session, p.business_id, ticket_id)
    now = utcnow()
    return [_summary(d, "shop", now) for d in await service.for_ticket(session, ticket_id)]


@router.get("/businesses/{business_id}/disputes/{dispute_id}", response_model=DisputeOut)
async def shop_get(
    business_id: UUID, dispute_id: UUID, p: Managers, session: DbSession
) -> DisputeOut:
    return await _out(
        session, await _mine_or_404(session, dispute_id, "shop", p.business_id), "shop"
    )


@router.post("/businesses/{business_id}/disputes/{dispute_id}/respond", response_model=DisputeOut)
async def shop_respond(
    business_id: UUID, dispute_id: UUID, body: StatementIn, p: Managers, session: DbSession
) -> DisputeOut:
    d = await _mine_or_404(session, dispute_id, "shop", p.business_id)
    await service.respond(
        session, side="shop", dispute=d, user_id=p.user_id, body=body.body, now=utcnow()
    )
    return await _out(session, d, "shop")


@router.post(
    "/businesses/{business_id}/disputes/{dispute_id}/messages",
    response_model=DisputeOut,
    status_code=201,
)
async def shop_message(
    business_id: UUID, dispute_id: UUID, body: StatementIn, p: Managers, session: DbSession
) -> DisputeOut:
    d = await _mine_or_404(session, dispute_id, "shop", p.business_id)
    await service.post_message(
        session, side="shop", dispute=d, user_id=p.user_id, body=body.body, now=utcnow()
    )
    return await _out(session, d, "shop")


@router.post("/businesses/{business_id}/disputes/{dispute_id}/mediation", response_model=DisputeOut)
async def shop_mediation(
    business_id: UUID, dispute_id: UUID, p: Managers, session: DbSession
) -> DisputeOut:
    d = await _mine_or_404(session, dispute_id, "shop", p.business_id)
    await service.request_mediation(
        session, side="shop", dispute=d, user_id=p.user_id, now=utcnow()
    )
    return await _out(session, d, "shop")


@router.post("/businesses/{business_id}/disputes/{dispute_id}/withdraw", response_model=DisputeOut)
async def shop_withdraw(
    business_id: UUID, dispute_id: UUID, p: Managers, session: DbSession
) -> DisputeOut:
    d = await _mine_or_404(session, dispute_id, "shop", p.business_id)
    await service.withdraw(session, side="shop", dispute=d, user_id=p.user_id, now=utcnow())
    return await _out(session, d, "shop")


@router.post("/businesses/{business_id}/disputes/{dispute_id}/proposal", response_model=DisputeOut)
async def shop_proposal(
    business_id: UUID, dispute_id: UUID, body: AnswerIn, p: Managers, session: DbSession
) -> DisputeOut:
    d = await _mine_or_404(session, dispute_id, "shop", p.business_id)
    await service.answer_proposal(
        session, side="shop", dispute=d, user_id=p.user_id, accept=body.accept, now=utcnow()
    )
    return await _out(session, d, "shop")


# --- mediators ----------------------------------------------------------------------------------


async def _staff_out(session: AsyncSession, d: Dispute, staff: StaffPrincipal) -> StaffDisputeOut:
    base = await _out(session, d, "staff", staff_view=True)
    return StaffDisputeOut(
        **base.model_dump(),
        mediator_is_me=d.mediator_user_id == staff.user_id,
        customer_hint="guest" if d.customer_ref.startswith("g:") else "account",
    )


@router.get("/admin/disputes", response_model=DisputePage)
async def staff_queue(
    staff: Mediators,
    session: DbSession,
    status: Annotated[
        str, Query(pattern="^(active|open|in_mediation|proposed|resolved|withdrawn|mine)$")
    ] = "active",
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> DisputePage:
    mediator: UUID | None = None
    statuses: tuple[str, ...]
    if status == "active":
        statuses = OPEN_STATUSES
    elif status == "mine":
        statuses, mediator = OPEN_STATUSES, staff.user_id
    else:
        statuses = (status,)
    rows = await service.queue(session, statuses=statuses, mediator=mediator, limit=limit)
    return await _page(session, rows, limit, "staff")


@router.get("/admin/disputes/{dispute_id}", response_model=StaffDisputeOut)
async def staff_get(dispute_id: UUID, staff: Mediators, session: DbSession) -> StaffDisputeOut:
    return await _staff_out(session, await service.load(session, dispute_id), staff)


@router.post("/admin/disputes/{dispute_id}/claim", response_model=StaffDisputeOut)
async def staff_claim(dispute_id: UUID, staff: Mediators, session: DbSession) -> StaffDisputeOut:
    d = await service.load(session, dispute_id)
    await service.claim(session, dispute=d, staff_id=staff.user_id, now=utcnow())
    return await _staff_out(session, d, staff)


@router.post("/admin/disputes/{dispute_id}/notes", response_model=StaffDisputeOut, status_code=201)
async def staff_note(
    dispute_id: UUID, body: StaffNoteIn, staff: Mediators, session: DbSession
) -> StaffDisputeOut:
    d = await service.load(session, dispute_id)
    await service.staff_note(
        session,
        dispute=d,
        staff_id=staff.user_id,
        body=body.body,
        to_parties=body.to_parties,
        now=utcnow(),
    )
    return await _staff_out(session, d, staff)


@router.post("/admin/disputes/{dispute_id}/propose", response_model=StaffDisputeOut)
async def staff_propose(
    dispute_id: UUID, body: ProposeIn, staff: Mediators, session: DbSession
) -> StaffDisputeOut:
    d = await service.load(session, dispute_id)
    await service.propose(
        session,
        dispute=d,
        staff_id=staff.user_id,
        outcome=body.outcome,
        note=body.note,
        now=utcnow(),
    )
    return await _staff_out(session, d, staff)


@router.post("/admin/disputes/{dispute_id}/decide", response_model=StaffDisputeOut)
async def staff_decide(
    dispute_id: UUID, body: DecideIn, staff: Mediators, session: DbSession
) -> StaffDisputeOut:
    d = await service.load(session, dispute_id)
    await service.decide(
        session,
        dispute=d,
        staff_id=staff.user_id,
        outcome=body.outcome,
        note=body.note,
        now=utcnow(),
    )
    return await _staff_out(session, d, staff)


@router.get("/admin/metrics/disputes", response_model=DisputeStatsOut)
async def dispute_metrics(
    _: Mediators, session: DbSession, days: Annotated[int, Query(ge=1, le=365)] = 30
) -> DisputeStatsOut:
    now = utcnow()
    since = now - timedelta(days=days)
    stats = await service.stats(session, since=since, now=now)
    async with system_context(session):
        jobs = await tickets.platform_stats(session, since)
    collected = int(jobs["by_status"].get("collected", 0))
    median = stats["median_resolution_seconds"]
    return DisputeStatsOut(
        opened=stats["opened"],
        open_now=stats["open_now"],
        overdue=stats["overdue"],
        resolved=stats["resolved"],
        resolved_in_target=stats["resolved_in_target"],
        median_resolution_hours=round(median / 3600, 1) if median is not None else None,
        outcomes=stats["outcomes"],
        rate_percent=round(100 * stats["opened"] / collected, 1) if collected else None,
        collected_jobs=collected,
    )
