"""Parts Radar I (S14, ADR-0033): supplier onboarding, parts lists with last-confirmed times and
the search technicians use. A composition router over the parts, businesses, catalog and devices
facades. Nothing here is public: every route needs a shop membership or a staff permission."""

from datetime import datetime
from math import asin, cos, radians, sin, sqrt
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    BusinessCtx,
    BusinessPrincipal,
    StaffPrincipal,
    require_membership,
    require_permission,
)
from app.core.clock import utcnow
from app.core.errors import AppError, Forbidden
from app.core.idempotency import begin_idempotent
from app.core.pagination import decode_cursor, encode_cursor
from app.db.session import DbSession
from app.modules.audit import service as audit
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.devices import service as devices
from app.modules.parts import service as parts
from app.modules.parts.service import orders
from app.workers import parts as flows

router = APIRouter(tags=["parts"])

Grade = Literal["genuine", "oem", "aftermarket_a", "aftermarket_b", "refurbished", "used"]
SupplierStatus = Literal["pending", "approved", "rejected", "suspended"]
Freshness = Literal["fresh", "ok", "stale"]
RejectReason = Literal["incomplete", "not_a_parts_seller", "unreachable", "policy", "other"]
ReportReason = Literal["out_of_stock", "wrong_price", "wrong_model", "no_answer"]
LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$")]
IdemKey = Annotated[str, Header(alias="Idempotency-Key")]

Managers = Annotated[BusinessPrincipal, Depends(require_membership("owner", "manager"))]
Owner = Annotated[BusinessPrincipal, Depends(require_membership("owner"))]
Members = Annotated[BusinessPrincipal, Depends(require_membership())]
Searchers = Annotated[
    BusinessPrincipal, Depends(require_membership("owner", "manager", "technician"))
]
Staff = Annotated[StaffPrincipal, Depends(require_permission("suppliers.manage"))]

Text = Annotated[str, StringConstraints(strip_whitespace=True)]


# --- shapes ---------------------------------------------------------------------------------


class SupplierOut(BaseModel):
    status: Literal["none", "pending", "approved", "rejected", "suspended"]
    about: str = ""
    delivers: bool = False
    delivery_note: str = ""
    reason: str | None = None
    applied_at: datetime | None = None


class SupplierIn(BaseModel):
    about: Annotated[Text, Field(min_length=10, max_length=300)]
    delivers: bool = False
    delivery_note: Annotated[Text, Field(max_length=160)] = ""


class ModelRefOut(BaseModel):
    id: UUID
    name: str


class PartIn(BaseModel):
    category_id: UUID
    title: Annotated[Text, Field(min_length=3, max_length=120)]
    part_grade: Grade
    price: int = Field(ge=1, le=10_000_000)
    stock_qty: int = Field(ge=0, le=100_000)
    warranty_days: int = Field(default=0, ge=0, le=730)
    brand: Annotated[Text, Field(max_length=60)] | None = None
    sku: Annotated[Text, Field(max_length=40)] | None = None
    model_ids: list[UUID] = Field(default_factory=list, max_length=parts.MAX_MODELS)

    def fields(self) -> parts.PartFields:
        return parts.PartFields(
            category_id=self.category_id,
            title=self.title,
            part_grade=self.part_grade,
            price=self.price,
            stock_qty=self.stock_qty,
            warranty_days=self.warranty_days,
            brand=self.brand or None,
            sku=self.sku or None,
            model_ids=tuple(self.model_ids),
        )


class PartOut(BaseModel):
    id: UUID
    category_id: UUID
    category_name: str
    title: str
    brand: str | None
    sku: str | None
    part_grade: Grade
    price: int
    currency: str
    stock_qty: int
    warranty_days: int
    last_confirmed_at: datetime
    freshness: Freshness
    models: list[ModelRefOut]
    reports: list[ReportReason]


class PartPage(BaseModel):
    items: list[PartOut]
    next_cursor: str | None = None


class PartConfirmIn(BaseModel):
    stock_qty: int | None = Field(default=None, ge=0, le=100_000)


class ConfirmedAllOut(BaseModel):
    confirmed: int


class PartImportIn(BaseModel):
    rows: list[PartIn] = Field(min_length=1, max_length=parts.MAX_IMPORT)


