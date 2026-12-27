"""Second-Life I (S19, ADR-0038): graded device listings, with what the seller declares kept apart
from what an inspection found. A composition router over the marketplace, businesses, catalog,
devices, geo and media facades. Browsing is public; everything else needs a membership, a signed-in
buyer or a staff permission."""

from dataclasses import asdict
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    BusinessCtx,
    BusinessPrincipal,
    CurrentPrincipal,
    StaffPrincipal,
    require_membership,
    require_permission,
)
from app.core.clock import utcnow
from app.core.errors import AppError, Conflict
from app.core.idempotency import begin_idempotent
from app.core.truth import TruthLabel
from app.db.session import DbSession
from app.modules.audit import service as audit
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.devices import service as devices
from app.modules.geo import service as geo
from app.modules.marketplace import service as marketplace
from app.modules.media import service as media
from app.modules.requests import service as requests
from app.workers import marketplace as flows

router = APIRouter(tags=["marketplace"])

Grade = Literal["a", "b", "c", "d"]
Status = Literal["draft", "published", "sold", "withdrawn"]
ReportReason = Literal["not_as_described", "suspected_stolen", "scam", "already_sold", "other"]
LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$")]
IdemKey = Annotated[str, Header(alias="Idempotency-Key")]
Text = Annotated[str, StringConstraints(strip_whitespace=True)]

Managers = Annotated[BusinessPrincipal, Depends(require_membership("owner", "manager"))]
Sellers = Annotated[
    BusinessPrincipal, Depends(require_membership("owner", "manager", "technician"))
]
Staff = Annotated[StaffPrincipal, Depends(require_permission("business.moderate"))]


def _devices_ctx(request: Request) -> devices.DevicesContext:
    ctx: devices.DevicesContext = request.app.state.devices
    return ctx


DevicesCtx = Annotated[devices.DevicesContext, Depends(_devices_ctx)]


# --- shapes ---------------------------------------------------------------------------------


class ChecksIn(BaseModel):
    powers_on: bool
    screen: Literal["flawless", "light_marks", "scratched", "cracked", "none"]
    body: Literal["flawless", "light_marks", "worn", "damaged"]
    battery: Literal["good", "fair", "weak", "unknown", "none"]
    functions: Literal["all_work", "minor_fault", "major_fault"]

    def checks(self) -> marketplace.Checks:
        return marketplace.Checks(**self.model_dump())


class ListingIn(BaseModel):
    category_id: UUID
    title: Annotated[Text, Field(min_length=5, max_length=120)]
    price: int = Field(ge=1, le=50_000_000)
    declared_grade: Grade
    checks: ChecksIn
    description: Annotated[Text, Field(max_length=1000)] = ""
    defects: Annotated[Text, Field(max_length=300)] = ""
    parts_replaced: Annotated[Text, Field(max_length=300)] = ""
    warranty_days: int = Field(default=0, ge=0, le=365)
    device_model_id: UUID | None = None
    device_id: UUID | None = None
    photo_ids: list[UUID] = Field(default_factory=list, max_length=8)

    def fields(self) -> marketplace.ListingFields:
        data = self.model_dump(exclude={"checks", "photo_ids"})
        return marketplace.ListingFields(
            **data, checks=self.checks.checks(), photo_ids=tuple(self.photo_ids)
        )


class ListingVariantOut(BaseModel):
    url: str
    width: int
    height: int


class ListingPhotoOut(BaseModel):
    id: UUID
    variants: dict[str, ListingVariantOut]


class DeclaredOut(BaseModel):
    grade: Grade
    truth_label: TruthLabel
    checks: ChecksIn


class InspectedOut(BaseModel):
    grade: Grade
    truth_label: TruthLabel
    checks: ChecksIn
    inspected_at: datetime


class ListingShopOut(BaseModel):
    business_id: UUID
    slug: str
    name: str
    verification_tier: str
    area_name: str | None
    contact_phone: str | None
    whatsapp_phone: str | None


class ListingOut(BaseModel):
    id: UUID
    title: str
    price: int
    currency: str
    category_id: UUID
    category_name: str
    model_name: str | None
    declared: DeclaredOut
    inspected: InspectedOut | None
    description: str
    defects: str
    parts_replaced: str
    warranty_days: int
    photos: list[ListingPhotoOut]
    passport_code: str | None = None
    published_at: datetime | None
    confirmed_at: datetime | None
    shop: ListingShopOut | None


class ListingPage(BaseModel):
    items: list[ListingOut]
    next_cursor: str | None = None


class ShopListingOut(ListingOut):
    status: Status
    device_id: UUID | None
    device_model_id: UUID | None
    held_by_me: bool
    expired: bool
    expires_at: datetime | None
    hidden: bool
    reports: list[ReportReason]
    sale_verified: bool


