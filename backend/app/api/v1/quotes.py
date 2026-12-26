"""Honest Quote API (S5): a composition router over quotes, requests, businesses, catalog,
identity and geo, like `requests.py`."""

from datetime import timedelta
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    BusinessCtx,
    BusinessPrincipal,
    IdentityCtx,
    OptionalPrincipal,
    StaffPrincipal,
    require_membership,
    require_permission,
)
from app.core.clock import utcnow
from app.core.errors import AppError, NotFound, Unauthorized
from app.core.idempotency import IdempotencyHandle, begin_idempotent
from app.core.pagination import decode_cursor, encode_cursor
from app.core.preconditions import etag
from app.db.rls import set_customer_ref
from app.db.session import DbSession
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.conversations import service as conversations
from app.modules.devices import service as devices
from app.modules.disputes import service as disputes
from app.modules.geo import service as geo
from app.modules.identity import service as identity
from app.modules.payments.service import holds
from app.modules.quotes import service
from app.modules.quotes.schemas import (
    CompareOut,
    CustomerQuoteOut,
    LineOut,
    PartQualityOut,
    QuoteCreateIn,
    QuoteDraftIn,
    QuoteMetricsOut,
    QuoteShopOut,
    QuoteSuggestionOut,
    QuoteSummaryOut,
    ShopQuoteOut,
    ShopQuotePage,
    SnapshotOut,
    WalkInIn,
    WalkInOut,
)
from app.modules.quotes.service import pure
from app.modules.requests import service as requests
from app.modules.reviews import service as reviews
from app.modules.tickets import service as tickets

Quote = Any  # ORM rows are opaque here: the service facade owns the models
QuoteLine = Any

router = APIRouter(tags=["quotes"])
LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$")]
IdemHeader = Annotated[str, Header(alias="Idempotency-Key")]
IfMatch = Annotated[str | None, Header(alias="If-Match")]
GuestHeader = Annotated[str | None, Header(alias="X-Guest-Token")]
Limit = Annotated[int, Query(ge=1, le=50)]
Members = Annotated[BusinessPrincipal, Depends(require_membership())]
StatsReader = Annotated[StaffPrincipal, Depends(require_permission("stats.read"))]


def _ctx(request: Request) -> service.QuotesContext:
    ctx: service.QuotesContext = request.app.state.quotes
    return ctx


Ctx = Annotated[service.QuotesContext, Depends(_ctx)]


def _before(cursor: str | None) -> UUID | None:
    decoded = decode_cursor(cursor)
    if not decoded:
        return None
    try:
        return UUID(decoded["id"])
    except (KeyError, ValueError) as exc:
        raise AppError("pagination.invalid_cursor", status=400, title="Invalid cursor") from exc


def _draft(body: QuoteDraftIn) -> service.DraftData:
    return service.DraftData(
        lines=[
            service.LineData(
                kind=line.kind,
                description=line.description,
                part_grade=line.part_grade,
                quantity=line.quantity,
                unit_amount=line.unit_amount,
                catalog_item_id=line.catalog_item_id,
            )
            for line in body.lines
        ],
        warranty_days=body.warranty_days,
        turnaround_hours=body.turnaround_hours,
        valid_days=body.valid_days,
        note=body.note,
    )


def _line_out(line: QuoteLine) -> LineOut:
    return LineOut(
        id=line.id,
        position=line.position,
        kind=line.kind,
        description=line.description,
        part_grade=line.part_grade,
        quantity=line.quantity,
        unit_amount=line.unit_amount,
        amount=line.amount,
        catalog_item_id=line.catalog_item_id,
    )


async def _context_names(session: AsyncSession, request_id: UUID, lang: str) -> tuple[str, str]:
    facts = await requests.facts(session, request_id)
    if facts is None:
        return "", ""
    categories = await catalog.get_categories(session, [facts.category_id])
    area = await geo.get_area(session, facts.district_id)
    return (
        catalog.category_name(categories[0], lang) if categories else "",
        geo.area_name(area, lang) if area else "",
    )


