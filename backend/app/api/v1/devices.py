"""Device Passport API (Sprint 7): a composition router over devices, tickets, requests, shops and
the catalogue. The modules own the rules; this file maps callers to calls and rows to JSON."""

from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    BusinessPrincipal,
    CurrentPrincipal,
    StaffPrincipal,
    require_membership,
    require_permission,
)
from app.api.v1.quotes import _before, _who
from app.core.clock import utcnow
from app.core.errors import AppError, NotFound
from app.core.idempotency import begin_idempotent
from app.core.pagination import encode_cursor
from app.db.rls import set_customer_ref, set_rls_context, system_context
from app.db.session import DbSession
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.devices import service
from app.modules.devices.schemas import (
    AcceptTransferIn,
    BusinessSharedOut,
    ChainOut,
    CorrectionIn,
    DeviceModelOut,
    DeviceOut,
    DevicePage,
    DeviceSummaryOut,
    DisposeIn,
    EventDetails,
    HealthIn,
    IntegrityOut,
    LinkedDeviceOut,
    LinkRepairIn,
    NoteIn,
    NoteOut,
    PassportEventOut,
    PassportKeysOut,
    PublicPassportOut,
    ReceiptOut,
    ReceiptStatusOut,
    ReceiptTarget,
    ReceiptUploadIn,
    ReceiptUploadOut,
    RegisterDeviceIn,
    ShareCreatedOut,
    SharedPassportOut,
    ShareIn,
    ShareOut,
    ShopDeviceOut,
    ShopEventIn,
    ShopMention,
    TicketDeviceOut,
    TransferOut,
    UpdateDeviceIn,
)
from app.modules.devices.service import pure
from app.modules.media import service as media
from app.modules.quotes import service as quotes
from app.modules.requests import service as requests
from app.modules.tickets import service as tickets
from app.workers import passport_bridge

router = APIRouter(tags=["devices"])
Limit = Annotated[int, Query(ge=1, le=50)]
LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$")]
GuestHeader = Annotated[str | None, Header(alias="X-Guest-Token")]
IdemKey = Annotated[str | None, Header(alias="Idempotency-Key")]
Members = Annotated[BusinessPrincipal, Depends(require_membership())]
StatsReader = Annotated[StaffPrincipal, Depends(require_permission("stats.read"))]
Moderators = Annotated[StaffPrincipal, Depends(require_permission("business.moderate"))]


def _ctx(request: Request) -> service.DevicesContext:
    ctx: service.DevicesContext = request.app.state.devices
    return ctx


Ctx = Annotated[service.DevicesContext, Depends(_ctx)]


def _quotes_ctx(request: Request) -> quotes.QuotesContext:
    ctx: quotes.QuotesContext = request.app.state.quotes
    return ctx


QuotesCtx = Annotated[quotes.QuotesContext, Depends(_quotes_ctx)]


async def _me(session: AsyncSession, quotes_ctx: QuotesCtx, principal: Any) -> str:
    """The signed-in customer's reference, after merging anything made as a guest."""
    return await _who(session, quotes_ctx, principal, None)


# --- mapping ------------------------------------------------------------------------------------


async def _category_names(session: AsyncSession, ids: list[UUID], lang: str) -> dict[UUID, str]:
    return {
        c.id: catalog.category_name(c, lang)
        for c in await catalog.get_categories(session, list(set(ids)))
    }


async def _shop(session: AsyncSession, business_id: UUID) -> ShopMention:
    async with system_context(session):
        b = await businesses.get_business(session, business_id)
    return ShopMention(
        name=b.name, slug=b.slug, verified=pure.shop_is_verified(b.verification_tier)
    )


