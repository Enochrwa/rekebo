"""Parts Radar II (S15, ADR-0034): ask up to five suppliers, hold stock, pick one offer.

Nothing is public. The asking side is for owners, managers and technicians; answering is for the
supplier's owner and managers. Each side sees the other only as the public card of an active shop.
"""

from datetime import datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import BusinessCtx
from app.api.v1.parts import (
    Grade,
    IdemKey,
    LangQ,
    Managers,
    PartSupplierOut,
    Searchers,
    Text,
    _active_shop,
    _category_names,
    _metres,
    _model_names,
    _time_key,
)
from app.core.clock import utcnow
from app.core.idempotency import begin_idempotent
from app.core.pagination import encode_cursor
from app.db.session import DbSession
from app.modules.businesses import service as businesses
from app.modules.parts import service as parts
from app.modules.parts.service import orders
from app.workers import part_orders as flows

router = APIRouter(tags=["parts"])

OrderStatus = Literal["open", "reserved", "collected", "cancelled", "expired"]
LineStatus = Literal["asked", "held", "chosen", "collected", "declined", "released"]
DeclineReason = Literal["out_of_stock", "wrong_model", "cannot_supply", "other"]


class PartOrderIn(BaseModel):
    category_id: UUID
    model_id: UUID | None = None
    title: Annotated[Text, Field(min_length=3, max_length=120)]
    quantity: int = Field(default=1, ge=1, le=20)
    max_price: int | None = Field(default=None, ge=1, le=10_000_000)
    note: Annotated[Text, Field(max_length=200)] = ""
    part_ids: list[UUID] = Field(
        default_factory=list,
        max_length=orders.MAX_SUPPLIERS,
        description="Listings to ask about. Empty: Rekebo picks up to five suppliers.",
    )


class AnswerRateOut(BaseModel):
    asked: int
    answered: int


class OrderLineOut(BaseModel):
    id: UUID
    status: LineStatus
    listing_title: str | None
    listing_price: int | None
    price: int | None
    part_grade: Grade | None
    warranty_days: int
    held_qty: int
    hold_until: datetime | None
    decline_reason: DeclineReason | None
    note: str
    supplier: PartSupplierOut | None
    answer_rate: AnswerRateOut | None


class PartOrderOut(BaseModel):
    id: UUID
    status: OrderStatus
    category_id: UUID
    category_name: str
    model_name: str | None
    title: str
    quantity: int
    max_price: int | None
    note: str
    created_at: datetime
    expires_at: datetime
    lines: list[OrderLineOut]


class PartOrderPage(BaseModel):
    items: list[PartOrderOut]
    next_cursor: str | None = None


class AskingShopOut(BaseModel):
    name: str
    slug: str
    area_name: str | None
    verification_tier: str
    contact_phone: str | None
    whatsapp_phone: str | None
    distance_m: int | None


class PartAskOut(BaseModel):
    id: UUID
    status: LineStatus
    order_status: OrderStatus
    category_name: str
    model_name: str | None
    title: str
    quantity: int
    max_price: int | None
    note: str
    listing_title: str | None
    listing_price: int | None
    listing_grade: Grade | None
    listing_warranty_days: int | None
    listing_stock: int | None
    price: int | None
    hold_until: datetime | None
    expires_at: datetime
    created_at: datetime
    shop: AskingShopOut | None


class PartAskPage(BaseModel):
    items: list[PartAskOut]
    next_cursor: str | None = None


class AcceptIn(BaseModel):
    line_id: UUID


class HoldIn(BaseModel):
    hold_hours: int = Field(default=24, ge=1, le=orders.MAX_HOLD_HOURS)
    price: int = Field(ge=1, le=10_000_000)
    part_grade: Grade
    warranty_days: int = Field(default=0, ge=0, le=730)
    note: Annotated[Text, Field(max_length=160)] = ""


class DeclineIn(BaseModel):
    reason: DeclineReason


# --- helpers --------------------------------------------------------------------------------


Card = dict[str, object]


