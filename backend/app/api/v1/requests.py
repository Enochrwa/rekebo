"""Requests (S4-03/04/05): a composition router over requests, catalog, geo, businesses, media,
identity and notifications, so none of those modules has to know about the others."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    BusinessCtx,
    BusinessPrincipal,
    CurrentPrincipal,
    IdentityCtx,
    IpHash,
    OptionalPrincipal,
    require_membership,
)
from app.core.clock import utcnow
from app.core.errors import AppError, Unauthorized
from app.core.idempotency import begin_idempotent
from app.core.pagination import decode_cursor, encode_cursor
from app.db.rls import set_customer_ref
from app.db.session import DbSession
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.conversations import service as conversations
from app.modules.devices import service as devices
from app.modules.geo import service as geo
from app.modules.identity import service as identity
from app.modules.identity.schemas import RESEND_AFTER, OtpRequestOut
from app.modules.media import service as media
from app.modules.media.schemas import CreateMediaIn, CreateMediaOut, MediaOut, UploadTarget
from app.modules.notifications import service as notifications
from app.modules.quotes import service as quotes
from app.modules.requests import service
from app.modules.requests.schemas import (
    FaultDeviceOut,
    GuestCodeIn,
    GuestSessionOut,
    GuestVerifyIn,
    PhotoOut,
    RequestCreateIn,
    RequestOut,
    RequestPage,
    RequestSettingsIn,
    RequestShopOut,
    RequestSummaryOut,
    RespondIn,
    ShopRequestOut,
    ShopRequestPage,
    ShopRequestSummaryOut,
)

router = APIRouter(tags=["requests"])
LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$")]
GuestHeader = Annotated[str | None, Header(alias="X-Guest-Token")]
IdemHeader = Annotated[str, Header(alias="Idempotency-Key")]
Limit = Annotated[int, Query(ge=1, le=50)]
Members = Annotated[BusinessPrincipal, Depends(require_membership())]
Managers = Annotated[BusinessPrincipal, Depends(require_membership("owner", "manager"))]


def _requests_ctx(request: Request) -> service.RequestsContext:
    ctx: service.RequestsContext = request.app.state.requests
    return ctx


def _notify_ctx(request: Request) -> notifications.NotificationContext:
    ctx: notifications.NotificationContext = request.app.state.notifications
    return ctx


Ctx = Annotated[service.RequestsContext, Depends(_requests_ctx)]
NotifyCtx = Annotated[notifications.NotificationContext, Depends(_notify_ctx)]


def _before(cursor: str | None) -> UUID | None:
    decoded = decode_cursor(cursor)
    if not decoded:
        return None
    try:
        return UUID(decoded["id"])
    except (KeyError, ValueError) as exc:
        raise AppError("pagination.invalid_cursor", status=400, title="Invalid cursor") from exc


async def _customer(
    session: AsyncSession,
    ctx: service.RequestsContext,
    principal: identity.Principal | None,
    guest_token: str | None,
) -> service.Customer:
    if principal is not None:
        phone = await identity.phone_of(session, principal.user_id)
        if phone is None:
            raise AppError("request.phone_required", status=409, title="No verified phone")
        return service.Customer(service.user_ref(principal.user_id), phone, principal.user_id)
    if not guest_token:
        raise Unauthorized("auth.unauthorized")
    return await service.guest_from_token(session, ctx, token=guest_token, now=utcnow())


async def _names(
    session: AsyncSession, category_id: UUID, district_id: UUID, lang: str
) -> tuple[str, str]:
    categories = await catalog.get_categories(session, [category_id])
    area = await geo.get_area(session, district_id)
    return (
        catalog.category_name(categories[0], lang) if categories else "",
        geo.area_name(area, lang) if area else "",
    )


async def _photos(
    session: AsyncSession, ctx: service.RequestsContext, ids: list[UUID]
) -> list[PhotoOut]:
    """Signed URLs for private photos. Only call after access to the request was established."""
    return [
        PhotoOut(id=a.id, variants=await media.signed_variants(ctx.media, a))
        for a in await media.assets_by_id(session, ids)
    ]


async def _summary(session: AsyncSession, r: object, lang: str) -> dict[str, object]:
    category, district = await _names(session, r.category_id, r.district_id, lang)  # type: ignore[attr-defined]
    count, approved = (await quotes.counts_for_requests(session, [r.id]))[r.id]  # type: ignore[attr-defined]
    return {
        "id": r.id,  # type: ignore[attr-defined]
        "status": r.status,  # type: ignore[attr-defined]
        "quote_count": count,
        "approved_quote_id": approved,
        "category_name": category,
        "fault_code": r.fault_code,  # type: ignore[attr-defined]
        "district_name": district,
        "urgency": r.urgency,  # type: ignore[attr-defined]
        "description": r.description,  # type: ignore[attr-defined]
        "recipient_count": r.recipient_count,  # type: ignore[attr-defined]
        "created_at": r.created_at,  # type: ignore[attr-defined]
        "expires_at": r.expires_at,  # type: ignore[attr-defined]
    }


async def _full(
    session: AsyncSession,
    ctx: service.RequestsContext,
    business_ctx: businesses.BusinessContext,
    request_id: UUID,
    customer_ref: str,
    lang: str,
) -> RequestOut:
    r = await service.my_request(session, customer_ref=customer_ref, request_id=request_id)
    recipients = await service.recipients_of(session, r.id)
    cards = await businesses.public_summaries(
        session, business_ctx, [x.business_id for x in recipients], lang=lang
    )
    shops = [
        RequestShopOut(
            business_id=x.business_id,
            name=card["name"],
            slug=card["slug"],
            verification_tier=card["verification_tier"],
            status=x.status,
            distance_m=x.distance_m,
            contact_phone=card["contact_phone"],
            whatsapp_phone=card["whatsapp_phone"],
        )
        for x in recipients
        if (card := cards.get(x.business_id))
    ]
    shops.sort(key=lambda s: s.status != "interested")
    return RequestOut(
        **await _summary(session, r, lang),
        track_token=service.track_token(ctx, r),
        share_phone=r.share_phone,
        photos=await _photos(session, ctx, r.photo_media_ids),
        shops=shops,
    )


# --- form options and guests ------------------------------------------------------------------


@router.get(
    "/public/request-options",
    response_model=list[FaultDeviceOut],
    summary="Repairable devices and their common faults",
)
async def request_options(session: DbSession, lang: LangQ = "rw") -> list[FaultDeviceOut]:
    out: list[FaultDeviceOut] = []
    for root in await catalog.tree(session, lang=lang):
        if root.kind != "device":
            continue
        for node in root.children or [root]:
            out.append(
                FaultDeviceOut(
                    id=node.id,
                    slug=node.slug,
                    name=node.name,
                    group=root.name if root.children else None,
                    faults=list(service.faults_for(node.slug)),
                )
            )
    return out


@router.post(
    "/guest/otp",
    status_code=202,
    response_model=OtpRequestOut,
    summary="Send a guest a one-time code",
    description="Same throttles as sign-in codes. The code only works with `/guest/verify`.",
)
async def guest_otp(
    body: GuestCodeIn,
    session: DbSession,
    identity_ctx: IdentityCtx,
    ip_hash: IpHash,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    lang: LangQ = "rw",
) -> OtpRequestOut | JSONResponse:
    e164 = identity.parse_phone(body.phone, identity_ctx)
    handle = await begin_idempotent(
        session,
        key=idempotency_key,
        principal=f"ip:{ip_hash or 'unknown'}",
        fingerprint=f"POST /v1/guest/otp|{e164}|{body.channel}",
    )
    if handle.replay is not None:
        return JSONResponse(handle.replay.body, status_code=handle.replay.status_code)
    expires_in = await identity.request_otp(
        session,
        identity_ctx,
        phone=body.phone,
        requested_channel=body.channel,
        purpose="guest_request",
        ip_hash=ip_hash,
        lang=lang,
        now=utcnow(),
    )
    out = OtpRequestOut(expires_in=expires_in, resend_after=RESEND_AFTER)
    await handle.complete(202, out.model_dump(mode="json"))
    return out


@router.post(
    "/guest/verify",
    response_model=GuestSessionOut,
    summary="Prove a phone number without creating an account",
    description="Request the code with `POST /guest/otp`.",
)
async def guest_verify(
    body: GuestVerifyIn, session: DbSession, ctx: Ctx, identity_ctx: IdentityCtx
) -> GuestSessionOut:
    phone = await identity.verify_phone(
        session,
        identity_ctx,
        phone=body.phone,
        code=body.code,
        purpose="guest_request",
        now=utcnow(),
    )
    token, ttl = await service.start_guest_session(session, ctx, phone=phone, now=utcnow())
    return GuestSessionOut(guest_token=token, expires_in=ttl)


@router.post(
    "/guest/media",
    status_code=201,
    response_model=CreateMediaOut,
    summary="Start a request photo upload as a guest",
)
async def guest_media(
    body: CreateMediaIn, session: DbSession, ctx: Ctx, guest: GuestHeader = None
) -> CreateMediaOut:
    customer = await _customer(session, ctx, None, guest)
    created = await media.create_upload(
        session,
        ctx.media,
        user_id=None,
        guest_ref=customer.ref,
        purpose=body.purpose,
        content_type=body.content_type,
        size_bytes=body.size_bytes,
        now=utcnow(),
    )
    return CreateMediaOut(
        id=created.asset.id,
        upload=UploadTarget(method="PUT", url=created.upload.url, headers=created.upload.headers),
        expires_in=created.expires_in,
        max_bytes=created.max_bytes,
    )


@router.post("/guest/media/{media_id}/complete", response_model=MediaOut)
async def guest_media_complete(
    media_id: UUID, session: DbSession, ctx: Ctx, guest: GuestHeader = None
) -> MediaOut:
    customer = await _customer(session, ctx, None, guest)
    a = await media.complete_upload(
        session,
        ctx.media,
        asset_id=media_id,
        user_id=None,
        guest_ref=customer.ref,
        now=utcnow(),
    )
    return MediaOut(
        id=a.id,
        purpose=a.purpose,
        status=a.status,
        width=a.width,
        height=a.height,
        variants=await media.signed_variants(ctx.media, a),
        reject_reason=a.reject_reason,
    )


# --- create ----------------------------------------------------------------------------------


@router.post(
    "/requests",
    status_code=201,
    response_model=RequestOut,
    summary="Ask nearby shops for help (signed in, or with a guest token)",
)
async def create_request(
    body: RequestCreateIn,
    session: DbSession,
    ctx: Ctx,
    business_ctx: BusinessCtx,
    notify_ctx: NotifyCtx,
    principal: OptionalPrincipal,
    idempotency_key: IdemHeader,
    guest: GuestHeader = None,
    lang: LangQ = "rw",
) -> RequestOut | JSONResponse:
    if not body.accept_terms:
        raise AppError("consent.required", status=422, title="Accept the terms to continue")
    customer = await _customer(session, ctx, principal, guest)
    handle = await begin_idempotent(
        session,
        key=idempotency_key,
        principal=customer.ref[:80],
        fingerprint=f"POST /v1/requests|{body.model_dump_json()}",
    )
    await set_customer_ref(session, customer.ref)
    if handle.replay is not None:
        # Only the id was stored: the response carries a capability token, so it is rebuilt.
        out = await _full(
            session, ctx, business_ctx, UUID(handle.replay.body["id"]), customer.ref, lang
        )
        return JSONResponse(out.model_dump(mode="json"), status_code=handle.replay.status_code)
    now = utcnow()
    created = await service.create(
        session,
        ctx,
        customer=customer,
        data=service.NewRequest(
            **body.model_dump(exclude={"notify_channels", "accept_terms"}), lang=lang
        ),
        now=now,
    )
    await notifications.opt_in(
        session,
        notify_ctx,
        phone=customer.phone,
        channels=list(body.notify_channels),
        source="request_form",
        now=now,
    )
    await handle.complete(201, {"id": str(created.id)})
    return await _full(session, ctx, business_ctx, created.id, customer.ref, lang)


# --- tracking link (no login) ------------------------------------------------------------------


@router.get("/public/requests/track/{token}", response_model=RequestOut, summary="Follow a request")
async def track(
    token: str, session: DbSession, ctx: Ctx, business_ctx: BusinessCtx, lang: LangQ = "rw"
) -> RequestOut:
    r = await service.by_track_token(session, ctx, token=token)
    return await _full(session, ctx, business_ctx, r.id, r.customer_ref, lang)


@router.post("/public/requests/track/{token}/cancel", response_model=RequestOut)
async def track_cancel(
    token: str, session: DbSession, ctx: Ctx, business_ctx: BusinessCtx, lang: LangQ = "rw"
) -> RequestOut:
    r = await service.by_track_token(session, ctx, token=token)
    await service.cancel(session, r)
    return await _full(session, ctx, business_ctx, r.id, r.customer_ref, lang)


# --- signed-in customer ------------------------------------------------------------------------


async def _as_me(session: AsyncSession, ctx: service.RequestsContext, user_id: UUID) -> str:
    phone = await identity.phone_of(session, user_id)
    if phone:  # merge anything asked as a guest with this number
        await service.claim_guest_requests(session, ctx, user_id=user_id, phone=phone)
        await quotes.claim_guest_quotes(
            session, quotes.QuotesContext(ctx.settings, ctx), user_id=user_id, phone=phone
        )
        await conversations.claim_guest_threads(
            session, guest_ref=service.guest_ref(ctx, phone), user_ref=service.user_ref(user_id)
        )
        await devices.claim_guest_devices(
            session,
            guest_ref=service.guest_ref(ctx, phone),
            user_ref=service.user_ref(user_id),
            user_id=user_id,
        )
    ref = service.user_ref(user_id)
    await set_customer_ref(session, ref)
    return ref


@router.get("/me/requests", response_model=RequestPage, summary="My requests")
async def my_requests(
    session: DbSession,
    ctx: Ctx,
    principal: CurrentPrincipal,
    cursor: str | None = None,
    limit: Limit = 20,
    lang: LangQ = "rw",
) -> RequestPage:
    ref = await _as_me(session, ctx, principal.user_id)
    rows = await service.my_requests(
        session, customer_ref=ref, before=_before(cursor), limit=limit + 1
    )
    return RequestPage(
        items=[RequestSummaryOut(**await _summary(session, r, lang)) for r in rows[:limit]],
        next_cursor=encode_cursor({"id": str(rows[limit - 1].id)}) if len(rows) > limit else None,
    )


@router.get("/me/requests/{request_id}", response_model=RequestOut)
async def my_request(
    request_id: UUID,
    session: DbSession,
    ctx: Ctx,
    business_ctx: BusinessCtx,
    principal: CurrentPrincipal,
    lang: LangQ = "rw",
) -> RequestOut:
    ref = await _as_me(session, ctx, principal.user_id)
    return await _full(session, ctx, business_ctx, request_id, ref, lang)


@router.post("/me/requests/{request_id}/cancel", response_model=RequestOut)
async def cancel_my_request(
    request_id: UUID,
    session: DbSession,
    ctx: Ctx,
    business_ctx: BusinessCtx,
    principal: CurrentPrincipal,
    lang: LangQ = "rw",
) -> RequestOut:
    ref = await _as_me(session, ctx, principal.user_id)
    r = await service.my_request(session, customer_ref=ref, request_id=request_id)
    await service.cancel(session, r)
    return await _full(session, ctx, business_ctx, request_id, ref, lang)


# --- shop inbox ----------------------------------------------------------------------------------


async def _shop_summary(
    session: AsyncSession, recipient: object, r: object, lang: str
) -> dict[str, object]:
    category, district = await _names(session, r.category_id, r.district_id, lang)  # type: ignore[attr-defined]
    return {
        "id": r.id,  # type: ignore[attr-defined]
        "request_status": r.status,  # type: ignore[attr-defined]
        "my_status": recipient.status,  # type: ignore[attr-defined]
        "category_name": category,
        "fault_code": r.fault_code,  # type: ignore[attr-defined]
        "district_name": district,
        "urgency": r.urgency,  # type: ignore[attr-defined]
        "description": r.description,  # type: ignore[attr-defined]
        "photo_count": len(r.photo_media_ids),  # type: ignore[attr-defined]
        "distance_m": recipient.distance_m,  # type: ignore[attr-defined]
        "created_at": r.created_at,  # type: ignore[attr-defined]
    }


@router.get(
    "/businesses/{business_id}/requests",
    response_model=ShopRequestPage,
    summary="Requests sent to this shop",
)
async def shop_inbox(
    p: Members,
    session: DbSession,
    status: Annotated[
        str | None, Query(pattern="^(notified|viewed|interested|declined|selected)$")
    ] = None,
    cursor: str | None = None,
    limit: Limit = 20,
    lang: LangQ = "rw",
) -> ShopRequestPage:
    rows = await service.shop_inbox(
        session,
        business_id=p.business_id,
        status=status,
        before=_before(cursor),
        limit=limit + 1,
    )
    return ShopRequestPage(
        items=[
            ShopRequestSummaryOut(**await _shop_summary(session, rec, r, lang))
            for rec, r in rows[:limit]
        ],
        next_cursor=encode_cursor({"id": str(rows[limit - 1][0].id)})
        if len(rows) > limit
        else None,
        accepting=await service.accepting(session, business_id=p.business_id),
    )


async def _shop_full(
    session: AsyncSession,
    ctx: service.RequestsContext,
    recipient: object,
    r: object,
    lang: str,
) -> ShopRequestOut:
    return ShopRequestOut(
        **await _shop_summary(session, recipient, r, lang),
        photos=await _photos(session, ctx, r.photo_media_ids),  # type: ignore[attr-defined]
        share_phone=r.share_phone,  # type: ignore[attr-defined]
        customer_phone=service.phone_visible_to_shop(recipient, r),  # type: ignore[arg-type]
        decline_reason=recipient.decline_reason,  # type: ignore[attr-defined]
    )


@router.get("/businesses/{business_id}/requests/{request_id}", response_model=ShopRequestOut)
async def shop_request(
    request_id: UUID, p: Members, session: DbSession, ctx: Ctx, lang: LangQ = "rw"
) -> ShopRequestOut:
    recipient, r = await service.shop_request(
        session, business_id=p.business_id, request_id=request_id, now=utcnow()
    )
    return await _shop_full(session, ctx, recipient, r, lang)


@router.post(
    "/businesses/{business_id}/requests/{request_id}/respond",
    response_model=ShopRequestOut,
    summary="Say you can help, or decline",
)
async def respond(
    request_id: UUID,
    body: RespondIn,
    p: Members,
    session: DbSession,
    ctx: Ctx,
    lang: LangQ = "rw",
) -> ShopRequestOut:
    recipient, r = await service.respond(
        session,
        business_id=p.business_id,
        request_id=request_id,
        interested=body.action == "interested",
        reason=body.reason,
        now=utcnow(),
    )
    return await _shop_full(session, ctx, recipient, r, lang)


@router.put("/businesses/{business_id}/request-settings", response_model=RequestSettingsIn)
async def request_settings(
    body: RequestSettingsIn, p: Managers, session: DbSession
) -> RequestSettingsIn:
    await service.set_accepting(session, business_id=p.business_id, value=body.accepting)
    return body
