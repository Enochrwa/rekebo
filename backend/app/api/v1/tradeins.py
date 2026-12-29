"""Second-Life II (S20, ADR-0039): trade-in and upgrade offers, the Device Value Tracker and the
resale view of a shared Passport. A composition router; no shop is ever given a name or number of
the person asking, and no money moves through Rekebo."""

from datetime import date, datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    BusinessCtx,
    BusinessPrincipal,
    CurrentPrincipal,
    require_membership,
)
from app.core.clock import utcnow
from app.core.errors import AppError, NotFound
from app.core.idempotency import begin_idempotent
from app.core.truth import TruthLabel
from app.db.rls import system_context
from app.db.session import DbSession
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.devices import service as devices
from app.modules.geo import service as geo
from app.modules.marketplace import service as marketplace
from app.modules.requests import service as requests
from app.workers import tradein as flows

tradein = marketplace.tradein
router = APIRouter(tags=["trade-in"])

Grade = Literal["a", "b", "c", "d"]
LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$")]
IdemKey = Annotated[str, Header(alias="Idempotency-Key")]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
Amount = Annotated[int, Field(ge=1, le=tradein.MAX_AMOUNT)]
Status = Literal["open", "accepted", "completed", "cancelled", "expired"]
OfferStatus = Literal["offered", "accepted", "declined", "withdrawn"]

Managers = Annotated[BusinessPrincipal, Depends(require_membership("owner", "manager"))]
Sellers = Annotated[
    BusinessPrincipal, Depends(require_membership("owner", "manager", "technician"))
]


def _devices_ctx(request: Request) -> devices.DevicesContext:
    ctx: devices.DevicesContext = request.app.state.devices
    return ctx


DevicesCtx = Annotated[devices.DevicesContext, Depends(_devices_ctx)]


# --- shapes ---------------------------------------------------------------------------------


class TradeInChecks(BaseModel):
    powers_on: bool
    screen: Literal["flawless", "light_marks", "scratched", "cracked", "none"]
    body: Literal["flawless", "light_marks", "worn", "damaged"]
    battery: Literal["good", "fair", "weak", "unknown", "none"]
    functions: Literal["all_work", "minor_fault", "major_fault"]


class TradeInIn(BaseModel):
    device_id: UUID
    district_id: UUID
    checks: TradeInChecks
    note: Note = ""
    target_listing_id: UUID | None = None


class UpgradeTargetOut(BaseModel):
    listing_id: UUID
    title: str
    price: int
    currency: str
    available: bool


class TradeInShopCardOut(BaseModel):
    business_id: UUID
    slug: str
    name: str
    verification_tier: str
    area_name: str | None
    contact_phone: str | None
    whatsapp_phone: str | None


class TradeInOfferOut(BaseModel):
    id: UUID
    shop: TradeInShopCardOut | None
    amount: int
    currency: str
    note: str
    status: OfferStatus
    revised_amount: int | None
    revision_note: str
    # Upgrading with this shop: the price of the chosen device less the offer, never below zero.
    you_pay: int | None


class TradeInDeviceOut(BaseModel):
    category_name: str
    model_name: str | None
    device_model_id: UUID | None
    grade: Grade
    truth_label: TruthLabel
    checks: TradeInChecks


class TradeInOut(BaseModel):
    id: UUID
    status: Status
    device_id: UUID | None
    device: TradeInDeviceOut
    district_id: UUID
    district_name: str | None
    note: str
    target: UpgradeTargetOut | None
    offers: list[TradeInOfferOut]
    created_at: datetime
    expires_at: datetime
    completed_at: datetime | None


class TradeInPage(BaseModel):
    items: list[TradeInOut]
    next_cursor: str | None = None


class MyOfferOut(BaseModel):
    amount: int
    currency: str
    note: str
    status: OfferStatus
    revised_amount: int | None