class PartImportOut(BaseModel):
    created: int
    updated: int


class PartSupplierOut(BaseModel):
    business_id: UUID
    slug: str
    name: str
    verification_tier: str
    area_name: str | None
    contact_phone: str | None
    whatsapp_phone: str | None
    delivers: bool
    delivery_note: str
    distance_m: int | None


class AnswerRateOut(BaseModel):
    """How often this supplier answers requests (last 90 days)."""

    asked: int
    answered: int


class FoundPartOut(BaseModel):
    id: UUID
    category_id: UUID
    category_name: str
    title: str
    brand: str | None
    part_grade: Grade
    price: int
    currency: str
    stock_qty: int
    warranty_days: int
    last_confirmed_at: datetime
    freshness: Freshness
    models: list[ModelRefOut]
    reported: int
    supplier: PartSupplierOut
    answer_rate: AnswerRateOut | None = None


class FoundPartsPage(BaseModel):
    items: list[FoundPartOut]
    next_cursor: str | None = None


class PartReportIn(BaseModel):
    reason: ReportReason


class DemandOut(BaseModel):
    model: ModelRefOut
    category_id: UUID | None
    category_name: str | None
    shops: int


class AdminSupplierOut(SupplierOut):
    id: UUID
    business_id: UUID
    business_name: str
    slug: str
    verification_tier: str
    contact_phone: str | None


class AdminSupplierPage(BaseModel):
    items: list[AdminSupplierOut]
    next_cursor: str | None = None


class SupplierDecisionIn(BaseModel):
    action: Literal["approve", "reject", "suspend"]
    reason: RejectReason | None = None


# --- helpers --------------------------------------------------------------------------------


def _supplier(row: parts.SupplierProfile | None) -> SupplierOut:
    if row is None:
        return SupplierOut(status="none")
    return SupplierOut.model_validate(row, from_attributes=True)


async def _model_names(session: AsyncSession, ids: set[UUID]) -> dict[UUID, ModelRefOut]:
    found = await devices.models_by_ids(session, list(ids)) if ids else []
    return {m.id: ModelRefOut(id=m.id, name=f"{m.brand} {m.name}") for m in found}


async def _category_names(session: AsyncSession, ids: set[UUID], lang: str) -> dict[UUID, str]:
    cats = await catalog.get_categories(session, list(ids)) if ids else []
    return {c.id: catalog.category_name(c, lang) for c in cats}


async def _lookups(
    session: AsyncSession, views: list[parts.PartView], lang: str
) -> tuple[dict[UUID, ModelRefOut], dict[UUID, str]]:
    return (
        await _model_names(session, {m for v in views for m in v.model_ids}),
        await _category_names(session, {v.part.category_id for v in views}, lang),
    )


def _common(
    view: parts.PartView,
    models: dict[UUID, ModelRefOut],
    cats: dict[UUID, str],
    now: datetime,
) -> dict[str, object]:
    fields = "id title brand part_grade price currency stock_qty warranty_days last_confirmed_at"
    part = view.part
    return {
        **{f: getattr(part, f) for f in fields.split()},
        "category_name": cats.get(part.category_id, ""),
        "freshness": parts.freshness(part.last_confirmed_at, now),
        "models": sorted((models[m] for m in view.model_ids if m in models), key=lambda m: m.name),
    }


async def _part_outs(
    session: AsyncSession, views: list[parts.PartView], lang: str
) -> list[PartOut]:
    models, cats = await _lookups(session, views, lang)
    now = utcnow()
    return [
        PartOut.model_validate(
            {
                **_common(v, models, cats, now),
                "category_id": v.part.category_id,
                "sku": v.part.sku,
                "reports": v.report_reasons,
            }
        )
        for v in views
    ]


def _metres(a: tuple[float, float], b: tuple[float, float]) -> int:
    lat1, lng1, lat2, lng2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lng2 - lng1) / 2) ** 2
    return round(2 * 6_371_000 * asin(sqrt(h)))