async def _events(
    session: AsyncSession, events: list[Any], *, viewer_business: UUID | None = None
) -> list[PassportEventOut]:
    """Newest first. Ids in payloads (jobs, categories) are not part of the answer."""
    shops = {
        i: await _shop(session, i)
        for i in {e.recorded_by_id for e in events if e.recorded_by_type == "business"}
    }
    corrected = {e.payload.get("corrects") for e in events if e.type == "correction"}
    fields = set(EventDetails.model_fields)
    return [
        PassportEventOut(
            id=e.id,
            seq=e.seq,
            type=e.type,
            truth_label=e.truth_label,
            occurred_at=e.occurred_at,
            recorded_by=e.recorded_by_type,
            shop=shops.get(e.recorded_by_id) if e.recorded_by_type == "business" else None,
            details=EventDetails(**{k: v for k, v in e.payload.items() if k in fields}),
            corrected=str(e.id) in corrected,
            hash=e.hash.hex(),
            signature=e.signature.hex(),
            key_id=e.key_id,
            own=viewer_business is not None and e.recorded_by_id == viewer_business,
        )
        for e in reversed(events)
    ]


def _chain(check: Any) -> ChainOut:
    return ChainOut(verified=check.ok, events=check.events, problem=check.problem)


def _summary(
    ctx: service.DevicesContext, device: Any, ownership: Any, category: str
) -> DeviceSummaryOut:
    imei, serial = service.identifiers_last4(ctx, device)
    return DeviceSummaryOut(
        id=device.id,
        public_code=device.public_code,
        category_id=device.category_id,
        category=category,
        brand=device.brand,
        model_name=device.model_name,
        nickname=ownership.nickname if ownership else None,
        status=device.status,
        provisional=device.provisional,
        imei_last4=imei,
        serial_last4=serial,
    )


def _public_url(ctx: service.DevicesContext, code: str) -> str:
    return f"{ctx.settings.web_public_url.rstrip('/')}/p/{code}"


async def _detail(
    session: AsyncSession,
    ctx: service.DevicesContext,
    owner_ref: str,
    device_id: UUID,
    lang: str,
) -> DeviceOut:
    device, ownership = await service.get_mine(session, owner_ref, device_id)
    names = await _category_names(session, [device.category_id], lang)
    events, check = await service.chain_of(session, ctx, device)
    receipt = None
    if ownership.receipt_media_id:
        for asset in await media.private_assets(session, ctx.media, [ownership.receipt_media_id]):
            variants: Any = asset["variants"]
            best = variants.get("w1600") or variants.get("w480")
            receipt = ReceiptOut(url=best["url"]) if best else None
    transfer = await service.pending_transfer(session, owner_ref, device.id, now=utcnow())
    return DeviceOut(
        **_summary(ctx, device, ownership, names.get(device.category_id, "")).model_dump(),
        model_id=device.model_id,
        public_history=device.public_history,
        public_url=_public_url(ctx, device.public_code),
        acquired_on=ownership.acquired_on,
        acquired_from=ownership.acquired_from,
        price_amount=ownership.price_amount,
        currency=ownership.currency,
        receipt=receipt,
        events=await _events(session, events),
        notes=[
            NoteOut(id=n.id, body=n.body, created_at=n.created_at)
            for n in await service.notes_of(session, ownership.id)
        ],
        chain=_chain(check),
        transfer_expires_at=transfer.expires_at if transfer else None,
    )


# --- reference ----------------------------------------------------------------------------------


@router.get("/device-models", response_model=list[DeviceModelOut])
async def device_models(
    session: DbSession,
    category_id: UUID | None = None,
    q: Annotated[str | None, Query(max_length=40)] = None,
) -> list[DeviceModelOut]:
    rows = await service.search_models(session, category_id=category_id, q=q)
    return [
        DeviceModelOut(id=m.id, category_id=m.category_id, brand=m.brand, name=m.name) for m in rows
    ]


# --- receipt photos -----------------------------------------------------------------------------


@router.post("/me/devices/receipts", response_model=ReceiptUploadOut, status_code=201)
async def start_receipt(
    body: ReceiptUploadIn, session: DbSession, ctx: Ctx, principal: CurrentPrincipal
) -> ReceiptUploadOut:
    created = await media.create_upload(
        session,
        ctx.media,
        user_id=principal.user_id,
        purpose=service.RECEIPT,
        content_type=body.content_type,
        size_bytes=body.size_bytes,
        now=utcnow(),
    )
    return ReceiptUploadOut(
        id=created.asset.id,
        upload=ReceiptTarget(method="PUT", url=created.upload.url, headers=created.upload.headers),
    )