class ShopTradeInOut(BaseModel):
    id: UUID
    status: Status
    device: TradeInDeviceOut
    district_name: str | None
    note: str
    target: UpgradeTargetOut | None
    my_offer: MyOfferOut | None
    offer_count: int
    created_at: datetime
    expires_at: datetime
    # Set once this member of staff holds the device, so it can be listed for resale.
    received_device_id: UUID | None


class ShopTradeInPage(BaseModel):
    items: list[ShopTradeInOut]
    next_cursor: str | None = None
    can_offer: bool


class OfferIn(BaseModel):
    amount: Amount
    note: Note = ""


class CompleteIn(BaseModel):
    code: Annotated[str, Field(min_length=6, max_length=20)]


class RevisionIn(BaseModel):
    agree: bool


class TradeInCodeOut(BaseModel):
    code: str
    expires_at: datetime


class ValueRangeOut(BaseModel):
    low: int
    mid: int
    high: int
    confidence: Literal["low", "medium", "high"]
    observations: int
    shops: int
    sales: int
    same_grade: bool


class ValuePointOut(BaseModel):
    on: date
    low: int
    mid: int
    high: int


class DeviceValueOut(BaseModel):
    state: Literal["ok", "not_enough_data", "no_model"]
    truth_label: TruthLabel
    method: str
    as_of: date
    grade: Grade | None
    currency: str = "RWF"
    resale: ValueRangeOut | None
    trade_in: ValueRangeOut | None
    history: list[ValuePointOut]
    minimum_observations: int
    paid: int | None = None


class ResaleViewOut(BaseModel):
    value: DeviceValueOut
    # Entries written by shops that still stand; None when history is not shared.
    shop_records: int | None


# --- mapping --------------------------------------------------------------------------------


async def _names(
    session: AsyncSession, rows: list[Any], lang: str
) -> tuple[dict[UUID, str], dict[UUID, str], dict[UUID, str]]:
    cats = {
        c.id: catalog.category_name(c, lang)
        for c in await catalog.get_categories(session, list({r.category_id for r in rows}))
    }
    model_ids = list({r.device_model_id for r in rows if r.device_model_id})
    models = await devices.models_by_id(session, model_ids) if model_ids else {}
    areas = {}
    for district_id in {r.district_id for r in rows}:
        area = await geo.get_area(session, district_id)
        if area:
            areas[district_id] = geo.area_name(area, lang)
    return cats, {k: f"{m.brand} {m.name}" for k, m in models.items()}, areas


def _device_out(row: Any, cats: dict[UUID, str], models: dict[UUID, str]) -> TradeInDeviceOut:
    return TradeInDeviceOut(
        category_name=cats.get(row.category_id, ""),
        model_name=models.get(row.device_model_id) if row.device_model_id else None,
        device_model_id=row.device_model_id,
        grade=row.grade,
        truth_label="reported",
        checks=TradeInChecks(**row.checks),
    )


async def _target(
    session: AsyncSession, row: Any, now: datetime
) -> tuple[UpgradeTargetOut | None, UUID | None]:
    if row.target_listing_id is None:
        return None, None
    listing = await marketplace.listing_brief(session, row.target_listing_id, now=now)
    if listing is None:
        return None, None
    found, available = listing
    return (
        UpgradeTargetOut(
            listing_id=found.id,
            title=found.title,
            price=found.price,
            currency=found.currency,
            available=available,
        ),
        found.business_id,
    )


