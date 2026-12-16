"""Repair tickets, evidence, warranty, reviews, reports and the shop dashboard (S6).

A composition router like `quotes.py`: the module facades own the rules, this file only maps
people (shop member, customer, guest, staff) to calls and rows to JSON.
"""

from datetime import datetime, timedelta
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    BusinessPrincipal,
    CurrentPrincipal,
    OptionalPrincipal,
    StaffPrincipal,
    require_membership,
    require_permission,
)
from app.api.v1.quotes import _before, _who
from app.core.clock import utcnow
from app.core.errors import AppError, NotFound
from app.core.pagination import encode_cursor
from app.core.preconditions import etag
from app.db.rls import system_context
from app.db.session import DbSession
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.conversations import service as conversations
from app.modules.quotes import service as quotes
from app.modules.requests import service as requests
from app.modules.reviews import service as reviews
from app.modules.reviews.schemas import (
    HideIn,
    RatingSummaryOut,
    ReplyIn,
    ReportIn,
    ReportOut,
    ReportPage,
    ResolveIn,
    ReviewIn,
    ReviewOut,
    ReviewPage,
)
from app.modules.tickets import service
from app.modules.tickets.schemas import (
    AssignIn,
    CategoryCount,
    DashboardOut,
    EventOut,
    EvidenceIn,
    EvidenceOut,
    InsightsOut,
    PublicWarrantyOut,
    ReviewMini,
    ShopRef,
    TicketOut,
    TicketPage,
    TicketSummaryOut,
    TransitionIn,
    WarrantyOut,
)
from app.modules.tickets.service import pure

router = APIRouter(tags=["tickets"])
IfMatch = Annotated[str | None, Header(alias="If-Match")]
GuestHeader = Annotated[str | None, Header(alias="X-Guest-Token")]
Limit = Annotated[int, Query(ge=1, le=50)]
LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$")]
Members = Annotated[BusinessPrincipal, Depends(require_membership())]
Managers = Annotated[BusinessPrincipal, Depends(require_membership("owner", "manager"))]
Moderators = Annotated[StaffPrincipal, Depends(require_permission("business.moderate"))]
StatsReader = Annotated[StaffPrincipal, Depends(require_permission("stats.read"))]
SHOP_FILTERS = {
    "active": ("quote_approved", "received", "diagnosed", "parts_ordered", "repaired", "tested"),
    "ready": ("ready",),
    "done": ("collected", "cancelled"),
}


def _ctx(request: Request) -> service.TicketsContext:
    ctx: service.TicketsContext = request.app.state.tickets
    return ctx


Ctx = Annotated[service.TicketsContext, Depends(_ctx)]


def _quotes_ctx(request: Request) -> quotes.QuotesContext:
    ctx: quotes.QuotesContext = request.app.state.quotes
    return ctx


QuotesCtx = Annotated[quotes.QuotesContext, Depends(_quotes_ctx)]


def _tagged(out: TicketOut, status_code: int = 200) -> JSONResponse:
    return JSONResponse(
        out.model_dump(mode="json"), status_code=status_code, headers={"ETag": out.etag}
    )


# --- mapping ------------------------------------------------------------------------------------


async def _names(
    session: AsyncSession, tickets: list[Any], lang: str
) -> tuple[dict[Any, Any], dict[Any, Any]]:
    categories = {
        c.id: catalog.category_name(c, lang)
        for c in await catalog.get_categories(session, list({t.category_id for t in tickets}))
    }
    shops: dict[UUID, ShopRef] = {}
    for business_id in {t.business_id for t in tickets}:
        b = await businesses.get_business(session, business_id)
        shops[business_id] = ShopRef(id=b.id, name=b.name, slug=b.slug)
    return categories, shops


def _warranty(ticket: Any, now: datetime) -> WarrantyOut:
    return WarrantyOut(**service.warranty_facts(ticket, now))