def _time_key(cursor: str | None) -> tuple[datetime, UUID] | None:
    data = decode_cursor(cursor)
    if not data:
        return None
    try:
        return datetime.fromisoformat(data["k"]), UUID(data["id"])
    except (KeyError, ValueError, TypeError) as exc:
        raise AppError("pagination.invalid_cursor", status=400, title="Invalid cursor") from exc


def answer_rate(counts: tuple[int, int] | None) -> AnswerRateOut | None:
    """Fewer than three questions say nothing about anyone."""
    if counts is None or counts[0] < 3:
        return None
    return AnswerRateOut(asked=counts[0], answered=counts[1])


async def _active_shop(session: AsyncSession, business_id: UUID):  # type: ignore[no-untyped-def]
    shop = await businesses.get_business(session, business_id)
    if shop.status != "active":
        raise Forbidden("business.not_active")
    return shop


# --- supplier onboarding --------------------------------------------------------------------


@router.get("/businesses/{business_id}/supplier", response_model=SupplierOut)
async def my_supplier(business_id: UUID, who: Members, session: DbSession) -> SupplierOut:
    return _supplier(await parts.profile(session, business_id))


@router.put(
    "/businesses/{business_id}/supplier",
    response_model=SupplierOut,
    summary="Apply to supply parts, or edit the supplier details",
)
async def apply_supplier(
    business_id: UUID, body: SupplierIn, who: Owner, session: DbSession
) -> SupplierOut:
    shop = await _active_shop(session, business_id)
    if not shop.contact_phone:
        raise AppError("supplier.phone_required", status=422, title="Add a phone number first")
    row, entered = await parts.apply(
        session,
        business_id,
        about=body.about,
        delivers=body.delivers,
        delivery_note=body.delivery_note,
        now=utcnow(),
    )
    if entered:
        await audit.record(
            session,
            action="supplier.applied",
            entity_type="business",
            entity_id=business_id,
            actor_user_id=who.user_id,
        )
    return _supplier(row)


# --- a supplier's own list ------------------------------------------------------------------


@router.get("/businesses/{business_id}/parts", response_model=PartPage)
async def my_parts(
    business_id: UUID,
    who: Members,
    session: DbSession,
    q: Annotated[str | None, Query(max_length=60)] = None,
    stale: bool = False,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 30,
    lang: LangQ = "rw",
) -> PartPage:
    views = await parts.list_parts(
        session,
        business_id,
        q=(q or "").strip() or None,
        stale=stale,
        after=_time_key(cursor),
        limit=limit + 1,
        now=utcnow(),
    )
    page, more = views[:limit], len(views) > limit
    last = page[-1].part if page else None
    return PartPage(
        items=await _part_outs(session, page, lang),
        next_cursor=encode_cursor({"k": last.last_confirmed_at.isoformat(), "id": str(last.id)})
        if more and last
        else None,
    )


@router.post("/businesses/{business_id}/parts", status_code=201, response_model=PartOut)
async def add_part(
    business_id: UUID,
    body: PartIn,
    who: Managers,
    session: DbSession,
    response: Response,
    key: IdemKey,
    lang: LangQ = "rw",
) -> object:
    handle = await begin_idempotent(
        session,
        key=key,
        principal=f"u:{who.user_id}",
        fingerprint=f"part:{business_id}:{body.model_dump_json()}",
    )
    if handle.replay:
        response.status_code = handle.replay.status_code
        return handle.replay.body
    await _active_shop(session, business_id)
    view = await parts.add_part(
        session, business_id, user_id=who.user_id, data=body.fields(), now=utcnow()
    )
    (out,) = await _part_outs(session, [view], lang)
    await handle.complete(201, out.model_dump(mode="json"))
    return out


@router.post(
    "/businesses/{business_id}/parts/import",
    response_model=PartImportOut,
    summary="Add or update a whole price list at once (matched by SKU)",
)
async def import_parts(
    business_id: UUID, body: PartImportIn, who: Managers, session: DbSession, key: IdemKey
) -> object:
    handle = await begin_idempotent(
        session,
        key=key,
        principal=f"u:{who.user_id}",
        fingerprint=f"parts-import:{business_id}:{body.model_dump_json()}",
    )
    if handle.replay:
        return handle.replay.body
    await _active_shop(session, business_id)
    done = await parts.import_parts(
        session,
        business_id,
        user_id=who.user_id,
        rows=[r.fields() for r in body.rows],
        now=utcnow(),
    )
    out = PartImportOut(created=done.created, updated=done.updated)
    await handle.complete(200, out.model_dump(mode="json"))
    return out