@router.post("/me/devices/receipts/{media_id}/complete", response_model=ReceiptStatusOut)
async def complete_receipt(
    media_id: UUID, session: DbSession, ctx: Ctx, principal: CurrentPrincipal
) -> ReceiptStatusOut:
    asset = await media.complete_upload(
        session,
        ctx.media,
        asset_id=media_id,
        user_id=principal.user_id,
        receipt=True,
        now=utcnow(),
    )
    return ReceiptStatusOut(id=asset.id, status=asset.status)


# --- owner --------------------------------------------------------------------------------------


@router.get("/me/devices", response_model=DevicePage)
async def my_devices(
    session: DbSession,
    ctx: Ctx,
    quotes_ctx: QuotesCtx,
    principal: CurrentPrincipal,
    cursor: str | None = None,
    limit: Limit = 20,
    lang: LangQ = "rw",
) -> DevicePage:
    ref = await _me(session, quotes_ctx, principal)
    rows = await service.mine(session, ref, before=_before(cursor), limit=limit + 1)
    page = rows[:limit]
    names = await _category_names(session, [d.category_id for d, _ in page], lang)
    return DevicePage(
        items=[_summary(ctx, d, o, names.get(d.category_id, "")) for d, o in page],
        next_cursor=encode_cursor({"id": str(page[-1][0].id)}) if len(rows) > limit else None,
    )


@router.post("/me/devices", response_model=DeviceOut, status_code=201)
async def register_device(
    body: RegisterDeviceIn,
    session: DbSession,
    ctx: Ctx,
    quotes_ctx: QuotesCtx,
    principal: CurrentPrincipal,
    idempotency_key: IdemKey = None,
    lang: LangQ = "rw",
) -> JSONResponse:
    ref = await _me(session, quotes_ctx, principal)
    handle = await begin_idempotent(
        session,
        key=idempotency_key,
        principal=ref[:80],
        # Hashed, never stored: the body holds an IMEI.
        fingerprint=f"POST /me/devices|{body.model_dump_json()}",
    )
    if handle.replay is not None:
        found = await _detail(session, ctx, ref, UUID(handle.replay.body["id"]), lang)
        return JSONResponse(found.model_dump(mode="json"), status_code=handle.replay.status_code)
    category = (await catalog.require_active(session, [body.category_id]))[0]
    if category.kind != "device":
        raise AppError("device.category_invalid", status=422, title="Not a kind of device")
    data = body.model_dump(exclude={"category_id"})
    device = await service.register(
        session,
        ctx,
        owner_ref=ref,
        user_id=principal.user_id,
        category_id=category.id,
        data=data,
        now=utcnow(),
    )
    await handle.complete(201, {"id": str(device.id)})
    out = await _detail(session, ctx, ref, device.id, lang)
    return JSONResponse(out.model_dump(mode="json"), status_code=201)


@router.post("/me/devices/transfers/accept", response_model=DeviceOut)
async def accept_transfer(
    body: AcceptTransferIn,
    session: DbSession,
    ctx: Ctx,
    quotes_ctx: QuotesCtx,
    principal: CurrentPrincipal,
    lang: LangQ = "rw",
) -> DeviceOut:
    ref = await _me(session, quotes_ctx, principal)
    device = await service.accept_transfer(
        session, ctx, owner_ref=ref, user_id=principal.user_id, code=body.code, now=utcnow()
    )
    return await _detail(session, ctx, ref, device.id, lang)


@router.get("/me/devices/{device_id}", response_model=DeviceOut)
async def my_device(
    device_id: UUID,
    session: DbSession,
    ctx: Ctx,
    quotes_ctx: QuotesCtx,
    principal: CurrentPrincipal,
    lang: LangQ = "rw",
) -> DeviceOut:
    ref = await _me(session, quotes_ctx, principal)
    return await _detail(session, ctx, ref, device_id, lang)


@router.patch("/me/devices/{device_id}", response_model=DeviceOut)
async def update_device(
    device_id: UUID,
    body: UpdateDeviceIn,
    session: DbSession,
    ctx: Ctx,
    quotes_ctx: QuotesCtx,
    principal: CurrentPrincipal,
    lang: LangQ = "rw",
) -> DeviceOut:
    ref = await _me(session, quotes_ctx, principal)
    await service.update(
        session,
        ctx,
        owner_ref=ref,
        user_id=principal.user_id,
        device_id=device_id,
        changes=body.model_dump(exclude_unset=True),
        now=utcnow(),
    )
    return await _detail(session, ctx, ref, device_id, lang)