def _summary(
    t: Any, item: str, shop: ShopRef, evidence_count: int, now: datetime
) -> TicketSummaryOut:
    return TicketSummaryOut(
        id=t.id,
        public_code=t.public_code,
        request_id=t.request_id,
        status=t.status,
        item=item,
        shop=shop,
        total_amount=t.total_amount,
        currency=t.currency,
        promised_ready_at=t.promised_ready_at,
        overdue=pure.is_overdue(t.status, t.promised_ready_at, now),
        evidence_count=evidence_count,
        approved_at=t.approved_at,
        ready_at=t.ready_at,
        collected_at=t.collected_at,
        warranty=_warranty(t, now),
        etag=etag(service.etag_of(t)),
    )


async def _page(session: AsyncSession, rows: list[Any], limit: int, lang: str) -> TicketPage:
    now = utcnow()
    page = rows[:limit]
    categories, shops = await _names(session, page, lang)
    counts = await service.evidence_counts(session, [t.id for t in page])
    items = [
        _summary(
            t, categories.get(t.category_id, ""), shops[t.business_id], counts.get(t.id, 0), now
        )
        for t in page
    ]
    more = len(rows) > limit
    return TicketPage(
        items=items, next_cursor=encode_cursor({"id": str(page[-1].id)}) if more and page else None
    )


async def _detail(
    session: AsyncSession,
    ctx: service.TicketsContext,
    t: Any,
    lang: str,
    *,
    audience: str,
    customer_ref: str | None = None,
) -> TicketOut:
    now = utcnow()
    categories, shops = await _names(session, [t], lang)
    evidence = await service.evidence_out(session, ctx, t.id)
    events = await service.events_of(session, t.id)
    review = await reviews.for_ticket(session, t.id)
    summary = _summary(
        t, categories.get(t.category_id, ""), shops[t.business_id], len(evidence), now
    )
    blocker: str | None = None
    can_review = False
    if audience == "customer" and review is None:
        if t.status != "collected" or t.collection_basis != "customer":
            blocker = "review.not_collected"
        elif not pure.review_open(t.collected_at, t.collection_basis, now):
            blocker = "review.window_closed"
        elif not evidence:
            blocker = "review.no_evidence"
        else:
            can_review = True
    return TicketOut(
        **summary.model_dump(),
        walk_in=t.walk_in,
        received_at=t.received_at,
        handed_over_at=t.handed_over_at,
        collection_basis=t.collection_basis,
        cancel_reason=t.cancel_reason,
        cancelled_at=t.cancelled_at,
        events=[
            EventOut(
                id=e.id,
                kind=e.kind,
                from_status=e.from_status,
                to_status=e.to_status,
                actor_kind=e.actor_kind,
                note=e.note,
                created_at=e.created_at,
            )
            for e in events
        ],
        evidence=[EvidenceOut(**e) for e in evidence],
        next_steps=list(pure.next_steps(t.status)) if audience == "shop" else [],
        can_confirm_collection=audience == "customer" and t.status == "ready",
        can_cancel=audience == "customer" and t.status == "quote_approved",
        review=(
            ReviewMini(
                id=review.id,
                rating=review.rating,
                body=review.body,
                reply_text=review.reply_text,
                created_at=review.created_at,
            )
            if review is not None and (audience == "shop" or review.customer_ref == customer_ref)
            else None
        ),
        can_review=can_review,
        review_blocker=blocker,
        technician_user_id=t.technician_user_id if audience == "shop" else None,
    )


def _review_out(r: Any, *, with_status: bool = False) -> ReviewOut:
    return ReviewOut(
        id=r.id,
        ticket_id=r.ticket_id if with_status else None,
        rating=r.rating,
        body=r.body,
        lang=r.lang,
        created_at=r.created_at,
        reply_text=r.reply_text,
        replied_at=r.replied_at,
        status=r.status if with_status else "published",
        hidden_reason=r.hidden_reason if with_status else None,
    )