async def _summary(session: AsyncSession, q: Quote, lang: str) -> QuoteSummaryOut:
    item, district = await _context_names(session, q.request_id, lang)
    return QuoteSummaryOut(
        id=q.id,
        request_id=q.request_id,
        status=q.status,
        revision=q.revision,
        currency=q.currency,
        total_amount=q.total_amount,
        warranty_days=q.warranty_days,
        turnaround_hours=q.turnaround_hours,
        valid_until=q.valid_until,
        walk_in=q.walk_in,
        item=item,
        district_name=district,
        created_at=q.created_at,
        sent_at=q.sent_at,
    )


async def _shop_out(
    session: AsyncSession, q: Quote, lines: list[QuoteLine], lang: str
) -> ShopQuoteOut:
    base = await _summary(session, q, lang)
    return ShopQuoteOut(
        **base.model_dump(),
        public_code=q.public_code,
        valid_days=q.valid_days,
        note=q.note,
        lines=[_line_out(x) for x in lines],
        supersedes_id=q.supersedes_id,
        decided_at=q.decided_at,
        etag=etag(service.etag_of(q)),
    )


def _tagged(out: ShopQuoteOut, status_code: int = 200) -> JSONResponse:
    return JSONResponse(
        out.model_dump(mode="json"), status_code=status_code, headers={"ETag": out.etag}
    )


async def _idem(
    session: AsyncSession, key: str, principal: str, fingerprint: str
) -> IdempotencyHandle:
    return await begin_idempotent(
        session, key=key, principal=principal[:80], fingerprint=fingerprint
    )


# --- shop ---------------------------------------------------------------------------------------


@router.post(
    "/businesses/{business_id}/quotes",
    status_code=201,
    response_model=ShopQuoteOut,
    summary="Start a quote (draft) for a request this shop received",
)
async def create_quote(
    body: QuoteCreateIn,
    p: Members,
    session: DbSession,
    idempotency_key: IdemHeader,
    lang: LangQ = "rw",
) -> JSONResponse:
    handle = await _idem(
        session,
        idempotency_key,
        f"b:{p.business_id}:{p.user_id}",
        f"POST quotes|{body.model_dump_json()}",
    )
    if handle.replay is not None:
        q, lines = await service.shop_quote(
            session, business_id=p.business_id, quote_id=UUID(handle.replay.body["id"])
        )
        return _tagged(await _shop_out(session, q, lines, lang), handle.replay.status_code)
    q, lines = await service.create_draft(
        session,
        business_id=p.business_id,
        user_id=p.user_id,
        request_id=body.request_id,
        data=_draft(body),
        now=utcnow(),
    )
    await handle.complete(201, {"id": str(q.id)})
    return _tagged(await _shop_out(session, q, lines, lang), 201)


@router.get(
    "/businesses/{business_id}/quotes",
    response_model=ShopQuotePage,
    summary="This shop's quotes",
)
async def list_quotes(
    p: Members,
    session: DbSession,
    status: Annotated[
        str | None,
        Query(pattern="^(draft|sent|approved|declined|not_chosen|withdrawn|expired|superseded)$"),
    ] = None,
    request_id: UUID | None = None,
    cursor: str | None = None,
    limit: Limit = 20,
    lang: LangQ = "rw",
) -> ShopQuotePage:
    rows = await service.shop_quotes(
        session,
        business_id=p.business_id,
        status=status,
        request_id=request_id,
        before=_before(cursor),
        limit=limit + 1,
    )
    return ShopQuotePage(
        items=[await _summary(session, q, lang) for q in rows[:limit]],
        next_cursor=encode_cursor({"id": str(rows[limit - 1].id)}) if len(rows) > limit else None,
    )