async def _owner_outs(
    session: AsyncSession, ctx: businesses.BusinessContext, rows: list[Any], lang: str
) -> list[TradeInOut]:
    now = utcnow()
    offers = await tradein.offers(session, [r.id for r in rows])
    shops = await businesses.public_summaries(
        session, ctx, list({o.business_id for os in offers.values() for o in os}), lang=lang
    )
    cats, models, areas = await _names(session, rows, lang)
    out = []
    for row in rows:
        target, seller = await _target(session, row, now)
        shown = []
        for o in offers.get(row.id, []):
            if o.status == "withdrawn":
                continue
            shop = shops.get(o.business_id)
            you_pay = (
                max(0, target.price - o.amount)
                if target and target.available and seller == o.business_id
                else None
            )
            shown.append(
                TradeInOfferOut(
                    id=o.id,
                    shop=TradeInShopCardOut(
                        business_id=shop["id"],
                        **{
                            k: shop[k]
                            for k in TradeInShopCardOut.model_fields
                            if k != "business_id"
                        },
                    )
                    if shop
                    else None,
                    amount=o.amount,
                    currency=o.currency,
                    note=o.note,
                    status=o.status,
                    revised_amount=o.revised_amount,
                    revision_note=o.revision_note,
                    you_pay=you_pay,
                )
            )
        # Best money first; the chosen offer stays on top.
        shown.sort(key=lambda o: (o.status != "accepted", o.status == "declined", -o.amount))
        out.append(
            TradeInOut(
                id=row.id,
                status=row.status,
                device_id=row.device_id,
                device=_device_out(row, cats, models),
                district_id=row.district_id,
                district_name=areas.get(row.district_id),
                note=row.note,
                target=target,
                offers=shown,
                created_at=row.created_at,
                expires_at=row.expires_at,
                completed_at=row.completed_at,
            )
        )
    return out


async def _owner_out(
    session: AsyncSession,
    ctx: businesses.BusinessContext,
    owner_ref: str,
    trade_in_id: UUID,
    lang: str,
) -> TradeInOut:
    row = await tradein.one_of_mine(session, owner_ref, trade_in_id)
    (out,) = await _owner_outs(session, ctx, [row], lang)
    return out


async def _shop_outs(
    session: AsyncSession, rows: list[Any], business_id: UUID, user_id: UUID, lang: str
) -> list[ShopTradeInOut]:
    now = utcnow()
    offers = await tradein.offers(session, [r.id for r in rows])
    cats, models, areas = await _names(session, rows, lang)
    ids = [r.device_id for r in rows if r.device_id and r.status == "completed"]
    held = await devices.holdings(session, ids, now=now) if ids else {}
    me = requests.user_ref(user_id)
    out = []
    for row in rows:
        all_offers = offers.get(row.id, [])
        own = [o for o in all_offers if o.business_id == business_id and o.status != "withdrawn"]
        mine = own[-1] if own else None
        target, _ = await _target(session, row, now)
        holding = held.get(row.device_id) if row.device_id else None
        won = mine is not None and mine.id == row.accepted_offer_id
        out.append(
            ShopTradeInOut(
                id=row.id,
                status=row.status,
                device=_device_out(row, cats, models),
                district_name=areas.get(row.district_id),
                note=row.note,
                target=target,
                my_offer=MyOfferOut(
                    amount=mine.amount,
                    currency=mine.currency,
                    note=mine.note,
                    status=mine.status,
                    revised_amount=mine.revised_amount,
                )
                if mine
                else None,
                offer_count=sum(o.status != "withdrawn" for o in all_offers),
                created_at=row.created_at,
                expires_at=row.expires_at,
                received_device_id=row.device_id
                if won and holding and holding.owner_ref == me
                else None,
            )
        )
    return out


async def _shop_out(
    session: AsyncSession, business_id: UUID, user_id: UUID, trade_in_id: UUID, lang: str
) -> ShopTradeInOut:
    shop = await flows.shop_of(session, business_id)
    row = await tradein.one_for_shop(session, shop, trade_in_id)
    (out,) = await _shop_outs(session, [row], business_id, user_id, lang)
    return out


async def _verified_shop(session: AsyncSession, business_id: UUID) -> Any:
    shop = await businesses.get_business(session, business_id)
    if shop.status != "active":
        raise AppError("business.not_active", status=409, title="This shop is not active")
    if shop.verification_tier not in flows.OFFERING_TIERS:
        raise AppError(
            "tradein.verification_required", status=403, title="Only verified shops can offer"
        )
    return await flows.shop_of(session, business_id)