def _summary_out(count_avg_hist: tuple[int, float, dict[int, int]] | None) -> RatingSummaryOut:
    if count_avg_hist is None:
        return RatingSummaryOut(count=0, average=None, histogram={str(i): 0 for i in range(1, 6)})
    count, avg, hist = count_avg_hist
    return RatingSummaryOut(
        count=count,
        average=round(avg, 2),
        histogram={str(i): hist.get(i, 0) for i in range(1, 6)},
    )


# --- shop ---------------------------------------------------------------------------------------


@router.get("/businesses/{business_id}/tickets", response_model=TicketPage)
async def shop_tickets(
    p: Members,
    session: DbSession,
    filter: Annotated[str, Query(pattern="^(active|ready|done|all)$")] = "active",
    cursor: str | None = None,
    limit: Limit = 20,
    lang: LangQ = "rw",
) -> TicketPage:
    rows = await service.shop_page(
        session,
        business_id=p.business_id,
        statuses=SHOP_FILTERS.get(filter),
        before=_before(cursor),
        limit=limit + 1,
    )
    return await _page(session, rows, limit, lang)


@router.get("/businesses/{business_id}/tickets/{ticket_id}", response_model=TicketOut)
async def shop_ticket(
    ticket_id: UUID, p: Members, session: DbSession, ctx: Ctx, lang: LangQ = "rw"
) -> JSONResponse:
    t = await service.shop_ticket(session, p.business_id, ticket_id)
    return _tagged(await _detail(session, ctx, t, lang, audience="shop"))


@router.post("/businesses/{business_id}/tickets/{ticket_id}/transition", response_model=TicketOut)
async def shop_transition(
    ticket_id: UUID,
    body: TransitionIn,
    p: Members,
    session: DbSession,
    ctx: Ctx,
    if_match: IfMatch = None,
    lang: LangQ = "rw",
) -> JSONResponse:
    t = await service.transition(
        session,
        business_id=p.business_id,
        ticket_id=ticket_id,
        to=body.to,
        actor_user_id=p.user_id,
        if_match=if_match,
        note=(body.note or "").strip() or None,
        cancel_reason=body.cancel_reason,
        now=utcnow(),
    )
    return _tagged(await _detail(session, ctx, t, lang, audience="shop"))


@router.post("/businesses/{business_id}/tickets/{ticket_id}/assign", response_model=TicketOut)
async def shop_assign(
    ticket_id: UUID,
    body: AssignIn,
    p: Managers,
    session: DbSession,
    ctx: Ctx,
    if_match: IfMatch = None,
    lang: LangQ = "rw",
) -> JSONResponse:
    if body.technician_user_id is not None:
        members = await businesses.member_ids(
            session, p.business_id, roles=("owner", "manager", "staff", "technician")
        )
        if body.technician_user_id not in members:
            raise NotFound("business.member_not_found")
    t = await service.assign(
        session,
        business_id=p.business_id,
        ticket_id=ticket_id,
        technician_user_id=body.technician_user_id,
        actor_user_id=p.user_id,
        if_match=if_match,
        now=utcnow(),
    )
    return _tagged(await _detail(session, ctx, t, lang, audience="shop"))


@router.post("/businesses/{business_id}/tickets/{ticket_id}/handover", response_model=TicketOut)
async def shop_handover(
    ticket_id: UUID,
    p: Members,
    session: DbSession,
    ctx: Ctx,
    if_match: IfMatch = None,
    lang: LangQ = "rw",
) -> JSONResponse:
    t = await service.handover(
        session,
        business_id=p.business_id,
        ticket_id=ticket_id,
        actor_user_id=p.user_id,
        if_match=if_match,
        now=utcnow(),
    )
    return _tagged(await _detail(session, ctx, t, lang, audience="shop"))