@router.get("/businesses/{business_id}/quotes/{quote_id}", response_model=ShopQuoteOut)
async def get_quote(
    quote_id: UUID, p: Members, session: DbSession, lang: LangQ = "rw"
) -> JSONResponse:
    q, lines = await service.shop_quote(session, business_id=p.business_id, quote_id=quote_id)
    return _tagged(await _shop_out(session, q, lines, lang))


@router.put(
    "/businesses/{business_id}/quotes/{quote_id}",
    response_model=ShopQuoteOut,
    summary="Replace a draft (send the ETag you loaded in If-Match)",
)
async def update_quote(
    quote_id: UUID,
    body: QuoteDraftIn,
    p: Members,
    session: DbSession,
    if_match: IfMatch = None,
    lang: LangQ = "rw",
) -> JSONResponse:
    q, lines = await service.update_draft(
        session,
        business_id=p.business_id,
        quote_id=quote_id,
        data=_draft(body),
        if_match=if_match,
        now=utcnow(),
    )
    return _tagged(await _shop_out(session, q, lines, lang))


async def _transition(
    name: str,
    session: AsyncSession,
    p: BusinessPrincipal,
    quote_id: UUID,
    key: str,
    lang: str,
    act: Any,
) -> JSONResponse:
    handle = await _idem(session, key, f"b:{p.business_id}:{p.user_id}", f"{name}|{quote_id}")
    if handle.replay is None:
        await act()
        await handle.complete(200, {"ok": True})
    q, lines = await service.shop_quote(session, business_id=p.business_id, quote_id=quote_id)
    return _tagged(await _shop_out(session, q, lines, lang))


@router.post("/businesses/{business_id}/quotes/{quote_id}/send", response_model=ShopQuoteOut)
async def send_quote(
    quote_id: UUID,
    p: Members,
    session: DbSession,
    idempotency_key: IdemHeader,
    if_match: IfMatch = None,
    lang: LangQ = "rw",
) -> JSONResponse:
    async def act() -> None:
        await service.send(
            session,
            business_id=p.business_id,
            quote_id=quote_id,
            if_match=if_match,
            now=utcnow(),
        )

    return await _transition("send", session, p, quote_id, idempotency_key, lang, act)


@router.post("/businesses/{business_id}/quotes/{quote_id}/withdraw", response_model=ShopQuoteOut)
async def withdraw_quote(
    quote_id: UUID,
    p: Members,
    session: DbSession,
    idempotency_key: IdemHeader,
    if_match: IfMatch = None,
    lang: LangQ = "rw",
) -> JSONResponse:
    async def act() -> None:
        await service.withdraw(
            session,
            business_id=p.business_id,
            quote_id=quote_id,
            if_match=if_match,
            now=utcnow(),
        )

    return await _transition("withdraw", session, p, quote_id, idempotency_key, lang, act)


@router.post(
    "/businesses/{business_id}/quotes/{quote_id}/revise",
    status_code=201,
    response_model=ShopQuoteOut,
    summary="Copy an earlier quote into a new draft",
)
async def revise_quote(
    quote_id: UUID,
    p: Members,
    session: DbSession,
    idempotency_key: IdemHeader,
    lang: LangQ = "rw",
) -> JSONResponse:
    handle = await _idem(
        session, idempotency_key, f"b:{p.business_id}:{p.user_id}", f"revise|{quote_id}"
    )
    if handle.replay is not None:
        q, lines = await service.shop_quote(
            session, business_id=p.business_id, quote_id=UUID(handle.replay.body["id"])
        )
        return _tagged(await _shop_out(session, q, lines, lang), 201)
    q, lines = await service.revise(
        session,
        business_id=p.business_id,
        user_id=p.user_id,
        quote_id=quote_id,
        now=utcnow(),
    )
    await handle.complete(201, {"id": str(q.id)})
    return _tagged(await _shop_out(session, q, lines, lang), 201)