@router.post("/me/devices/{device_id}/health", response_model=DeviceOut, status_code=201)
async def add_health(
    device_id: UUID,
    body: HealthIn,
    session: DbSession,
    ctx: Ctx,
    quotes_ctx: QuotesCtx,
    principal: CurrentPrincipal,
    lang: LangQ = "rw",
) -> DeviceOut:
    ref = await _me(session, quotes_ctx, principal)
    await service.record_health(
        session,
        ctx,
        owner_ref=ref,
        user_id=principal.user_id,
        device_id=device_id,
        health=body.model_dump(),
        now=utcnow(),
    )
    return await _detail(session, ctx, ref, device_id, lang)


@router.post("/me/devices/{device_id}/dispose", response_model=DeviceOut)
async def dispose_device(
    device_id: UUID,
    body: DisposeIn,
    session: DbSession,
    ctx: Ctx,
    quotes_ctx: QuotesCtx,
    principal: CurrentPrincipal,
    lang: LangQ = "rw",
) -> DeviceOut:
    ref = await _me(session, quotes_ctx, principal)
    await service.dispose(
        session,
        ctx,
        owner_ref=ref,
        user_id=principal.user_id,
        device_id=device_id,
        reason=body.reason,
        now=utcnow(),
    )
    return await _detail(session, ctx, ref, device_id, lang)


@router.post("/me/devices/{device_id}/notes", response_model=NoteOut, status_code=201)
async def add_note(
    device_id: UUID,
    body: NoteIn,
    session: DbSession,
    quotes_ctx: QuotesCtx,
    principal: CurrentPrincipal,
) -> NoteOut:
    ref = await _me(session, quotes_ctx, principal)
    n = await service.add_note(
        session, owner_ref=ref, device_id=device_id, body=body.body, now=utcnow()
    )
    return NoteOut(id=n.id, body=n.body, created_at=n.created_at)


@router.delete("/me/devices/{device_id}/notes/{note_id}", status_code=204)
async def delete_note(
    device_id: UUID,
    note_id: UUID,
    session: DbSession,
    quotes_ctx: QuotesCtx,
    principal: CurrentPrincipal,
) -> Response:
    ref = await _me(session, quotes_ctx, principal)
    await service.delete_note(session, owner_ref=ref, device_id=device_id, note_id=note_id)
    return Response(status_code=204)


# --- sharing ------------------------------------------------------------------------------------


def _scope(stored: list[str]) -> list[Any]:
    """The parts of the Passport a grant opens. The value choice is reported on its own."""
    return [s for s in stored if s != "value"]


async def _share_out(session: AsyncSession, g: Any, now: datetime) -> ShareOut:
    return ShareOut(
        id=g.id,
        grantee_type=g.grantee_type,
        shop=await _shop(session, g.grantee_id) if g.grantee_id else None,
        scope=_scope(g.scope),
        value_included="value" in g.scope,
        created_at=g.created_at,
        expires_at=g.expires_at,
        revoked_at=g.revoked_at,
        active=service.grant_active(g, now),
        last_viewed_at=g.last_viewed_at,
    )


@router.get("/me/devices/{device_id}/share-grants", response_model=list[ShareOut])
async def list_shares(
    device_id: UUID, session: DbSession, quotes_ctx: QuotesCtx, principal: CurrentPrincipal
) -> list[ShareOut]:
    ref = await _me(session, quotes_ctx, principal)
    now = utcnow()
    return [
        await _share_out(session, g, now) for g in await service.grants_of(session, ref, device_id)
    ]