@router.post("/businesses/{business_id}/parts/confirm-all", response_model=ConfirmedAllOut)
async def confirm_all(business_id: UUID, who: Managers, session: DbSession) -> ConfirmedAllOut:
    return ConfirmedAllOut(confirmed=await parts.confirm_all(session, business_id, now=utcnow()))


@router.put("/businesses/{business_id}/parts/{part_id}", response_model=PartOut)
async def replace_part(
    business_id: UUID,
    part_id: UUID,
    body: PartIn,
    who: Managers,
    session: DbSession,
    lang: LangQ = "rw",
) -> PartOut:
    view = await parts.update_part(session, business_id, part_id, data=body.fields(), now=utcnow())
    (out,) = await _part_outs(session, [view], lang)
    return out


@router.post(
    "/businesses/{business_id}/parts/{part_id}/confirm",
    response_model=PartOut,
    summary="Still true: refresh the last-confirmed time (optionally with a new stock count)",
)
async def confirm_part(
    business_id: UUID,
    part_id: UUID,
    body: PartConfirmIn,
    who: Managers,
    session: DbSession,
    lang: LangQ = "rw",
) -> PartOut:
    view = await parts.confirm_part(
        session, business_id, part_id, stock_qty=body.stock_qty, now=utcnow()
    )
    (out,) = await _part_outs(session, [view], lang)
    return out


@router.delete("/businesses/{business_id}/parts/{part_id}", status_code=204)
async def archive_part(
    business_id: UUID, part_id: UUID, who: Managers, session: DbSession
) -> Response:
    await parts.archive_part(session, business_id, part_id, now=utcnow())
    return Response(status_code=204)


@router.get(
    "/businesses/{business_id}/parts-demand",
    response_model=list[DemandOut],
    summary="Parts other shops searched for in the last 30 days and did not find",
)
async def demand(
    business_id: UUID, who: Managers, session: DbSession, lang: LangQ = "rw"
) -> list[DemandOut]:
    rows = await parts.demand(session, business_id, now=utcnow())
    models = await _model_names(session, {m for m, _, _ in rows})
    cats = await _category_names(session, {c for _, c, _ in rows if c}, lang)
    return [
        DemandOut(
            model=models[m],
            category_id=c,
            category_name=cats.get(c) if c else None,
            shops=n,
        )
        for m, c, n in rows
        if m in models
    ]


# --- the radar ------------------------------------------------------------------------------


@router.get(
    "/businesses/{business_id}/parts-search",
    response_model=FoundPartsPage,
    summary="Find a part by device model and name across approved suppliers",
)
async def search_parts(
    business_id: UUID,
    who: Searchers,
    session: DbSession,
    ctx: BusinessCtx,
    model_id: UUID | None = None,
    category_id: UUID | None = None,
    q: Annotated[str | None, Query(max_length=60)] = None,
    grade: Annotated[list[Grade] | None, Query()] = None,
    in_stock: bool = True,
    sort: Literal["fresh", "price"] = "fresh",
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=30)] = 20,
    lang: LangQ = "rw",
) -> FoundPartsPage:
    shop = await _active_shop(session, business_id)
    after: tuple[object, UUID] | None = None
    if sort == "fresh":
        after = _time_key(cursor)
    elif data := decode_cursor(cursor):
        try:
            after = (int(data["k"]), UUID(data["id"]))
        except (KeyError, ValueError, TypeError) as exc:
            raise AppError("pagination.invalid_cursor", status=400, title="Invalid cursor") from exc
    now = utcnow()
    views = await parts.search(
        session,
        business_id,
        where=parts.SearchFilter(
            model_id=model_id,
            category_id=category_id,
            q=(q or "").strip() or None,
            grades=tuple(grade or ()),
            in_stock=in_stock,
            sort=sort,
        ),
        after=after,
        limit=limit + 1,
        now=now,
    )
    page, more = views[:limit], len(views) > limit
    ids = list({v.part.business_id for v in page})
    cards = await businesses.public_summaries(session, ctx, ids, lang=lang)
    profiles = await parts.profiles_for(session, ids)
    rates = await orders.responsiveness(session, ids, now=now)
    models, cats = await _lookups(session, page, lang)
    here = (shop.lat, shop.lng) if shop.lat is not None and shop.lng is not None else None
    items: list[FoundPartOut] = []
    for view in page:
        card = cards.get(view.part.business_id)
        if card is None:  # the supplier's shop is no longer active
            continue
        at = card["location"]
        profile = profiles[view.part.business_id]
        supplier = PartSupplierOut.model_validate(
            {
                **card,
                "business_id": view.part.business_id,
                "delivers": profile.delivers,
                "delivery_note": profile.delivery_note,
                "distance_m": _metres(here, (at["lat"], at["lng"])) if here and at else None,
            }
        )
        items.append(
            FoundPartOut.model_validate(
                {
                    **_common(view, models, cats, now),
                    "category_id": view.part.category_id,
                    "answer_rate": answer_rate(rates.get(view.part.business_id)),
                    "reported": len(view.report_reasons),
                    "supplier": supplier,
                }
            )
        )
    last = page[-1].part if page else None
    key = None
    if more and last:
        value = str(last.price) if sort == "price" else last.last_confirmed_at.isoformat()
        key = encode_cursor({"k": value, "id": str(last.id)})
    return FoundPartsPage(items=items, next_cursor=key)