def _distance(here: tuple[float, float] | None, card: Card) -> int | None:
    at = card.get("location")
    if not here or not isinstance(at, dict):
        return None
    return _metres(here, (at["lat"], at["lng"]))


async def _here(session: AsyncSession, business_id: UUID) -> tuple[float, float] | None:
    shop = await businesses.get_business(session, business_id)
    return (shop.lat, shop.lng) if shop.lat is not None and shop.lng is not None else None


async def _order_outs(
    session: AsyncSession,
    ctx: businesses.BusinessContext,
    business_id: UUID,
    views: list[orders.OrderView],
    lang: str,
) -> list[PartOrderOut]:
    supplier_ids = list({x.business_id for v in views for x in v.lines})
    cards = await businesses.public_summaries(session, ctx, supplier_ids, lang=lang)
    profiles = await parts.profiles_for(session, supplier_ids)
    rates = await orders.responsiveness(session, supplier_ids, now=utcnow())
    models = await _model_names(
        session, {v.request.device_model_id for v in views if v.request.device_model_id}
    )
    cats = await _category_names(session, {v.request.category_id for v in views}, lang)
    here = await _here(session, business_id)

    def supplier(bid: UUID) -> PartSupplierOut | None:
        card, profile = cards.get(bid), profiles.get(bid)
        if card is None or profile is None:
            return None
        return PartSupplierOut.model_validate(
            {
                **card,
                "business_id": bid,
                "delivers": profile.delivers,
                "delivery_note": profile.delivery_note,
                "distance_m": _distance(here, card),
            }
        )

    out = []
    for view in views:
        row = view.request
        lines = []
        for x in view.lines:
            part = view.parts.get(x.part_id) if x.part_id else None
            rate = rates.get(x.business_id)
            fields = (
                "id status price part_grade warranty_days held_qty hold_until decline_reason note"
            )
            lines.append(
                OrderLineOut.model_validate(
                    {
                        **{f: getattr(x, f) for f in fields.split()},
                        "listing_title": part.title if part else None,
                        "listing_price": part.price if part else None,
                        "supplier": supplier(x.business_id),
                        # Two questions say nothing about anyone.
                        "answer_rate": AnswerRateOut(asked=rate[0], answered=rate[1])
                        if rate and rate[0] >= 3
                        else None,
                    }
                )
            )
        # Offers first, cheapest on top; then those still to answer; then the rest.
        order = {"chosen": 0, "collected": 0, "held": 1, "asked": 2}
        lines.sort(key=lambda x: (order.get(x.status, 3), x.price or 0))
        model = models.get(row.device_model_id) if row.device_model_id else None
        out.append(
            PartOrderOut(
                id=row.id,
                status=row.status,
                category_id=row.category_id,
                category_name=cats.get(row.category_id, ""),
                model_name=model.name if model else None,
                title=row.title,
                quantity=row.quantity,
                max_price=row.max_price,
                note=row.note,
                created_at=row.created_at,
                expires_at=row.expires_at,
                lines=lines,
            )
        )
    return out


async def _auto_targets(
    session: AsyncSession,
    ctx: businesses.BusinessContext,
    business_id: UUID,
    data: orders.NewOrder,
    lang: str,
) -> list[orders.Target]:
    """Up to five suppliers, best listing first: can fill it, within price, unreported,
    nearest, most recently confirmed."""
    found = await orders.candidates(
        session, business_id, data, confirmed_since=utcnow() - timedelta(days=30)
    )
    ids = list({p.business_id for p in found})
    cards = await businesses.public_summaries(session, ctx, ids, lang=lang)
    here = await _here(session, business_id)

    def rank(p: parts.SupplierPart) -> tuple[bool, bool, int, float]:
        near = _distance(here, cards[p.business_id])
        return (
            p.stock_qty < data.quantity,
            data.max_price is not None and p.price > data.max_price,
            near if near is not None else 10**9,
            -p.last_confirmed_at.timestamp(),
        )

    targets: dict[UUID, orders.Target] = {}
    for part in sorted((p for p in found if p.business_id in cards), key=rank):
        # An empty shelf is still worth asking, but there is nothing to set aside from it.
        targets.setdefault(
            part.business_id,
            orders.Target(part.business_id, part.id if part.stock_qty >= data.quantity else None),
        )
    return list(targets.values())[: orders.MAX_SUPPLIERS]