@router.post(
    "/me/devices/{device_id}/share-grants", response_model=ShareCreatedOut, status_code=201
)
async def create_share(
    device_id: UUID,
    body: ShareIn,
    session: DbSession,
    ctx: Ctx,
    quotes_ctx: QuotesCtx,
    principal: CurrentPrincipal,
) -> ShareCreatedOut:
    ref = await _me(session, quotes_ctx, principal)
    business_id = None
    if body.business_slug:
        business_id = (await businesses.resolve_public(session, body.business_slug.lower())).id
    now = utcnow()
    grant, token = await service.create_grant(
        session,
        ctx,
        owner_ref=ref,
        device_id=device_id,
        scope=[*body.scope, *(["value"] if body.include_value else [])],
        days=body.days,
        business_id=business_id,
        now=now,
    )
    out = await _share_out(session, grant, now)
    url = f"{ctx.settings.web_public_url.rstrip('/')}/s/{token}" if token else None
    return ShareCreatedOut(**out.model_dump(), url=url)


@router.delete("/me/devices/{device_id}/share-grants/{grant_id}", status_code=204)
async def revoke_share(
    device_id: UUID,
    grant_id: UUID,
    session: DbSession,
    quotes_ctx: QuotesCtx,
    principal: CurrentPrincipal,
) -> Response:
    ref = await _me(session, quotes_ctx, principal)
    await service.revoke_grant(
        session, owner_ref=ref, device_id=device_id, grant_id=grant_id, now=utcnow()
    )
    return Response(status_code=204)


# --- transfer -----------------------------------------------------------------------------------


@router.post("/me/devices/{device_id}/transfer", response_model=TransferOut, status_code=201)
async def start_transfer(
    device_id: UUID,
    session: DbSession,
    ctx: Ctx,
    quotes_ctx: QuotesCtx,
    principal: CurrentPrincipal,
) -> TransferOut:
    ref = await _me(session, quotes_ctx, principal)
    transfer, code = await service.start_transfer(
        session, ctx, owner_ref=ref, device_id=device_id, now=utcnow()
    )
    return TransferOut(code=code, expires_at=transfer.expires_at)


@router.delete("/me/devices/{device_id}/transfer", status_code=204)
async def cancel_transfer(
    device_id: UUID, session: DbSession, quotes_ctx: QuotesCtx, principal: CurrentPrincipal
) -> Response:
    ref = await _me(session, quotes_ctx, principal)
    await service.cancel_transfer(session, owner_ref=ref, device_id=device_id, now=utcnow())
    return Response(status_code=204)


# --- which device a request is about ------------------------------------------------------------


async def _linked_out(
    session: AsyncSession, ctx: service.DevicesContext, ref: str, request_id: UUID, lang: str
) -> LinkedDeviceOut:
    link = await service.linked(session, request_id)
    if link is None:
        return LinkedDeviceOut(device=None, recorded=False)
    try:
        device, ownership = await service.get_mine(session, ref, link.device_id)
    except NotFound:  # handed on since
        return LinkedDeviceOut(device=None, recorded=link.recorded_ticket_id is not None)
    names = await _category_names(session, [device.category_id], lang)
    return LinkedDeviceOut(
        device=_summary(ctx, device, ownership, names.get(device.category_id, "")),
        recorded=link.recorded_ticket_id is not None,
    )


@router.get("/me/requests/{request_id}/device", response_model=LinkedDeviceOut)
async def request_device(
    request_id: UUID,
    session: DbSession,
    ctx: Ctx,
    quotes_ctx: QuotesCtx,
    principal: CurrentPrincipal,
    lang: LangQ = "rw",
) -> LinkedDeviceOut:
    ref = await _me(session, quotes_ctx, principal)
    await requests.my_request(session, customer_ref=ref, request_id=request_id)
    return await _linked_out(session, ctx, ref, request_id, lang)


@router.put("/me/requests/{request_id}/device", response_model=LinkedDeviceOut)
async def set_request_device(
    request_id: UUID,
    body: LinkRepairIn,
    session: DbSession,
    ctx: Ctx,
    quotes_ctx: QuotesCtx,
    principal: CurrentPrincipal,
    lang: LangQ = "rw",
) -> LinkedDeviceOut:
    ref = await _me(session, quotes_ctx, principal)
    found = await requests.my_request(session, customer_ref=ref, request_id=request_id)
    await service.link_request(
        session,
        ctx,
        owner_ref=ref,
        device_id=body.device_id,
        request_id=found.id,
        category_id=found.category_id,
        now=utcnow(),
    )
    ticket = await tickets.find_for_request(session, ref, found.id)
    if ticket is not None:  # already collected: write it now rather than wait for the worker
        await passport_bridge.record_collected(session, ctx, ticket)
        await set_customer_ref(session, ref)
    return await _linked_out(session, ctx, ref, found.id, lang)