class ShopListingPage(BaseModel):
    items: list[ShopListingOut]
    next_cursor: str | None = None


class SoldOut(BaseModel):
    listing: ShopListingOut
    handover_code: str | None


class HandoverOut(BaseModel):
    handover_code: str


class ListingReportIn(BaseModel):
    reason: ReportReason


class NumbersOut(BaseModel):
    published: int
    sold: int
    verified_sales: int
    target: int
    trade_ins_completed: int


# --- mapping --------------------------------------------------------------------------------


async def _outs(
    session: AsyncSession,
    ctx: businesses.BusinessContext,
    rows: list[marketplace.DeviceListing],
    lang: str,
) -> list[ListingOut]:
    cats = {
        c.id: catalog.category_name(c, lang)
        for c in await catalog.get_categories(session, list({r.category_id for r in rows}))
    }
    model_ids = list({r.device_model_id for r in rows if r.device_model_id})
    models = await devices.models_by_id(session, model_ids) if model_ids else {}
    shops = await businesses.public_summaries(
        session, ctx, list({r.business_id for r in rows}), lang=lang
    )
    assets = await media.public_assets(session, [p for r in rows for p in r.photo_ids])
    device_ids = [r.device_id for r in rows if r.device_id]
    held = await devices.holdings(session, device_ids, now=utcnow()) if device_ids else {}
    out = []
    for r in rows:
        shop = shops.get(r.business_id)
        model = models.get(r.device_model_id) if r.device_model_id else None
        holding = held.get(r.device_id) if r.device_id else None
        inspected = None
        if r.inspected_grade and r.inspection_checks and r.inspected_at:
            inspected = InspectedOut(
                grade=r.inspected_grade,
                truth_label="inspected",
                checks=ChecksIn(**r.inspection_checks),
                inspected_at=r.inspected_at,
            )
        linked = (
            holding is not None
            and holding.active
            and holding.public_history
            and holding.owner_ref == r.device_owner_ref
        )
        out.append(
            ListingOut(
                id=r.id,
                title=r.title,
                price=r.price,
                currency=r.currency,
                category_id=r.category_id,
                category_name=cats.get(r.category_id, ""),
                model_name=f"{model.brand} {model.name}" if model else None,
                declared=DeclaredOut(
                    grade=r.declared_grade,
                    truth_label="reported",
                    checks=ChecksIn(**r.declared_checks),
                ),
                inspected=inspected,
                description=r.description,
                defects=r.defects,
                parts_replaced=r.parts_replaced,
                warranty_days=r.warranty_days,
                photos=[
                    ListingPhotoOut(id=p, variants=media.public_variants(ctx.media, assets[p]))
                    for p in r.photo_ids
                    if p in assets
                ],
                passport_code=holding.public_code if linked and holding else None,
                published_at=r.published_at,
                confirmed_at=r.confirmed_at,
                shop=ListingShopOut(
                    business_id=shop["id"],
                    **{k: shop[k] for k in ListingShopOut.model_fields if k != "business_id"},
                )
                if shop
                else None,
            )
        )
    return out


async def _shop_outs(
    session: AsyncSession,
    ctx: businesses.BusinessContext,
    rows: list[marketplace.DeviceListing],
    lang: str,
    user_id: UUID | None,
) -> list[ShopListingOut]:
    base = await _outs(session, ctx, rows, lang)
    reports = await marketplace.open_reports(session, [r.id for r in rows])
    verified = await marketplace.verified_among(session, rows)
    me = requests.user_ref(user_id) if user_id else None
    now = utcnow()
    return [
        ShopListingOut(
            **dict(o),
            status=r.status,
            device_id=r.device_id,
            device_model_id=r.device_model_id,
            held_by_me=r.device_id is not None and r.device_owner_ref == me,
            expired=r.status == "published" and not marketplace.is_current(r, now),
            expires_at=marketplace.expires_at(r) if r.status == "published" else None,
            hidden=r.hidden_at is not None,
            reports=reports.get(r.id, []),
            sale_verified=r.id in verified,
        )
        for o, r in zip(base, rows, strict=True)
    ]


async def _one(
    session: AsyncSession,
    ctx: businesses.BusinessContext,
    row: marketplace.DeviceListing,
    lang: str,
    user_id: UUID,
) -> ShopListingOut:
    (out,) = await _shop_outs(session, ctx, [row], lang, user_id)
    return out


async def _active_shop(session: AsyncSession, business_id: UUID) -> Any:
    shop = await businesses.get_business(session, business_id)
    if shop.status != "active":
        raise Conflict("business.not_active")
    return shop