@router.post(
    "/businesses/{business_id}/tickets/{ticket_id}/evidence",
    response_model=TicketOut,
    status_code=201,
)
async def add_evidence(
    ticket_id: UUID,
    body: EvidenceIn,
    p: Members,
    session: DbSession,
    ctx: Ctx,
    lang: LangQ = "rw",
) -> JSONResponse:
    await service.attach_evidence(
        session,
        business_id=p.business_id,
        ticket_id=ticket_id,
        user_id=p.user_id,
        stage=body.stage,
        media_ids=body.media_ids,
        caption=(body.caption or "").strip() or None,
        now=utcnow(),
    )
    t = await service.shop_ticket(session, p.business_id, ticket_id)
    return _tagged(await _detail(session, ctx, t, lang, audience="shop"), 201)


@router.delete("/businesses/{business_id}/tickets/{ticket_id}/evidence/{link_id}", status_code=204)
async def remove_evidence(
    ticket_id: UUID, link_id: UUID, p: Members, session: DbSession
) -> Response:
    await service.remove_evidence(
        session, business_id=p.business_id, ticket_id=ticket_id, link_id=link_id, now=utcnow()
    )
    return Response(status_code=204)


async def _card(
    session: AsyncSession, ctx: service.TicketsContext, t: Any, fmt: str, lang: str
) -> Response:
    if not service.card_available(t):
        raise AppError("ticket.card_not_available", status=409, title="Not ready yet")
    categories, shops = await _names(session, [t], lang)
    data = service.render_card(
        ctx,
        t,
        shop_name=shops[t.business_id].name,
        item=categories.get(t.category_id, ""),
        now=utcnow(),
        fmt=fmt,
    )
    media_type = "application/pdf" if fmt == "pdf" else "image/png"
    return Response(
        data,
        media_type=media_type,
        headers={
            "Content-Disposition": f'inline; filename="job-summary-{t.public_code}.{fmt}"',
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/businesses/{business_id}/tickets/{ticket_id}/warranty-card")
async def shop_card(
    ticket_id: UUID,
    p: Members,
    session: DbSession,
    ctx: Ctx,
    format: Annotated[str, Query(pattern="^(png|pdf)$")] = "png",
    lang: LangQ = "en",
) -> Response:
    t = await service.shop_ticket(session, p.business_id, ticket_id)
    return await _card(session, ctx, t, format, lang)


@router.get("/businesses/{business_id}/dashboard", response_model=DashboardOut)
async def dashboard(p: Members, session: DbSession) -> DashboardOut:
    now = utcnow()
    counts = await service.dashboard_counts(session, p.business_id, now=now)
    return DashboardOut(
        new_requests=await requests.new_for_shop(session, p.business_id),
        quotes_waiting=await quotes.shop_waiting(session, p.business_id),
        active_repairs=counts["active"] - counts["ready"],
        ready_for_collection=counts["ready"],
        overdue=counts["overdue"],
        awaiting_confirmation=counts["awaiting_confirmation"],
        unanswered_reviews=await reviews.unanswered(session, p.business_id),
        unread_messages=sum(
            (await conversations.member_unread(session, p.business_id, p.user_id)).values()
        ),
        by_status=counts["by_status"],
    )


@router.get("/businesses/{business_id}/insights", response_model=InsightsOut)
async def insights(
    p: Managers,
    session: DbSession,
    days: Annotated[int, Query(ge=7, le=365)] = 30,
    lang: LangQ = "rw",
) -> InsightsOut:
    now = utcnow()
    since = now - timedelta(days=days)
    tk = await service.insights(session, p.business_id, since=since)
    q = await quotes.shop_counts(session, p.business_id, since=since)
    sent = sum(q.values())
    approved = q.get("approved", 0)
    summary = (await reviews.summaries(session, [p.business_id])).get(p.business_id)
    cats = {
        c.id: catalog.category_name(c, lang)
        for c in await catalog.get_categories(session, [c for c, _ in tk["top_categories"]])
    }
    done = tk["completed"]
    median = tk["median_seconds_to_ready"]
    return InsightsOut(
        days=days,
        quotes_sent=sent,
        quotes_approved=approved,
        approval_rate=(approved / sent) if sent else None,
        repairs_completed=done,
        repairs_cancelled=tk["cancelled"],
        median_hours_to_ready=round(median / 3600, 1) if median is not None else None,
        on_time_rate=(tk["on_time"] / done) if done else None,
        average_rating=round(summary[1], 2) if summary else None,
        reviews=summary[0] if summary else 0,
        revenue_collected=tk["revenue"],
        currency="RWF",
        top_categories=[
            CategoryCount(category_id=c, name=cats.get(c, ""), count=n)
            for c, n in tk["top_categories"]
        ],
    )


@router.get("/businesses/{business_id}/reviews", response_model=ReviewPage)
async def shop_reviews(
    p: Members, session: DbSession, cursor: str | None = None, limit: Limit = 20
) -> ReviewPage:
    rows = await reviews.shop_page(session, p.business_id, before=_before(cursor), limit=limit + 1)
    page = rows[:limit]
    summary = (await reviews.summaries(session, [p.business_id])).get(p.business_id)
    return ReviewPage(
        summary=_summary_out(summary),
        items=[_review_out(r, with_status=True) for r in page],
        next_cursor=encode_cursor({"id": str(page[-1].id)}) if len(rows) > limit and page else None,
    )


@router.post("/businesses/{business_id}/reviews/{review_id}/reply", response_model=ReviewOut)
async def reply_to_review(
    review_id: UUID, body: ReplyIn, p: Members, session: DbSession
) -> ReviewOut:
    r = await reviews.reply(
        session,
        business_id=p.business_id,
        review_id=review_id,
        user_id=p.user_id,
        text=body.text,
        now=utcnow(),
    )
    return _review_out(r, with_status=True)


# --- customer -----------------------------------------------------------------------------------


@router.get("/me/tickets", response_model=TicketPage)
async def my_tickets(
    session: DbSession,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
    cursor: str | None = None,
    limit: Limit = 20,
    lang: LangQ = "rw",
) -> TicketPage:
    ref = await _who(session, quotes_ctx, principal, guest)
    rows = await service.mine(session, ref, before=_before(cursor), limit=limit + 1)
    return await _page(session, rows, limit, lang)


@router.get("/me/tickets/{ticket_id}", response_model=TicketOut)
async def my_ticket(
    ticket_id: UUID,
    session: DbSession,
    ctx: Ctx,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
    lang: LangQ = "rw",
) -> JSONResponse:
    ref = await _who(session, quotes_ctx, principal, guest)
    t = await service.customer_ticket(session, ref, ticket_id)
    return _tagged(await _detail(session, ctx, t, lang, audience="customer", customer_ref=ref))


@router.get("/me/requests/{request_id}/ticket", response_model=TicketOut)
async def my_request_ticket(
    request_id: UUID,
    session: DbSession,
    ctx: Ctx,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
    lang: LangQ = "rw",
) -> JSONResponse:
    ref = await _who(session, quotes_ctx, principal, guest)
    t = await service.customer_ticket_for_request(session, ref, request_id)
    return _tagged(await _detail(session, ctx, t, lang, audience="customer", customer_ref=ref))


@router.get("/public/requests/track/{token}/ticket", response_model=TicketOut)
async def track_ticket(
    token: str, session: DbSession, ctx: Ctx, quotes_ctx: QuotesCtx, lang: LangQ = "rw"
) -> JSONResponse:
    """Read-only view for whoever holds the tracking link; acting needs a verified phone."""
    request = await requests.by_track_token(session, quotes_ctx.requests, token=token)
    t = await service.customer_ticket_for_request(session, request.customer_ref, request.id)
    out = await _detail(
        session, ctx, t, lang, audience="customer", customer_ref=request.customer_ref
    )
    return _tagged(out)


@router.post("/me/tickets/{ticket_id}/confirm-collection", response_model=TicketOut)
async def confirm_collection(
    ticket_id: UUID,
    session: DbSession,
    ctx: Ctx,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
    lang: LangQ = "rw",
) -> JSONResponse:
    ref = await _who(session, quotes_ctx, principal, guest)
    t = await service.confirm_collection(
        session, customer_ref=ref, ticket_id=ticket_id, now=utcnow()
    )
    return _tagged(await _detail(session, ctx, t, lang, audience="customer", customer_ref=ref))


@router.post("/me/tickets/{ticket_id}/cancel", response_model=TicketOut)
async def cancel_ticket(
    ticket_id: UUID,
    session: DbSession,
    ctx: Ctx,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
    lang: LangQ = "rw",
) -> JSONResponse:
    ref = await _who(session, quotes_ctx, principal, guest)
    t = await service.cancel_by_customer(
        session, customer_ref=ref, ticket_id=ticket_id, now=utcnow()
    )
    return _tagged(await _detail(session, ctx, t, lang, audience="customer", customer_ref=ref))


@router.get("/me/tickets/{ticket_id}/warranty-card")
async def my_card(
    ticket_id: UUID,
    session: DbSession,
    ctx: Ctx,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
    format: Annotated[str, Query(pattern="^(png|pdf)$")] = "png",
    lang: LangQ = "en",
) -> Response:
    ref = await _who(session, quotes_ctx, principal, guest)
    t = await service.customer_ticket(session, ref, ticket_id)
    return await _card(session, ctx, t, format, lang)


@router.post("/reviews", response_model=ReviewOut, status_code=201)
async def create_review(
    body: ReviewIn,
    session: DbSession,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
) -> ReviewOut:
    ref = await _who(session, quotes_ctx, principal, guest)
    r = await reviews.create(
        session,
        customer_ref=ref,
        ticket_id=body.ticket_id,
        rating=body.rating,
        body=body.body,
        lang=body.lang,
        now=utcnow(),
    )
    return _review_out(r, with_status=True)


@router.post("/reports", status_code=201, response_model=ReportOut)
async def create_report(
    body: ReportIn, principal: CurrentPrincipal, session: DbSession
) -> ReportOut:
    """Signed-in people only: a report needs someone to answer to."""
    from app.db.rls import set_rls_context

    await set_rls_context(session, user_id=principal.user_id)
    row = await reviews.report(
        session,
        reporter_user_id=principal.user_id,
        subject_type=body.subject_type,
        subject_id=body.subject_id,
        reason=body.reason,
        note=body.note,
    )
    return _report_out(row)


# --- public -------------------------------------------------------------------------------------


@router.get("/public/warranty/{code}", response_model=PublicWarrantyOut)
async def public_warranty(code: str, session: DbSession, lang: LangQ = "rw") -> PublicWarrantyOut:
    from app.core.public_code import normalise_public_code

    normal = normalise_public_code(code)
    t = await service.public_by_code(session, normal) if normal else None
    if t is None or not service.card_available(t):
        raise NotFound("ticket.not_found")
    categories, shops = await _names(session, [t], lang)
    return PublicWarrantyOut(
        public_code=t.public_code,
        shop_name=shops[t.business_id].name,
        shop_slug=shops[t.business_id].slug,
        item=categories.get(t.category_id, ""),
        status=t.status,
        warranty=_warranty(t, utcnow()),
        covered_total=t.total_amount,
        currency=t.currency,
    )


@router.get("/public/businesses/{slug}/reviews", response_model=ReviewPage)
async def public_reviews(
    slug: str, session: DbSession, cursor: str | None = None, limit: Limit = 20
) -> ReviewPage:
    biz = await businesses.resolve_public(session, slug)
    rows = await reviews.public_page(session, biz.id, before=_before(cursor), limit=limit + 1)
    page = rows[:limit]
    summary = (await reviews.summaries(session, [biz.id])).get(biz.id)
    return ReviewPage(
        summary=_summary_out(summary),
        items=[_review_out(r) for r in page],
        next_cursor=encode_cursor({"id": str(page[-1].id)}) if len(rows) > limit and page else None,
    )


# --- staff --------------------------------------------------------------------------------------


def _report_out(r: Any) -> ReportOut:
    return ReportOut(
        id=r.id,
        subject_type=r.subject_type,
        subject_id=r.subject_id,
        subject_business_id=r.subject_business_id,
        reason=r.reason,
        note=r.note,
        status=r.status,
        outcome=r.outcome,
        created_at=r.created_at,
        handled_at=r.handled_at,
    )


@router.get("/admin/reports", response_model=ReportPage)
async def report_queue(
    _: Moderators,
    session: DbSession,
    status: Annotated[str | None, Query(pattern="^(open|actioned|dismissed)$")] = "open",
    cursor: str | None = None,
    limit: Limit = 20,
) -> ReportPage:
    rows = await reviews.report_queue(
        session, status=status, before=_before(cursor), limit=limit + 1
    )
    page = rows[:limit]
    return ReportPage(
        items=[_report_out(r) for r in page],
        next_cursor=encode_cursor({"id": str(page[-1].id)}) if len(rows) > limit and page else None,
        open_count=await reviews.open_reports(session),
    )


@router.post("/admin/reports/{report_id}/resolve", response_model=ReportOut)
async def resolve_report(
    report_id: UUID, body: ResolveIn, staff: Moderators, session: DbSession
) -> ReportOut:
    pending = await reviews.get_report(session, report_id)
    if (
        body.action == "hide_message"
        and pending.subject_type == "message"
        and pending.status == "open"
    ):
        reason = body.hide_reason or pending.reason
        await conversations.hide(
            session,
            pending.subject_id,
            reason=reason if reason in ("abuse", "personal_data", "spam", "scam") else "other",
            now=utcnow(),
        )
    row = await reviews.resolve_report(
        session,
        report_id=report_id,
        staff_user_id=staff.user_id,
        action=body.action,
        hide_reason=body.hide_reason,
        now=utcnow(),
    )
    if row.subject_type == "message":
        await _close_to_staff(session, row.subject_id)
    return _report_out(row)


async def _close_to_staff(session: AsyncSession, message_id: UUID) -> None:
    """Once no report about a thread is open, staff can no longer read it."""
    async with system_context(session):
        message = await conversations.message(session, message_id)
        if message is None:
            return
        ids = await conversations.message_ids(session, message.conversation_id)
    if not await reviews.open_message_reports(session, ids):
        await conversations.clear_reported(session, message.conversation_id)


@router.post("/admin/reviews/{review_id}/hide", response_model=ReviewOut)
async def hide_review(
    review_id: UUID, body: HideIn, staff: Moderators, session: DbSession
) -> ReviewOut:
    r = await reviews.hide(
        session, review_id=review_id, staff_user_id=staff.user_id, reason=body.reason, now=utcnow()
    )
    return _review_out(r, with_status=True)


@router.post("/admin/reviews/{review_id}/restore", response_model=ReviewOut)
async def restore_review(review_id: UUID, _: Moderators, session: DbSession) -> ReviewOut:
    r = await reviews.restore(session, review_id=review_id, now=utcnow())
    return _review_out(r, with_status=True)


@router.get("/admin/metrics/pilot")
async def pilot_metrics(
    _: StatsReader, session: DbSession, days: Annotated[int, Query(ge=1, le=365)] = 30
) -> dict[str, Any]:
    """Pilot report numbers (S6-07): repairs, evidence coverage, time to ready, reviews."""
    since = utcnow() - timedelta(days=days)
    t = await service.platform_stats(session, since)
    created = t["created"]
    return {
        "since": since,
        "tickets": t,
        "evidence_coverage": (t["with_evidence"] / created) if created else None,
        "reviews": await reviews.platform_stats(session, since),
        "open_reports": await reviews.open_reports(session),
    }