# --- public -------------------------------------------------------------------------------------


def _month(value: datetime) -> str:
    return pure.month_of(value.date())


@router.get("/public/p/{code}", response_model=PublicPassportOut)
async def public_passport(
    code: str, session: DbSession, ctx: Ctx, lang: LangQ = "rw"
) -> PublicPassportOut:
    device, _ = await service.public_by_code(session, code)
    names = await _category_names(session, [device.category_id], lang)
    events, check = await service.chain_of(session, ctx, device)
    registered = events[0].recorded_at if events else device.created_at
    shown: list[PassportEventOut] = []
    if device.public_history:
        # The public sees the service history, never the owner's answers or notes.
        visible = [e for e in events if e.type not in ("assessed",)]
        shown = await _events(session, visible)
    return PublicPassportOut(
        public_code=device.public_code,
        category=names.get(device.category_id, ""),
        brand=device.brand,
        model_name=device.model_name,
        status=device.status,
        registered_month=_month(registered),
        history_hidden=not device.public_history,
        events=shown,
        chain=_chain(check),
    )


@router.get("/public/shared/{token}", response_model=SharedPassportOut)
async def shared_passport(
    token: str, session: DbSession, ctx: Ctx, lang: LangQ = "rw"
) -> SharedPassportOut:
    device, ownership, grant = await service.open_link(session, token, now=utcnow())
    names = await _category_names(session, [device.category_id], lang)
    events, check = await service.chain_of(session, ctx, device)
    imei, serial = (
        service.identifiers_last4(ctx, device) if "identity" in grant.scope else (None, None)
    )
    kinds: set[str] = set()
    if "health" in grant.scope:
        kinds.add("assessed")
    if "history" in grant.scope:
        kinds |= {e.type for e in events} - {"assessed"}
    acquired = ownership.acquired_on if ownership and "identity" in grant.scope else None
    return SharedPassportOut(
        public_code=device.public_code,
        category=names.get(device.category_id, ""),
        brand=device.brand,
        model_name=device.model_name,
        status=device.status,
        scope=_scope(grant.scope),
        value_included="value" in grant.scope,
        expires_at=grant.expires_at,
        imei_last4=imei,
        serial_last4=serial,
        acquired_month=pure.month_of(acquired) if acquired else None,
        events=await _events(session, [e for e in events if e.type in kinds]),
        chain=_chain(check),
    )


@router.get("/public/passport-keys", response_model=PassportKeysOut)
async def passport_keys(ctx: Ctx) -> PassportKeysOut:
    return PassportKeysOut(keys=ctx.signer.public_keys())


# --- shops --------------------------------------------------------------------------------------


async def _access(session: AsyncSession, business_id: UUID, device_id: UUID) -> service.ShopAccess:
    request_ids = await service.requests_about(session, device_id)
    await set_rls_context(session, business_id=business_id)
    has_job = await tickets.shop_has_job(session, business_id, request_ids)
    return await service.shop_access(
        session, business_id=business_id, device_id=device_id, has_job=has_job, now=utcnow()
    )


async def _shop_view(
    session: AsyncSession,
    ctx: service.DevicesContext,
    access: service.ShopAccess,
    business_id: UUID,
    lang: str,
) -> ShopDeviceOut:
    device = access.device
    names = await _category_names(session, [device.category_id], lang)
    events, check = await service.chain_of(session, ctx, device)
    imei, _ = service.identifiers_last4(ctx, device)
    return ShopDeviceOut(
        id=device.id,
        public_code=device.public_code,
        category=names.get(device.category_id, ""),
        brand=device.brand,
        model_name=device.model_name,
        imei_last4=imei,
        events=await _events(
            session, [e for e in events if e.type != "assessed"], viewer_business=business_id
        ),
        chain=_chain(check),
        can_record=access.can_record,
    )