# --- the asking shop ------------------------------------------------------------------------


@router.post(
    "/businesses/{business_id}/part-orders",
    status_code=201,
    response_model=PartOrderOut,
    summary="Ask up to five suppliers for a part",
)
async def create_order(
    business_id: UUID,
    body: PartOrderIn,
    who: Searchers,
    session: DbSession,
    ctx: BusinessCtx,
    response: Response,
    key: IdemKey,
    lang: LangQ = "rw",
) -> object:
    handle = await begin_idempotent(
        session,
        key=key,
        principal=f"u:{who.user_id}",
        fingerprint=f"part-order:{business_id}:{body.model_dump_json()}",
    )
    if handle.replay:
        response.status_code = handle.replay.status_code
        return handle.replay.body
    await _active_shop(session, business_id)
    data = orders.NewOrder(
        category_id=body.category_id,
        title=body.title,
        quantity=body.quantity,
        model_id=body.model_id,
        max_price=body.max_price,
        note=body.note,
    )
    await orders.check_order(session, data)
    now = utcnow()
    if body.part_ids:
        targets = await orders.targets_for_parts(
            session, business_id, body.part_ids, confirmed_since=now - parts.HIDE_AFTER
        )
        cards = await businesses.public_summaries(
            session, ctx, [t.business_id for t in targets], lang=lang
        )
        targets = [t for t in targets if t.business_id in cards]
    else:
        targets = await _auto_targets(session, ctx, business_id, data, lang)
    view, events = await orders.create(
        session, business_id, user_id=who.user_id, data=data, targets=targets, now=now
    )
    await flows.tell(session, events)
    (out,) = await _order_outs(session, ctx, business_id, [view], lang)
    await handle.complete(201, out.model_dump(mode="json"))
    return out


@router.get("/businesses/{business_id}/part-orders", response_model=PartOrderPage)
async def my_orders(
    business_id: UUID,
    who: Searchers,
    session: DbSession,
    ctx: BusinessCtx,
    state: Literal["active", "closed"] = "active",
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=30)] = 15,
    lang: LangQ = "rw",
) -> PartOrderPage:
    views = await orders.mine(
        session,
        business_id,
        active=state == "active",
        after=_time_key(cursor),
        limit=limit + 1,
    )
    page = views[:limit]
    last = page[-1].request if page else None
    return PartOrderPage(
        items=await _order_outs(session, ctx, business_id, page, lang),
        next_cursor=encode_cursor({"k": last.created_at.isoformat(), "id": str(last.id)})
        if last and len(views) > limit
        else None,
    )