# --- buyers ---------------------------------------------------------------------------------


@router.get("/public/listings", response_model=ListingPage, summary="Browse used devices")
async def browse(
    session: DbSession,
    ctx: BusinessCtx,
    category_id: UUID | None = None,
    district_id: UUID | None = None,
    grade: Annotated[list[Grade] | None, Query()] = None,
    max_price: Annotated[int | None, Query(ge=1)] = None,
    q: Annotated[str | None, Query(max_length=60)] = None,
    inspected_only: bool = False,
    before: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=40)] = 20,
    lang: LangQ = "rw",
) -> ListingPage:
    rows, after = await marketplace.browse(
        session,
        now=utcnow(),
        category_id=category_id,
        district_id=district_id,
        grades=tuple(grade or ()),
        max_price=max_price,
        q=q.strip() if q else None,
        inspected_only=inspected_only,
        before=before,
        limit=limit,
    )
    # A suspended or closed shop has no public card, so its listings are not shown.
    items = [o for o in await _outs(session, ctx, rows, lang) if o.shop]
    return ListingPage(items=items, next_cursor=str(after) if after else None)


@router.get("/public/listings/{listing_id}", response_model=ListingOut)
async def public_listing(
    listing_id: UUID, session: DbSession, ctx: BusinessCtx, lang: LangQ = "rw"
) -> ListingOut:
    row = await marketplace.public_one(session, listing_id, now=utcnow())
    (out,) = await _outs(session, ctx, [row], lang)
    if out.shop is None:
        raise AppError("listing.not_found", status=404, title="Not found")
    return out


@router.post("/listings/{listing_id}/reports", status_code=204, response_model=None)
async def report_listing(
    listing_id: UUID, body: ListingReportIn, principal: CurrentPrincipal, session: DbSession
) -> None:
    row = await marketplace.public_one(session, listing_id, now=utcnow())
    if await businesses.get_membership(
        session, user_id=principal.user_id, business_id=row.business_id
    ):
        raise Conflict("listing.own")
    row, hid = await marketplace.report(
        session, listing_id, user_id=principal.user_id, reason=body.reason, now=utcnow()
    )
    if hid:
        await flows.notify(
            session, row.business_id, "listing.hidden", dedupe=str(row.id), listing_id=str(row.id)
        )


# --- the shop -------------------------------------------------------------------------------


@router.get("/businesses/{business_id}/listings", response_model=ShopListingPage)
async def shop_listings(
    business_id: UUID,
    who: Sellers,
    session: DbSession,
    ctx: BusinessCtx,
    status: Status | None = None,
    before: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    lang: LangQ = "rw",
) -> ShopListingPage:
    rows = await marketplace.of_shop(
        session, business_id, status=status, before=before, limit=limit
    )
    return ShopListingPage(
        items=await _shop_outs(session, ctx, rows, lang, who.user_id),
        next_cursor=str(rows[-1].id) if len(rows) == limit else None,
    )


@router.post("/businesses/{business_id}/listings", status_code=201, response_model=ShopListingOut)
async def create_listing(
    business_id: UUID,
    body: ListingIn,
    who: Managers,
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
        fingerprint=f"listing:{business_id}:{body.model_dump_json()}",
    )
    if handle.replay:
        response.status_code = handle.replay.status_code
        return handle.replay.body
    await _active_shop(session, business_id)
    row = await marketplace.create(
        session,
        business_id,
        user_id=who.user_id,
        owner_ref=requests.user_ref(who.user_id),
        data=body.fields(),
    )
    out = await _one(session, ctx, row, lang, who.user_id)
    await handle.complete(201, out.model_dump(mode="json"))
    return out