@router.get("/businesses/{business_id}/tickets/{ticket_id}/device", response_model=TicketDeviceOut)
async def ticket_device(ticket_id: UUID, p: Members, session: DbSession) -> TicketDeviceOut:
    ticket = await tickets.shop_ticket(session, p.business_id, ticket_id)
    link = await service.linked(session, ticket.request_id)
    return TicketDeviceOut(device_id=link.device_id if link else None)


@router.get("/businesses/{business_id}/shared-devices", response_model=list[BusinessSharedOut])
async def shared_devices(
    p: Members, session: DbSession, ctx: Ctx, lang: LangQ = "rw"
) -> list[BusinessSharedOut]:
    rows = await service.shared_with_business(session, p.business_id, now=utcnow())
    names = await _category_names(session, [d.category_id for d, _ in rows], lang)
    out = []
    for device, grant in rows:
        summary = _summary(ctx, device, None, names.get(device.category_id, ""))
        if "identity" not in grant.scope:
            summary = summary.model_copy(update={"imei_last4": None, "serial_last4": None})
        out.append(
            BusinessSharedOut(
                device=summary, scope=_scope(grant.scope), expires_at=grant.expires_at
            )
        )
    return out


@router.get("/businesses/{business_id}/devices/{device_id}", response_model=ShopDeviceOut)
async def shop_device(
    device_id: UUID, p: Members, session: DbSession, ctx: Ctx, lang: LangQ = "rw"
) -> ShopDeviceOut:
    access = await _access(session, p.business_id, device_id)
    return await _shop_view(session, ctx, access, p.business_id, lang)


@router.post(
    "/businesses/{business_id}/devices/{device_id}/events",
    response_model=ShopDeviceOut,
    status_code=201,
)
async def shop_record(
    device_id: UUID,
    body: ShopEventIn,
    p: Members,
    session: DbSession,
    ctx: Ctx,
    idempotency_key: IdemKey = None,
    lang: LangQ = "rw",
) -> JSONResponse:
    access = await _access(session, p.business_id, device_id)
    handle = await begin_idempotent(
        session,
        key=idempotency_key,
        principal=f"b:{p.business_id}",
        fingerprint=f"POST events|{device_id}|{body.model_dump_json()}",
    )
    if handle.replay is None:
        async with system_context(session):
            shop = await businesses.get_business(session, p.business_id)
        await service.record_shop_event(
            session,
            ctx,
            access=access,
            business_id=p.business_id,
            shop_tier=shop.verification_tier,
            type=body.type,
            component=body.component,
            part_grade=body.part_grade,
            outcome=body.outcome,
            now=utcnow(),
        )
        await handle.complete(201, {})
    out = await _shop_view(session, ctx, access, p.business_id, lang)
    return JSONResponse(out.model_dump(mode="json"), status_code=201)


@router.post(
    "/businesses/{business_id}/devices/{device_id}/events/{event_id}/correction",
    response_model=ShopDeviceOut,
    status_code=201,
)
async def shop_correct(
    device_id: UUID,
    event_id: UUID,
    body: CorrectionIn,
    p: Members,
    session: DbSession,
    ctx: Ctx,
    lang: LangQ = "rw",
) -> JSONResponse:
    access = await _access(session, p.business_id, device_id)
    await service.correct_shop_event(
        session,
        ctx,
        device_id=device_id,
        business_id=p.business_id,
        event_id=event_id,
        reason=body.reason,
        now=utcnow(),
    )
    out = await _shop_view(session, ctx, access, p.business_id, lang)
    return JSONResponse(out.model_dump(mode="json"), status_code=201)


# --- staff --------------------------------------------------------------------------------------


@router.get("/admin/passport/integrity", response_model=IntegrityOut)
async def integrity(_: StatsReader, session: DbSession) -> IntegrityOut:
    return IntegrityOut(**await service.integrity(session))


@router.post("/admin/passport/integrity", response_model=IntegrityOut)
async def run_integrity(_: Moderators, session: DbSession, ctx: Ctx) -> IntegrityOut:
    await service.verify_all(session, ctx, now=utcnow())
    return IntegrityOut(**await service.integrity(session))