@router.post(
    "/businesses/{business_id}/parts-search/{part_id}/report",
    status_code=204,
    summary="Tell a supplier their listing is wrong",
)
async def report_part(
    business_id: UUID, part_id: UUID, body: PartReportIn, who: Searchers, session: DbSession
) -> Response:
    await _active_shop(session, business_id)
    now = utcnow()
    supplier_id, new = await parts.report_part(
        session, business_id, part_id, reason=body.reason, now=now
    )
    if new:
        await flows.notify(
            session,
            supplier_id,
            "parts.reported",
            dedupe=f"{part_id}:{now.date()}",
            part_id=str(part_id),
        )
    return Response(status_code=204)


# --- staff ----------------------------------------------------------------------------------


async def _admin_rows(
    session: AsyncSession, rows: list[parts.SupplierProfile]
) -> list[AdminSupplierOut]:
    out = []
    for row in rows:
        shop = await businesses.get_business(session, row.business_id)
        out.append(
            AdminSupplierOut(
                **_supplier(row).model_dump(),
                id=row.id,
                business_id=shop.id,
                business_name=shop.name,
                slug=shop.slug,
                verification_tier=shop.verification_tier,
                contact_phone=shop.contact_phone,
            )
        )
    return out


@router.get("/admin/suppliers", response_model=AdminSupplierPage)
async def supplier_queue(
    staff: Staff,
    session: DbSession,
    status: SupplierStatus = "pending",
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> AdminSupplierPage:
    rows = await parts.queue(session, status=status, after=_time_key(cursor), limit=limit + 1)
    page, more = rows[:limit], len(rows) > limit
    return AdminSupplierPage(
        items=await _admin_rows(session, page),
        next_cursor=encode_cursor({"k": page[-1].applied_at.isoformat(), "id": str(page[-1].id)})
        if more
        else None,
    )


@router.post("/admin/suppliers/{supplier_id}/decision", response_model=AdminSupplierOut)
async def decide_supplier(
    supplier_id: UUID, body: SupplierDecisionIn, staff: Staff, session: DbSession
) -> AdminSupplierOut:
    now = utcnow()
    row = await parts.decide(
        session,
        supplier_id,
        action=body.action,
        reason=body.reason,
        staff_user_id=staff.user_id,
        now=now,
    )
    await audit.record(
        session,
        action=f"supplier.{row.status}",
        entity_type="business",
        entity_id=row.business_id,
        actor_user_id=staff.user_id,
        meta={"reason": row.reason} if row.reason else {},
    )
    (out,) = await _admin_rows(session, [row])
    await flows.notify(
        session,
        row.business_id,
        f"supplier.{row.status}",
        dedupe=f"{row.id}:{now.isoformat()}",
    )
    return out