@router.get("/businesses/{business_id}/part-orders/{order_id}", response_model=PartOrderOut)
async def get_order(
    business_id: UUID,
    order_id: UUID,
    who: Searchers,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> PartOrderOut:
    view = await orders.get(session, business_id, order_id)
    (out,) = await _order_outs(session, ctx, business_id, [view], lang)
    return out


@router.post(
    "/businesses/{business_id}/part-orders/{order_id}/accept",
    response_model=PartOrderOut,
    summary="Choose one offer; the other suppliers get their stock back",
)
async def accept_offer(
    business_id: UUID,
    order_id: UUID,
    body: AcceptIn,
    who: Searchers,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> PartOrderOut:
    await _active_shop(session, business_id)
    view, events = await orders.accept(session, business_id, order_id, body.line_id, now=utcnow())
    await flows.tell(session, events)
    (out,) = await _order_outs(session, ctx, business_id, [view], lang)
    return out


@router.post("/businesses/{business_id}/part-orders/{order_id}/cancel", response_model=PartOrderOut)
async def cancel_order(
    business_id: UUID,
    order_id: UUID,
    who: Searchers,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> PartOrderOut:
    view, events = await orders.cancel(session, business_id, order_id, now=utcnow())
    await flows.tell(session, events)
    (out,) = await _order_outs(session, ctx, business_id, [view], lang)
    return out


@router.post(
    "/businesses/{business_id}/part-orders/{order_id}/collected", response_model=PartOrderOut
)
async def order_collected(
    business_id: UUID,
    order_id: UUID,
    who: Searchers,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> PartOrderOut:
    view, events = await orders.collected_by_asker(session, business_id, order_id, now=utcnow())
    await flows.tell(session, events)
    (out,) = await _order_outs(session, ctx, business_id, [view], lang)
    return out


# --- the supplier ---------------------------------------------------------------------------


@router.get("/businesses/{business_id}/part-asks", response_model=PartAskPage)
async def my_asks(
    business_id: UUID,
    who: Managers,
    session: DbSession,
    ctx: BusinessCtx,
    state: Literal["active", "closed"] = "active",
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=30)] = 15,
    lang: LangQ = "rw",
) -> PartAskPage:
    views = await orders.asks(
        session,
        business_id,
        active=state == "active",
        after=_time_key(cursor),
        limit=limit + 1,
    )
    page = views[:limit]
    askers = list({v.line.requester_business_id for v in page})
    cards = await businesses.public_summaries(session, ctx, askers, lang=lang)
    models = await _model_names(
        session, {v.request.device_model_id for v in page if v.request.device_model_id}
    )
    cats = await _category_names(session, {v.request.category_id for v in page}, lang)
    here = await _here(session, business_id)
    items = []
    for v in page:
        line, row, part = v.line, v.request, v.part
        card = cards.get(line.requester_business_id)
        model = models.get(row.device_model_id) if row.device_model_id else None
        items.append(
            PartAskOut.model_validate(
                {
                    "id": line.id,
                    "status": line.status,
                    "order_status": row.status,
                    "category_name": cats.get(row.category_id, ""),
                    "model_name": model.name if model else None,
                    "title": row.title,
                    "quantity": row.quantity,
                    "max_price": row.max_price,
                    "note": row.note,
                    "listing_title": part.title if part else None,
                    "listing_price": part.price if part else None,
                    "listing_grade": part.part_grade if part else None,
                    "listing_warranty_days": part.warranty_days if part else None,
                    "listing_stock": part.stock_qty if part else None,
                    "price": line.price,
                    "hold_until": line.hold_until,
                    "expires_at": row.expires_at,
                    "created_at": line.created_at,
                    "shop": AskingShopOut.model_validate(
                        {**card, "distance_m": _distance(here, card)}
                    )
                    if card
                    else None,
                }
            )
        )
    last = page[-1].line if page else None
    return PartAskPage(
        items=items,
        next_cursor=encode_cursor({"k": last.created_at.isoformat(), "id": str(last.id)})
        if last and len(views) > limit
        else None,
    )


@router.post("/businesses/{business_id}/part-asks/{line_id}/hold", status_code=204)
async def hold_part(
    business_id: UUID, line_id: UUID, body: HoldIn, who: Managers, session: DbSession
) -> Response:
    await _active_shop(session, business_id)
    events = await orders.hold(
        session, business_id, line_id, offer=orders.Offer(**body.model_dump()), now=utcnow()
    )
    await flows.tell(session, events)
    return Response(status_code=204)


@router.post("/businesses/{business_id}/part-asks/{line_id}/decline", status_code=204)
async def decline_ask(
    business_id: UUID, line_id: UUID, body: DeclineIn, who: Managers, session: DbSession
) -> Response:
    events = await orders.decline(session, business_id, line_id, reason=body.reason, now=utcnow())
    await flows.tell(session, events)
    return Response(status_code=204)


@router.post("/businesses/{business_id}/part-asks/{line_id}/collected", status_code=204)
async def ask_collected(
    business_id: UUID, line_id: UUID, who: Managers, session: DbSession
) -> Response:
    events = await orders.collected_by_supplier(session, business_id, line_id, now=utcnow())
    await flows.tell(session, events)
    return Response(status_code=204)