# --- the owner ------------------------------------------------------------------------------


@router.get("/me/devices/{device_id}/value", response_model=DeviceValueOut)
async def device_value(
    device_id: UUID,
    principal: CurrentPrincipal,
    session: DbSession,
    grade: Grade | None = None,
) -> DeviceValueOut:
    me = requests.user_ref(principal.user_id)
    async with system_context(session):
        device, ownership = await devices.get_mine(session, me, device_id)
    value = await flows.device_value(
        session, model_id=device.model_id, grade=grade, now=utcnow(), exclude_device=device.id
    )
    return DeviceValueOut(**value, paid=ownership.price_amount)


@router.post("/me/trade-ins", status_code=201, response_model=TradeInOut)
async def create_trade_in(
    body: TradeInIn,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: BusinessCtx,
    response: Response,
    key: IdemKey,
    lang: LangQ = "rw",
) -> object:
    handle = await begin_idempotent(
        session,
        key=key,
        principal=f"u:{principal.user_id}",
        fingerprint=f"tradein:{body.model_dump_json()}",
    )
    if handle.replay:
        response.status_code = handle.replay.status_code
        return handle.replay.body
    district = await geo.get_area(session, body.district_id)
    if district is None or district.level != "district":
        raise AppError("tradein.district_invalid", status=422, title="Choose a district")
    seller: UUID | None = None
    if body.target_listing_id:
        listing = await marketplace.public_one(session, body.target_listing_id, now=utcnow())
        seller = listing.business_id
        if await businesses.get_membership(session, user_id=principal.user_id, business_id=seller):
            raise AppError("tradein.own", status=409, title="That is your own shop")
    me = requests.user_ref(principal.user_id)
    row = await tradein.create(
        session,
        user_id=principal.user_id,
        owner_ref=me,
        data=tradein.NewTradeIn(
            device_id=body.device_id,
            district_id=body.district_id,
            checks=marketplace.Checks(**body.checks.model_dump()),
            note=body.note,
            target_listing_id=body.target_listing_id,
        ),
        now=utcnow(),
    )
    await flows.announce(
        session,
        trade_in_id=row.id,
        category_id=row.category_id,
        district_id=row.district_id,
        target_business_id=seller,
        owner_user_id=principal.user_id,
    )
    (out,) = await _owner_outs(session, ctx, [row], lang)
    await handle.complete(201, out.model_dump(mode="json"))
    return out


@router.get("/me/trade-ins", response_model=TradeInPage)
async def my_trade_ins(
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: BusinessCtx,
    before: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=30)] = 20,
    lang: LangQ = "rw",
) -> TradeInPage:
    rows = await tradein.mine(
        session, requests.user_ref(principal.user_id), before=before, limit=limit
    )
    return TradeInPage(
        items=await _owner_outs(session, ctx, rows, lang),
        next_cursor=str(rows[-1].id) if len(rows) == limit else None,
    )