@router.get("/businesses/{business_id}/listings/{listing_id}", response_model=ShopListingOut)
async def shop_listing(
    business_id: UUID,
    listing_id: UUID,
    who: Sellers,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> ShopListingOut:
    row = await marketplace.one_of_shop(session, business_id, listing_id)
    return await _one(session, ctx, row, lang, who.user_id)


@router.put("/businesses/{business_id}/listings/{listing_id}", response_model=ShopListingOut)
async def update_listing(
    business_id: UUID,
    listing_id: UUID,
    body: ListingIn,
    who: Managers,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> ShopListingOut:
    row = await marketplace.update(
        session,
        business_id,
        listing_id,
        user_id=who.user_id,
        owner_ref=requests.user_ref(who.user_id),
        data=body.fields(),
    )
    return await _one(session, ctx, row, lang, who.user_id)


@router.post(
    "/businesses/{business_id}/listings/{listing_id}/publish", response_model=ShopListingOut
)
async def publish_listing(
    business_id: UUID,
    listing_id: UUID,
    who: Managers,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> ShopListingOut:
    shop = await _active_shop(session, business_id)
    district = await geo.district_id_of(session, shop.admin_area_id)
    row = await marketplace.publish(
        session, business_id, listing_id, district_id=district, now=utcnow()
    )
    return await _one(session, ctx, row, lang, who.user_id)


@router.post(
    "/businesses/{business_id}/listings/{listing_id}/confirm", response_model=ShopListingOut
)
async def confirm_listing(
    business_id: UUID,
    listing_id: UUID,
    who: Managers,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> ShopListingOut:
    row = await marketplace.confirm(session, business_id, listing_id, now=utcnow())
    return await _one(session, ctx, row, lang, who.user_id)


@router.post(
    "/businesses/{business_id}/listings/{listing_id}/withdraw", response_model=ShopListingOut
)
async def withdraw_listing(
    business_id: UUID,
    listing_id: UUID,
    who: Managers,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> ShopListingOut:
    row = await marketplace.withdraw(session, business_id, listing_id)
    return await _one(session, ctx, row, lang, who.user_id)


@router.post(
    "/businesses/{business_id}/listings/{listing_id}/inspection", response_model=ShopListingOut
)
async def inspect_listing(
    business_id: UUID,
    listing_id: UUID,
    body: ChecksIn,
    who: Sellers,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> ShopListingOut:
    shop = await _active_shop(session, business_id)
    if shop.verification_tier not in ("verified", "trusted"):
        raise AppError(
            "listing.verification_required", status=403, title="Only verified shops can inspect"
        )
    row = await marketplace.inspect(
        session,
        business_id,
        listing_id,
        checks=body.checks(),
        user_id=who.user_id,
        now=utcnow(),
    )
    return await _one(session, ctx, row, lang, who.user_id)


@router.post("/businesses/{business_id}/listings/{listing_id}/sold", response_model=SoldOut)
async def sell_listing(
    business_id: UUID,
    listing_id: UUID,
    who: Managers,
    session: DbSession,
    ctx: BusinessCtx,
    devices_ctx: DevicesCtx,
    lang: LangQ = "rw",
) -> SoldOut:
    row, code = await marketplace.mark_sold(
        session,
        devices_ctx,
        business_id,
        listing_id,
        owner_ref=requests.user_ref(who.user_id),
        now=utcnow(),
    )
    return SoldOut(listing=await _one(session, ctx, row, lang, who.user_id), handover_code=code)


@router.post(
    "/businesses/{business_id}/listings/{listing_id}/handover-code", response_model=HandoverOut
)
async def new_handover_code(
    business_id: UUID,
    listing_id: UUID,
    who: Managers,
    session: DbSession,
    devices_ctx: DevicesCtx,
) -> HandoverOut:
    code = await marketplace.reissue_code(
        session,
        devices_ctx,
        business_id,
        listing_id,
        owner_ref=requests.user_ref(who.user_id),
        now=utcnow(),
    )
    return HandoverOut(handover_code=code)


# --- staff ----------------------------------------------------------------------------------


@router.get("/admin/listings", response_model=ShopListingPage)
async def moderation_queue(
    who: Staff,
    session: DbSession,
    ctx: BusinessCtx,
    state: Literal["reported", "hidden"] = "reported",
    before: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    lang: LangQ = "en",
) -> ShopListingPage:
    rows = await marketplace.moderation_queue(session, state=state, before=before, limit=limit)
    return ShopListingPage(
        items=await _shop_outs(session, ctx, rows, lang, None),
        next_cursor=str(rows[-1].id) if len(rows) == limit else None,
    )


@router.get("/admin/listings/numbers", response_model=NumbersOut)
async def sales_numbers(who: Staff, session: DbSession) -> NumbersOut:
    return NumbersOut(
        **asdict(await marketplace.numbers(session)),
        target=marketplace.SALES_GATE,
        trade_ins_completed=await marketplace.tradein.completed_total(session),
    )


@router.post("/admin/listings/{listing_id}/{decision}", status_code=204, response_model=None)
async def moderate_listing(
    listing_id: UUID, decision: Literal["hide", "restore"], who: Staff, session: DbSession
) -> None:
    row = await marketplace.moderate(session, listing_id, action=decision, now=utcnow())
    await audit.record(
        session,
        action=f"listing.{decision}",
        entity_type="device_listing",
        entity_id=row.id,
        actor_user_id=who.user_id,
    )
    if decision == "hide":
        await flows.notify(
            session,
            row.business_id,
            "listing.hidden",
            dedupe=f"{row.id}:staff",
            listing_id=str(row.id),
        )