@router.get(
    "/businesses/{business_id}/requests/{request_id}/quote-suggestions",
    response_model=list[QuoteSuggestionOut],
    summary="Lines from this shop's catalogue that fit the request",
)
async def suggestions(request_id: UUID, p: Members, session: DbSession) -> list[QuoteSuggestionOut]:
    return [
        QuoteSuggestionOut(**s)
        for s in await service.suggestions(
            session, business_id=p.business_id, request_id=request_id, now=utcnow()
        )
    ]


@router.post(
    "/businesses/{business_id}/walk-ins",
    status_code=201,
    response_model=WalkInOut,
    summary="Open a request and quote for a customer at the counter",
    description=(
        "Only this shop receives the request. Nothing is messaged to the customer: show "
        "`track_url` as a QR code and they approve on their own phone with a one-time code."
    ),
)
async def walk_in(
    body: WalkInIn,
    p: Members,
    session: DbSession,
    ctx: Ctx,
    identity_ctx: IdentityCtx,
    business_ctx: BusinessCtx,
    idempotency_key: IdemHeader,
    lang: LangQ = "rw",
) -> JSONResponse:
    e164 = identity.parse_phone(body.customer_phone, identity_ctx)
    handle = await _idem(
        session,
        idempotency_key,
        f"b:{p.business_id}:{p.user_id}",
        f"POST walk-ins|{e164}|{body.model_dump_json(exclude={'customer_phone'})}",
    )
    now = utcnow()

    async def build(request_id: UUID, quote_id: UUID) -> JSONResponse:
        q, lines = await service.shop_quote(session, business_id=p.business_id, quote_id=quote_id)
        out = await _shop_out(session, q, lines, lang)
        r = await requests.facts(session, request_id)
        token = None
        if r is not None:
            token = requests.track_token_for(ctx.requests, r.public_code, r.id)
        url = f"{ctx.settings.web_public_url.rstrip('/')}/track/{token}" if token else None
        return JSONResponse(
            WalkInOut(request_id=request_id, quote=out, track_url=url).model_dump(mode="json"),
            status_code=201,
        )

    if handle.replay is not None:
        return await build(
            UUID(handle.replay.body["request_id"]), UUID(handle.replay.body["quote_id"])
        )
    shop = await businesses.get_business(session, p.business_id)
    existing_user = await identity.user_id_by_phone(session, e164)
    ref = (
        requests.user_ref(existing_user)
        if existing_user
        else requests.guest_ref(ctx.requests, e164)
    )
    request = await requests.create_walk_in(
        session,
        ctx.requests,
        business_id=p.business_id,
        customer_ref=ref,
        customer_user_id=existing_user,
        phone=e164,
        data=requests.NewRequest(
            category_id=body.category_id,
            district_id=body.district_id or shop.admin_area_id,
            description=body.description.strip(),
            fault_code=body.fault_code,
            urgency="today",
            lat=None,
            lng=None,
            share_phone=True,
            photo_media_ids=[],
            lang=lang,
        ),
        now=now,
    )
    q, _ = await service.create_draft(
        session,
        business_id=p.business_id,
        user_id=p.user_id,
        request_id=request.id,
        data=_draft(body),
        now=now,
        walk_in=True,
    )
    if body.send:
        await service.send(
            session,
            business_id=p.business_id,
            quote_id=q.id,
            if_match=etag(service.etag_of(q)),
            now=now,
        )
    await handle.complete(201, {"request_id": str(request.id), "quote_id": str(q.id)})
    return await build(request.id, q.id)


# --- customer -----------------------------------------------------------------------------------