@router.get("/me/trade-ins/{trade_in_id}", response_model=TradeInOut)
async def my_trade_in(
    trade_in_id: UUID,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> TradeInOut:
    return await _owner_out(session, ctx, requests.user_ref(principal.user_id), trade_in_id, lang)


@router.post("/me/trade-ins/{trade_in_id}/offers/{offer_id}/accept", response_model=TradeInOut)
async def accept_offer(
    trade_in_id: UUID,
    offer_id: UUID,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> TradeInOut:
    me = requests.user_ref(principal.user_id)
    _, offer, lost = await tradein.accept(session, me, trade_in_id, offer_id, now=utcnow())
    await flows.tell_shop(
        session, offer.business_id, "tradein.shop_accepted", trade_in_id, dedupe=str(offer.id)
    )
    for business_id in lost:
        await flows.tell_shop(
            session,
            business_id,
            "tradein.shop_closed",
            trade_in_id,
            dedupe=f"{trade_in_id}:{business_id}",
        )
    return await _owner_out(session, ctx, me, trade_in_id, lang)


@router.post("/me/trade-ins/{trade_in_id}/revision", response_model=TradeInOut)
async def answer_revision(
    trade_in_id: UUID,
    body: RevisionIn,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> TradeInOut:
    me = requests.user_ref(principal.user_id)
    _, business_id = await tradein.answer_revision(
        session, me, trade_in_id, agree=body.agree, now=utcnow()
    )
    await flows.tell_shop(
        session,
        business_id,
        "tradein.shop_accepted" if body.agree else "tradein.shop_closed",
        trade_in_id,
        dedupe=f"{trade_in_id}:revision:{utcnow().isoformat()}",
    )
    return await _owner_out(session, ctx, me, trade_in_id, lang)


@router.post("/me/trade-ins/{trade_in_id}/handover", response_model=TradeInCodeOut)
async def handover_code(
    trade_in_id: UUID,
    principal: CurrentPrincipal,
    session: DbSession,
    devices_ctx: DevicesCtx,
) -> TradeInCodeOut:
    _, code, expires_at = await tradein.handover(
        session,
        devices_ctx,
        requests.user_ref(principal.user_id),
        trade_in_id,
        now=utcnow(),
    )
    return TradeInCodeOut(code=code, expires_at=expires_at)


@router.post("/me/trade-ins/{trade_in_id}/cancel", response_model=TradeInOut)
async def cancel_trade_in(
    trade_in_id: UUID,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> TradeInOut:
    me = requests.user_ref(principal.user_id)
    _, waiting = await tradein.cancel(session, me, trade_in_id, now=utcnow())
    for business_id in waiting:
        await flows.tell_shop(
            session,
            business_id,
            "tradein.shop_closed",
            trade_in_id,
            dedupe=f"{trade_in_id}:{business_id}",
        )
    return await _owner_out(session, ctx, me, trade_in_id, lang)


# --- the shop -------------------------------------------------------------------------------


@router.get("/businesses/{business_id}/trade-ins", response_model=ShopTradeInPage)
async def shop_trade_ins(
    business_id: UUID,
    who: Sellers,
    session: DbSession,
    view: Literal["open", "answered"] = "open",
    before: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=30)] = 20,
    lang: LangQ = "rw",
) -> ShopTradeInPage:
    record = await businesses.get_business(session, business_id)
    can_offer = record.status == "active" and record.verification_tier in flows.OFFERING_TIERS
    if not can_offer and view == "open":
        return ShopTradeInPage(items=[], can_offer=False)
    shop = await flows.shop_of(session, business_id)
    rows = await tradein.for_shop(
        session, shop, view=view, now=utcnow(), before=before, limit=limit
    )
    cursor = str(rows[-1].id) if len(rows) == limit else None
    # Never a member's own trade-in: they cannot answer it.
    rows = [r for r in rows if r.user_id != who.user_id]
    return ShopTradeInPage(
        items=await _shop_outs(session, rows, business_id, who.user_id, lang),
        next_cursor=cursor,
        can_offer=can_offer,
    )


@router.get("/businesses/{business_id}/trade-ins/{trade_in_id}", response_model=ShopTradeInOut)
async def shop_trade_in(
    business_id: UUID,
    trade_in_id: UUID,
    who: Sellers,
    session: DbSession,
    lang: LangQ = "rw",
) -> ShopTradeInOut:
    return await _shop_out(session, business_id, who.user_id, trade_in_id, lang)


@router.put(
    "/businesses/{business_id}/trade-ins/{trade_in_id}/offer", response_model=ShopTradeInOut
)
async def put_offer(
    business_id: UUID,
    trade_in_id: UUID,
    body: OfferIn,
    who: Managers,
    session: DbSession,
    lang: LangQ = "rw",
) -> ShopTradeInOut:
    shop = await _verified_shop(session, business_id)
    row, new = await tradein.make_offer(
        session,
        shop,
        trade_in_id,
        amount=body.amount,
        note=body.note,
        user_id=who.user_id,
        now=utcnow(),
    )
    if new:
        await flows.tell_owner(
            session, row.user_id, "tradein.offer", row.id, dedupe=f"{row.id}:{business_id}"
        )
    return await _shop_out(session, business_id, who.user_id, trade_in_id, lang)


@router.delete(
    "/businesses/{business_id}/trade-ins/{trade_in_id}/offer",
    status_code=204,
    response_model=None,
)
async def withdraw_offer(
    business_id: UUID, trade_in_id: UUID, who: Managers, session: DbSession
) -> None:
    await tradein.withdraw_offer(session, await flows.shop_of(session, business_id), trade_in_id)


@router.post(
    "/businesses/{business_id}/trade-ins/{trade_in_id}/revise", response_model=ShopTradeInOut
)
async def revise_offer(
    business_id: UUID,
    trade_in_id: UUID,
    body: OfferIn,
    who: Managers,
    session: DbSession,
    lang: LangQ = "rw",
) -> ShopTradeInOut:
    row = await tradein.revise(
        session, business_id, trade_in_id, amount=body.amount, note=body.note
    )
    await flows.tell_owner(
        session, row.user_id, "tradein.revised", row.id, dedupe=f"{row.id}:{body.amount}"
    )
    return await _shop_out(session, business_id, who.user_id, trade_in_id, lang)


@router.post(
    "/businesses/{business_id}/trade-ins/{trade_in_id}/complete", response_model=ShopTradeInOut
)
async def complete_trade_in(
    business_id: UUID,
    trade_in_id: UUID,
    body: CompleteIn,
    who: Managers,
    session: DbSession,
    devices_ctx: DevicesCtx,
    lang: LangQ = "rw",
) -> ShopTradeInOut:
    row = await tradein.complete(
        session,
        devices_ctx,
        business_id,
        trade_in_id,
        code=body.code,
        owner_ref=requests.user_ref(who.user_id),
        user_id=who.user_id,
        now=utcnow(),
    )
    await flows.tell_owner(
        session, row.user_id, "tradein.completed", row.id, dedupe=f"{row.id}:completed"
    )
    return await _shop_out(session, business_id, who.user_id, trade_in_id, lang)


@router.get("/businesses/{business_id}/price-guide", response_model=DeviceValueOut)
async def price_guide(
    business_id: UUID,
    who: Sellers,
    session: DbSession,
    device_model_id: UUID,
    grade: Grade | None = None,
) -> DeviceValueOut:
    """The same ranges an owner sees, for a shop pricing an offer or a listing."""
    value = await flows.device_value(session, model_id=device_model_id, grade=grade, now=utcnow())
    return DeviceValueOut(**value)


# --- the resale view of a shared Passport ----------------------------------------------------


@router.get("/public/shared/{token}/value", response_model=ResaleViewOut)
async def shared_value(token: str, session: DbSession, ctx: DevicesCtx) -> ResaleViewOut:
    """Only when the owner chose to include the value in this link."""
    device, _, grant = await devices.open_link(session, token, now=utcnow())
    if "value" not in grant.scope:
        raise NotFound("device.share_not_found")
    value = await flows.device_value(
        session, model_id=device.model_id, grade=None, now=utcnow(), exclude_device=device.id
    )
    records = None
    if "history" in grant.scope:
        events, _ = await devices.chain_of(session, ctx, device)
        corrected = {e.payload.get("corrects") for e in events if e.type == "correction"}
        records = sum(
            e.recorded_by_type == "business"
            and e.type != "correction"
            and str(e.id) not in corrected
            for e in events
        )
    return ResaleViewOut(value=DeviceValueOut(**value), shop_records=records)