async def _who(
    session: AsyncSession,
    ctx: service.QuotesContext,
    principal: Any,
    guest_token: str | None,
) -> str:
    """The customer reference of the caller: a signed-in account (merging anything addressed to
    their phone as a guest) or a guest who proved a phone by OTP."""
    if principal is not None:
        phone = await identity.phone_of(session, principal.user_id)
        if phone:
            await requests.claim_guest_requests(
                session, ctx.requests, user_id=principal.user_id, phone=phone
            )
            await service.claim_guest_quotes(session, ctx, user_id=principal.user_id, phone=phone)
            await conversations.claim_guest_threads(
                session,
                guest_ref=requests.guest_ref(ctx.requests, phone),
                user_ref=requests.user_ref(principal.user_id),
            )
            # Repairs, cases and reviews follow too (the ticket and review guards allow only
            # this column to move).
            guest = requests.guest_ref(ctx.requests, phone)
            mine = requests.user_ref(principal.user_id)
            await tickets.claim_guest_tickets(session, guest_ref=guest, user_ref=mine)
            await disputes.claim_guest_cases(session, guest_ref=guest, user_ref=mine)
            await reviews.claim_guest_reviews(session, guest_ref=guest, user_ref=mine)
            await holds.claim_guest(session, guest_ref=guest, user_ref=mine)
            await devices.claim_guest_devices(
                session,
                guest_ref=requests.guest_ref(ctx.requests, phone),
                user_ref=requests.user_ref(principal.user_id),
                user_id=principal.user_id,
            )
        ref = requests.user_ref(principal.user_id)
    else:
        if not guest_token:
            raise Unauthorized("auth.unauthorized")
        ref = (
            await requests.guest_from_token(session, ctx.requests, token=guest_token, now=utcnow())
        ).ref
    await set_customer_ref(session, ref)
    return ref


async def _compare(
    session: AsyncSession,
    business_ctx: businesses.BusinessContext,
    *,
    customer_ref: str,
    request_id: UUID,
    lang: str,
) -> CompareOut:
    now = utcnow()
    facts = await requests.facts(session, request_id)
    if facts is None or facts.customer_ref != customer_ref:
        raise NotFound("request.not_found")
    view = await service.customer_view(
        session, customer_ref=customer_ref, request_id=request_id, now=now
    )
    quotes: list[Quote] = view["quotes"]
    cards = await businesses.public_summaries(
        session, business_ctx, list({q.business_id for q in quotes}), lang=lang
    )
    tiers = {k: c["verification_tier"] for k, c in cards.items()}
    won = pure.badges(service.offers(quotes, view["lines"], view["distances"], tiers))
    out: list[CustomerQuoteOut] = []
    for q in quotes:
        card = cards.get(q.business_id)
        if card is None:
            continue
        lines = view["lines"][q.id]
        quality = pure.part_quality([x.part_grade for x in lines if x.part_grade])
        snap = view["snapshots"].get(q.id)
        out.append(
            CustomerQuoteOut(
                id=q.id,
                request_id=q.request_id,
                status=q.status,
                shop=QuoteShopOut(
                    business_id=q.business_id,
                    name=card["name"],
                    slug=card["slug"],
                    verification_tier=card["verification_tier"],
                    distance_m=view["distances"].get(q.business_id),
                    contact_phone=card["contact_phone"],
                    whatsapp_phone=card["whatsapp_phone"],
                    approved_quotes_12m=view["approved_counts"].get(q.business_id, 0),
                ),
                currency=q.currency,
                total_amount=q.total_amount,
                lines=[_line_out(x) for x in lines],
                warranty_days=q.warranty_days,
                turnaround_hours=q.turnaround_hours,
                valid_until=q.valid_until,
                note=q.note,
                sent_at=q.sent_at,
                etag=etag(service.etag_of(q)),
                part_quality=PartQualityOut(grade=quality[0], rank=quality[1]) if quality else None,
                badges=won.get(q.id, []),
                snapshot=SnapshotOut(approved_at=snap.approved_at, sha256=snap.sha256.hex())
                if snap
                else None,
            )
        )
    approved = next((x.id for x in out if x.status == "approved"), None)
    return CompareOut(
        request_id=request_id,
        request_status=facts.status,
        approved_quote_id=approved,
        quotes=out,
    )


@router.get(
    "/me/requests/{request_id}/quotes",
    response_model=CompareOut,
    summary="Compare the quotes you received",
)
async def my_quotes(
    request_id: UUID,
    session: DbSession,
    ctx: Ctx,
    business_ctx: BusinessCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
    lang: LangQ = "rw",
) -> CompareOut:
    ref = await _who(session, ctx, principal, guest)
    return await _compare(session, business_ctx, customer_ref=ref, request_id=request_id, lang=lang)


@router.get(
    "/public/requests/track/{token}/quotes",
    response_model=CompareOut,
    summary="Compare quotes from a tracking link (no login)",
)
async def track_quotes(
    token: str, session: DbSession, ctx: Ctx, business_ctx: BusinessCtx, lang: LangQ = "rw"
) -> CompareOut:
    request = await requests.by_track_token(session, ctx.requests, token=token)
    return await _compare(
        session, business_ctx, customer_ref=request.customer_ref, request_id=request.id, lang=lang
    )


async def _decide(
    which: str,
    quote_id: UUID,
    session: AsyncSession,
    ctx: service.QuotesContext,
    business_ctx: businesses.BusinessContext,
    principal: Any,
    guest: str | None,
    key: str,
    if_match: str | None,
    lang: str,
) -> CompareOut:
    ref = await _who(session, ctx, principal, guest)
    handle = await _idem(session, key, ref, f"{which}|{quote_id}")
    request_id: UUID | None = None
    if handle.replay is not None:
        request_id = UUID(handle.replay.body["request_id"])
    else:
        if which == "approve":
            q, _ = await service.approve(
                session, customer_ref=ref, quote_id=quote_id, if_match=if_match, now=utcnow()
            )
        else:
            q = await service.decline(
                session, customer_ref=ref, quote_id=quote_id, if_match=if_match, now=utcnow()
            )
        request_id = q.request_id
        await handle.complete(200, {"request_id": str(request_id)})
    return await _compare(session, business_ctx, customer_ref=ref, request_id=request_id, lang=lang)


@router.post(
    "/quotes/{quote_id}/approve",
    response_model=CompareOut,
    summary="Approve a quote (signed in, or with a guest token)",
    description="`If-Match` must carry the `etag` of the quote you looked at.",
)
async def approve_quote(
    quote_id: UUID,
    session: DbSession,
    ctx: Ctx,
    business_ctx: BusinessCtx,
    principal: OptionalPrincipal,
    idempotency_key: IdemHeader,
    if_match: IfMatch = None,
    guest: GuestHeader = None,
    lang: LangQ = "rw",
) -> CompareOut:
    return await _decide(
        "approve",
        quote_id,
        session,
        ctx,
        business_ctx,
        principal,
        guest,
        idempotency_key,
        if_match,
        lang,
    )


@router.post("/quotes/{quote_id}/decline", response_model=CompareOut)
async def decline_quote(
    quote_id: UUID,
    session: DbSession,
    ctx: Ctx,
    business_ctx: BusinessCtx,
    principal: OptionalPrincipal,
    idempotency_key: IdemHeader,
    if_match: IfMatch = None,
    guest: GuestHeader = None,
    lang: LangQ = "rw",
) -> CompareOut:
    return await _decide(
        "decline",
        quote_id,
        session,
        ctx,
        business_ctx,
        principal,
        guest,
        idempotency_key,
        if_match,
        lang,
    )


# --- staff --------------------------------------------------------------------------------------


@router.get(
    "/admin/metrics/quotes",
    response_model=QuoteMetricsOut,
    summary="Time to first quote, quotes per request and acceptance (stage-2 gate)",
)
async def quote_metrics(
    _: StatsReader, session: DbSession, days: Annotated[int, Query(ge=1, le=365)] = 30
) -> QuoteMetricsOut:
    now = utcnow()
    since = now - timedelta(days=days)
    m = await service.metrics(session, since=since)
    matched = await requests.matched_count_since(session, since=since)
    three = m["requests_with_three_or_more"]
    return QuoteMetricsOut(
        since=since,
        matched_requests=matched,
        share_with_three_or_more=(three / matched) if matched else None,
        **m,
    )
