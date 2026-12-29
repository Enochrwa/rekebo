"""Fleet API (S21, ADR-0040): organisations and their devices, spreadsheet import, group quotes
and department reports. A composition router; the rules are in the fleet module.

A shop sees an organisation's kind and district and the devices asked about, never a serial,
an IMEI or who keeps a device. Name and phone appear once the shop is chosen."""

from datetime import date, datetime, timedelta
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
from app.core.errors import AppError, Forbidden, NotFound
from app.core.idempotency import begin_idempotent
from app.db.rls import system_context
from app.db.session import DbSession
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.devices import service as devices
from app.modules.fleet import service as fleet
from app.modules.geo import service as geo
from app.modules.notifications import service as notifications
from app.workers import fleet as flows

router = APIRouter(tags=["fleet"])

LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$")]
IdemKey = Annotated[str, Header(alias="Idempotency-Key")]
Kind = Literal["school", "clinic", "ngo", "office"]
Role = Literal["admin", "manager", "viewer"]
RequestStatus = Literal["open", "awarded", "completed", "cancelled", "expired"]
LineStatus = Literal["pending", "done", "unrepairable", "confirmed", "cancelled"]
QuoteStatus = Literal["offered", "accepted", "declined", "withdrawn"]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Cell = Annotated[str, Field(max_length=200)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
Phone = Annotated[str, Field(min_length=6, max_length=20)]
Amount = Annotated[int, Field(ge=1, le=100_000_000)]

Managers = Annotated[BusinessPrincipal, Depends(require_membership("owner", "manager"))]
Sellers = Annotated[
    BusinessPrincipal, Depends(require_membership("owner", "manager", "technician"))
]
Moderators = Annotated[StaffPrincipal, Depends(require_permission("business.moderate"))]
StatsReader = Annotated[StaffPrincipal, Depends(require_permission("stats.read"))]


def _devices_ctx(request: Request) -> devices.DevicesContext:
    ctx: devices.DevicesContext = request.app.state.devices
    return ctx


DevicesCtx = Annotated[devices.DevicesContext, Depends(_devices_ctx)]


def _country(request: Request) -> str:
    return str(request.app.state.settings.default_country_code)


Country = Annotated[str, Depends(_country)]


# --- shapes ---------------------------------------------------------------------------------


class OrganisationIn(BaseModel):
    name: Name
    kind: Kind
    district_id: UUID
    contact_phone: Phone


class OrganisationPatch(BaseModel):
    name: Name | None = None
    kind: Kind | None = None
    district_id: UUID | None = None
    contact_phone: Phone | None = None


class OrganisationOut(BaseModel):
    id: UUID
    name: str
    kind: Kind
    district_id: UUID
    district_name: str | None
    contact_phone: str
    status: Literal["active", "closed"]
    verified: bool
    device_limit: int
    my_role: Role
    # How many group requests may run at once, and how many devices one may list.
    max_open_requests: int
    max_devices_per_request: int


class OrganisationMemberOut(BaseModel):
    user_id: UUID
    role: Role
    display_name: str | None
    phone_masked: str | None
    is_me: bool


class RoleIn(BaseModel):
    role: Role


class InviteIn(BaseModel):
    phone: Phone
    role: Role


class OrganisationInvitationOut(BaseModel):
    id: UUID
    phone_masked: str
    role: Role
    expires_at: datetime


class MyOrgInvitationOut(BaseModel):
    id: UUID
    organisation_id: UUID
    organisation_name: str
    role: Role
    expires_at: datetime


class DepartmentIn(BaseModel):
    name: Short


class DepartmentOut(BaseModel):
    id: UUID
    name: str


class FleetDeviceIn(BaseModel):
    category_id: UUID
    model_id: UUID | None = None
    brand: str | None = Field(default=None, max_length=40)
    model_name: str | None = Field(default=None, max_length=60)
    serial: str | None = Field(default=None, max_length=40)
    imei: str | None = Field(default=None, max_length=24)
    asset_tag: str | None = Field(default=None, max_length=40)
    department_id: UUID | None = None
    custodian: str | None = Field(default=None, max_length=60)
    acquired_on: date | None = None
    price_amount: int | None = Field(default=None, ge=0, le=1_000_000_000)


class FleetDevicePatch(BaseModel):
    """Only the fields present are changed; null clears one."""

    department_id: UUID | None = None
    asset_tag: str | None = Field(default=None, max_length=40)
    custodian: str | None = Field(default=None, max_length=60)


class FleetDeviceOut(BaseModel):
    id: UUID
    category_id: UUID
    category_name: str
    brand: str | None
    model_name: str | None
    status: str
    asset_tag: str | None
    department_id: UUID | None
    custodian: str | None
    acquired_on: date | None
    price_amount: int | None
    in_request: bool
    repairs: int
    last_repair_at: datetime | None
    passport_code: str


class FleetDevicePage(BaseModel):
    items: list[FleetDeviceOut]
    next_cursor: str | None = None
    total: int


class DisposeDeviceIn(BaseModel):
    reason: Literal["recycled", "discarded", "lost", "other"]


class ReleaseOut(BaseModel):
    code: str
    expires_at: datetime


class ReceiveIn(BaseModel):
    code: Annotated[str, Field(min_length=6, max_length=24)]
    department_id: UUID | None = None
    asset_tag: str | None = Field(default=None, max_length=40)


class ImportRowIn(BaseModel):
    category: Cell = ""
    brand: Cell = ""
    model: Cell = ""
    serial: Cell = ""
    imei: Cell = ""
    asset_tag: Cell = ""
    department: Cell = ""
    custodian: Cell = ""
    acquired_on: Cell = ""
    price: Cell = ""


class ImportIn(BaseModel):
    rows: list[ImportRowIn] = Field(min_length=1, max_length=500)
    dry_run: bool = True
    skip_invalid: bool = False


class ImportErrorOut(BaseModel):
    row: int
    field: str
    code: str


class ImportOut(BaseModel):
    dry_run: bool
    total: int
    created: int
    departments_added: list[str]
    errors: list[ImportErrorOut]


class FleetLineIn(BaseModel):
    device_id: UUID
    problem: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]


class GroupRequestIn(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=80)]
    note: Note = ""
    district_id: UUID | None = None
    lines: list[FleetLineIn] = Field(min_length=1, max_length=100)


class FleetLineOut(BaseModel):
    id: UUID
    device_id: UUID | None
    category_name: str
    brand: str | None
    model_name: str | None
    problem: str
    status: LineStatus
    shop_note: str
    done_at: datetime | None
    confirmed_at: datetime | None


class ShopCardOut(BaseModel):
    business_id: UUID
    slug: str
    name: str
    verification_tier: str
    area_name: str | None
    contact_phone: str | None
    whatsapp_phone: str | None


class QuoteLineOut(BaseModel):
    line_id: UUID
    amount: int | None


class GroupQuoteOut(BaseModel):
    id: UUID
    shop: ShopCardOut | None
    total: int
    currency: str
    days: int
    warranty_days: int
    note: str
    status: QuoteStatus
    priced_devices: int
    lines: list[QuoteLineOut]


class GroupRequestOut(BaseModel):
    id: UUID
    organisation_id: UUID
    title: str
    note: str
    district_id: UUID
    district_name: str | None
    status: RequestStatus
    created_at: datetime
    expires_at: datetime
    lines: list[FleetLineOut]
    quotes: list[GroupQuoteOut]
    accepted_quote_id: UUID | None


class GroupRequestPage(BaseModel):
    items: list[GroupRequestOut]
    next_cursor: str | None = None


class FleetConfirmIn(BaseModel):
    line_ids: list[UUID] = Field(min_length=1, max_length=100)
    agree: bool


class ShopFleetRequestOut(BaseModel):
    id: UUID
    status: RequestStatus
    title: str
    note: str
    organisation_kind: Kind
    district_name: str | None
    created_at: datetime
    expires_at: datetime
    lines: list[FleetLineOut]
    my_quote: GroupQuoteOut | None
    # Only once this shop has been chosen.
    organisation_name: str | None
    organisation_phone: str | None


class ShopFleetRequestPage(BaseModel):
    items: list[ShopFleetRequestOut]
    next_cursor: str | None = None
    can_quote: bool


class QuoteIn(BaseModel):
    lines: list[QuoteLineOut] = Field(min_length=1, max_length=100)
    days: int = Field(ge=1, le=90)
    warranty_days: int = Field(default=0, ge=0, le=730)
    note: Note = ""


class LineDoneIn(BaseModel):
    outcome: Literal["done", "unrepairable"]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""


class GroupOut(BaseModel):
    id: UUID | None
    name: str | None
    devices: int
    disposed: int
    in_request: int
    repairs: int
    spend: int


class FleetReportOut(BaseModel):
    since: date
    until: date
    currency: str = "RWF"
    total: GroupOut
    departments: list[GroupOut]
    categories: list[GroupOut]
    watch: list[FleetDeviceOut]


class CsvOut(BaseModel):
    filename: str
    csv: str


class StaffOrganisationOut(BaseModel):
    id: UUID
    name: str
    kind: Kind
    district_name: str | None
    contact_phone: str
    status: Literal["active", "closed"]
    verified: bool
    device_limit: int
    devices: int
    created_at: datetime


class StaffOrganisationPage(BaseModel):
    items: list[StaffOrganisationOut]
    next_cursor: str | None = None


class VerifyOrganisationIn(BaseModel):
    verified: bool


class DeviceLimitIn(BaseModel):
    limit: int = Field(ge=1, le=5000)


class FleetNumbersOut(BaseModel):
    organisations: int
    verified: int
    with_devices: int
    devices: int
    with_completed_work: int


# --- mapping --------------------------------------------------------------------------------


async def _category_names(session: AsyncSession, ids: list[UUID], lang: str) -> dict[UUID, str]:
    return {
        c.id: catalog.category_name(c, lang)
        for c in await catalog.get_categories(session, list(set(ids)))
    }


async def _district_names(session: AsyncSession, ids: list[UUID], lang: str) -> dict[UUID, str]:
    out = {}
    for district_id in set(ids):
        area = await geo.get_area(session, district_id)
        if area:
            out[district_id] = geo.area_name(area, lang)
    return out


async def _district(session: AsyncSession, district_id: UUID) -> None:
    area = await geo.get_area(session, district_id)
    if area is None or area.level != "district":
        raise AppError("fleet.district_invalid", status=422, title="Choose a district")


async def _organisation_out(
    session: AsyncSession, org: Any, role: str, lang: str
) -> OrganisationOut:
    names = await _district_names(session, [org.district_id], lang)
    verified = org.verified_at is not None
    limits = fleet.request_limits(verified)
    return OrganisationOut(
        id=org.id,
        name=org.name,
        kind=org.kind,
        district_id=org.district_id,
        district_name=names.get(org.district_id),
        contact_phone=org.contact_phone,
        status=org.status,
        verified=verified,
        device_limit=org.device_limit,
        my_role=role,
        max_open_requests=limits.requests,
        max_devices_per_request=limits.lines,
    )


async def _device_outs(session: AsyncSession, rows: list[Any], lang: str) -> list[FleetDeviceOut]:
    names = await _category_names(session, [r.device.category_id for r in rows], lang)
    return [
        FleetDeviceOut(
            id=r.device.id,
            category_id=r.device.category_id,
            category_name=names.get(r.device.category_id, ""),
            brand=r.device.brand,
            model_name=r.device.model_name,
            status=r.device.status,
            asset_tag=r.meta.asset_tag if r.meta else None,
            department_id=r.meta.department_id if r.meta else None,
            custodian=r.meta.custodian if r.meta else None,
            acquired_on=r.ownership.acquired_on,
            price_amount=r.ownership.price_amount,
            in_request=r.in_request,
            repairs=r.repairs,
            last_repair_at=r.last_repair_at,
            passport_code=r.device.public_code,
        )
        for r in rows
    ]


def _line_outs(view: Any, names: dict[UUID, str], *, ids: bool) -> list[FleetLineOut]:
    return [
        FleetLineOut(
            id=line.row.id,
            device_id=line.row.device_id if ids else None,
            category_name=names.get(line.row.category_id, ""),
            brand=line.brand,
            model_name=line.model_name,
            problem=line.row.problem,
            status=line.row.status,
            shop_note=line.row.shop_note,
            done_at=line.row.done_at,
            confirmed_at=line.row.confirmed_at,
        )
        for line in view.lines
    ]


def _quote_out(quote: Any, shop: dict[str, Any] | None) -> GroupQuoteOut:
    return GroupQuoteOut(
        id=quote.row.id,
        shop=ShopCardOut(
            business_id=shop["id"],
            **{k: shop[k] for k in ShopCardOut.model_fields if k != "business_id"},
        )
        if shop
        else None,
        total=quote.row.total,
        currency=quote.row.currency,
        days=quote.row.days,
        warranty_days=quote.row.warranty_days,
        note=quote.row.note,
        status=quote.row.status,
        priced_devices=sum(a is not None for a in quote.amounts.values()),
        lines=[QuoteLineOut(line_id=k, amount=v) for k, v in quote.amounts.items()],
    )


async def _request_outs(
    session: AsyncSession, ctx: businesses.BusinessContext, views: list[Any], lang: str
) -> list[GroupRequestOut]:
    names = await _category_names(
        session, [line.row.category_id for v in views for line in v.lines], lang
    )
    districts = await _district_names(session, [v.row.district_id for v in views], lang)
    shops = await businesses.public_summaries(
        session,
        ctx,
        list({q.row.business_id for v in views for q in v.quotes}),
        lang=lang,
    )
    out = []
    for view in views:
        quotes = [
            _quote_out(q, shops.get(q.row.business_id))
            for q in view.quotes
            if q.row.status != "withdrawn"
        ]
        out.append(
            GroupRequestOut(
                id=view.row.id,
                organisation_id=view.row.organization_id,
                title=view.row.title,
                note=view.row.note,
                district_id=view.row.district_id,
                district_name=districts.get(view.row.district_id),
                status=view.row.status,
                created_at=view.row.created_at,
                expires_at=view.row.expires_at,
                lines=_line_outs(view, names, ids=True),
                quotes=quotes,
                accepted_quote_id=view.row.accepted_quote_id,
            )
        )
    return out


async def _request_out(
    session: AsyncSession,
    ctx: businesses.BusinessContext,
    organisation_id: UUID,
    user_id: UUID,
    request_id: UUID,
    lang: str,
) -> GroupRequestOut:
    view = await fleet.request_view(
        session, organisation_id=organisation_id, user_id=user_id, request_id=request_id
    )
    (out,) = await _request_outs(session, ctx, [view], lang)
    return out


async def _shop_outs(
    session: AsyncSession, views: list[Any], lang: str
) -> list[ShopFleetRequestOut]:
    names = await _category_names(
        session, [line.row.category_id for v in views for line in v.lines], lang
    )
    districts = await _district_names(session, [v.row.district_id for v in views], lang)
    out = []
    for view in views:
        mine = next((q for q in view.quotes if q.row.status != "withdrawn"), None)
        won = mine is not None and mine.row.status == "accepted"
        lines = _line_outs(view, names, ids=False)
        # Once it is decided, how the work goes is between the organisation and its shop.
        if view.row.status != "open" and not won:
            hidden = {"status": "pending", "shop_note": "", "done_at": None, "confirmed_at": None}
            lines = [line.model_copy(update=hidden) for line in lines]
        out.append(
            ShopFleetRequestOut(
                id=view.row.id,
                status=view.row.status,
                title=view.row.title,
                note=view.row.note,
                organisation_kind=view.organisation.kind,
                district_name=districts.get(view.row.district_id),
                created_at=view.row.created_at,
                expires_at=view.row.expires_at,
                lines=lines,
                my_quote=_quote_out(mine, None) if mine else None,
                organisation_name=view.organisation.name if won else None,
                organisation_phone=view.organisation.contact_phone if won else None,
            )
        )
    return out


async def _shop_out(
    session: AsyncSession, business_id: UUID, request_id: UUID, lang: str
) -> ShopFleetRequestOut:
    shop = await flows.shop_of(session, business_id)
    view = await fleet.shop_view(session, shop, request_id, now=utcnow())
    # A shop that may not quote sees only work it has already won.
    if not any(q.row.status == "accepted" for q in view.quotes):
        found = await businesses.get_business(session, business_id)
        if found.status != "active" or found.verification_tier not in flows.QUOTING_TIERS:
            raise NotFound("fleet.request_not_found")
    (out,) = await _shop_outs(session, [view], lang)
    return out


async def _quoting_shop(session: AsyncSession, business_id: UUID) -> fleet.Shop:
    shop = await businesses.get_business(session, business_id)
    if shop.status != "active":
        raise AppError("business.not_active", status=409, title="This shop is not active")
    if shop.verification_tier not in flows.QUOTING_TIERS:
        raise Forbidden("fleet.verification_required")
    return await flows.shop_of(session, business_id)


# --- organisations --------------------------------------------------------------------------


@router.post("/organizations", status_code=201, response_model=OrganisationOut)
async def create_organisation(
    body: OrganisationIn,
    principal: CurrentPrincipal,
    session: DbSession,
    country: Country,
    response: Response,
    key: IdemKey,
    lang: LangQ = "rw",
) -> object:
    handle = await begin_idempotent(
        session,
        key=key,
        principal=f"u:{principal.user_id}",
        fingerprint=f"organisation:{body.model_dump_json()}",
    )
    if handle.replay:
        response.status_code = handle.replay.status_code
        return handle.replay.body
    await _district(session, body.district_id)
    org = await fleet.create(
        session,
        user_id=principal.user_id,
        default_country=country,
        now=utcnow(),
        **body.model_dump(),
    )
    out = await _organisation_out(session, org, "admin", lang)
    await handle.complete(201, out.model_dump(mode="json"))
    return out


@router.get("/me/organizations", response_model=list[OrganisationOut])
async def my_organisations(
    principal: CurrentPrincipal, session: DbSession, lang: LangQ = "rw"
) -> list[OrganisationOut]:
    return [
        await _organisation_out(session, org, role, lang)
        for org, role in await fleet.mine(session, principal.user_id)
    ]


@router.get("/organizations/{organization_id}", response_model=OrganisationOut)
async def organisation(
    organization_id: UUID,
    principal: CurrentPrincipal,
    session: DbSession,
    lang: LangQ = "rw",
) -> OrganisationOut:
    org, role = await fleet.require(session, organization_id, principal.user_id)
    return await _organisation_out(session, org, role, lang)


@router.patch("/organizations/{organization_id}", response_model=OrganisationOut)
async def update_organisation(
    organization_id: UUID,
    body: OrganisationPatch,
    principal: CurrentPrincipal,
    session: DbSession,
    country: Country,
    lang: LangQ = "rw",
) -> OrganisationOut:
    changes = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    if "district_id" in changes:
        await _district(session, changes["district_id"])
    org = await fleet.update(
        session,
        organisation_id=organization_id,
        user_id=principal.user_id,
        changes=changes,
        default_country=country,
    )
    return await _organisation_out(session, org, "admin", lang)


@router.post("/organizations/{organization_id}/close", status_code=204)
async def close_organisation(
    organization_id: UUID, principal: CurrentPrincipal, session: DbSession
) -> None:
    await fleet.close(session, organisation_id=organization_id, user_id=principal.user_id)


@router.get("/organizations/{organization_id}/members", response_model=list[OrganisationMemberOut])
async def members(organization_id: UUID, principal: CurrentPrincipal, session: DbSession) -> object:
    return await fleet.list_members(
        session, organisation_id=organization_id, user_id=principal.user_id
    )


@router.patch("/organizations/{organization_id}/members/{user_id}", status_code=204)
async def change_member_role(
    organization_id: UUID,
    user_id: UUID,
    body: RoleIn,
    principal: CurrentPrincipal,
    session: DbSession,
) -> None:
    await fleet.change_role(
        session,
        organisation_id=organization_id,
        user_id=principal.user_id,
        target=user_id,
        role=body.role,
    )


@router.delete("/organizations/{organization_id}/members/{user_id}", status_code=204)
async def remove_member(
    organization_id: UUID, user_id: UUID, principal: CurrentPrincipal, session: DbSession
) -> None:
    await fleet.remove_member(
        session, organisation_id=organization_id, user_id=principal.user_id, target=user_id
    )


@router.get(
    "/organizations/{organization_id}/invitations", response_model=list[OrganisationInvitationOut]
)
async def invitations(
    organization_id: UUID, principal: CurrentPrincipal, session: DbSession
) -> object:
    return await fleet.invitations(
        session, organisation_id=organization_id, user_id=principal.user_id, now=utcnow()
    )


@router.post("/organizations/{organization_id}/invitations", status_code=204)
async def invite(
    organization_id: UUID,
    body: InviteIn,
    principal: CurrentPrincipal,
    session: DbSession,
    country: Country,
) -> None:
    row, invitee = await fleet.invite(
        session,
        organisation_id=organization_id,
        user_id=principal.user_id,
        phone=body.phone,
        role=body.role,
        default_country=country,
        now=utcnow(),
    )
    if invitee:
        async with system_context(session):
            await notifications.notify_in_app(
                session,
                user_id=invitee,
                kind="fleet.invited",
                params={"organization_id": str(organization_id)},
                dedupe_key=f"fleet.invited:{row.id}",
            )


@router.delete("/organizations/{organization_id}/invitations/{invitation_id}", status_code=204)
async def revoke_invitation(
    organization_id: UUID,
    invitation_id: UUID,
    principal: CurrentPrincipal,
    session: DbSession,
) -> None:
    await fleet.revoke_invitation(
        session,
        organisation_id=organization_id,
        user_id=principal.user_id,
        invitation_id=invitation_id,
        now=utcnow(),
    )


@router.get("/me/organization-invitations", response_model=list[MyOrgInvitationOut])
async def my_invitations(principal: CurrentPrincipal, session: DbSession) -> object:
    return await fleet.my_invitations(session, user_id=principal.user_id, now=utcnow())


@router.post("/me/organization-invitations/{invitation_id}/accept", status_code=204)
async def accept_invitation(
    invitation_id: UUID, principal: CurrentPrincipal, session: DbSession
) -> None:
    await fleet.accept_invitation(
        session, user_id=principal.user_id, invitation_id=invitation_id, now=utcnow()
    )


@router.post("/me/organization-invitations/{invitation_id}/decline", status_code=204)
async def decline_invitation(
    invitation_id: UUID, principal: CurrentPrincipal, session: DbSession
) -> None:
    await fleet.decline_invitation(
        session, user_id=principal.user_id, invitation_id=invitation_id, now=utcnow()
    )


@router.get("/organizations/{organization_id}/departments", response_model=list[DepartmentOut])
async def departments(
    organization_id: UUID, principal: CurrentPrincipal, session: DbSession
) -> list[DepartmentOut]:
    rows = await fleet.departments(
        session, organisation_id=organization_id, user_id=principal.user_id
    )
    return [DepartmentOut(id=d.id, name=d.name) for d in rows]


@router.post(
    "/organizations/{organization_id}/departments",
    status_code=201,
    response_model=DepartmentOut,
)
async def add_department(
    organization_id: UUID, body: DepartmentIn, principal: CurrentPrincipal, session: DbSession
) -> DepartmentOut:
    row = await fleet.add_department(
        session, organisation_id=organization_id, user_id=principal.user_id, name=body.name
    )
    return DepartmentOut(id=row.id, name=row.name)


@router.patch(
    "/organizations/{organization_id}/departments/{department_id}", response_model=DepartmentOut
)
async def rename_department(
    organization_id: UUID,
    department_id: UUID,
    body: DepartmentIn,
    principal: CurrentPrincipal,
    session: DbSession,
) -> DepartmentOut:
    row = await fleet.rename_department(
        session,
        organisation_id=organization_id,
        user_id=principal.user_id,
        department_id=department_id,
        name=body.name,
    )
    return DepartmentOut(id=row.id, name=row.name)


@router.delete("/organizations/{organization_id}/departments/{department_id}", status_code=204)
async def remove_department(
    organization_id: UUID,
    department_id: UUID,
    principal: CurrentPrincipal,
    session: DbSession,
) -> None:
    await fleet.remove_department(
        session,
        organisation_id=organization_id,
        user_id=principal.user_id,
        department_id=department_id,
    )


# --- devices --------------------------------------------------------------------------------


@router.get("/organizations/{organization_id}/devices", response_model=FleetDevicePage)
async def fleet_devices(
    organization_id: UUID,
    principal: CurrentPrincipal,
    session: DbSession,
    department_id: UUID | None = None,
    q: Annotated[str | None, Query(max_length=60)] = None,
    device_status: Annotated[Literal["active", "disposed"] | None, Query(alias="status")] = None,
    before: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    lang: LangQ = "rw",
) -> FleetDevicePage:
    rows = await fleet.device_rows(
        session, organisation_id=organization_id, user_id=principal.user_id
    )
    needle = (q or "").strip().casefold()
    if department_id:
        rows = [r for r in rows if r.meta and r.meta.department_id == department_id]
    if device_status:
        rows = [r for r in rows if r.device.status == device_status]
    if needle:
        rows = [
            r
            for r in rows
            if needle
            in " ".join(
                filter(
                    None,
                    (
                        r.device.brand,
                        r.device.model_name,
                        r.meta.asset_tag if r.meta else None,
                        r.meta.custodian if r.meta else None,
                    ),
                )
            ).casefold()
        ]
    total = len(rows)
    if before:
        rows = [r for r in rows if r.device.id < before]
    page = rows[:limit]
    return FleetDevicePage(
        items=await _device_outs(session, page, lang),
        next_cursor=str(page[-1].device.id) if len(rows) > limit else None,
        total=total,
    )


@router.post("/organizations/{organization_id}/devices", status_code=201)
async def add_fleet_device(
    organization_id: UUID,
    body: FleetDeviceIn,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: DevicesCtx,
    response: Response,
    key: IdemKey,
) -> dict[str, str]:
    handle = await begin_idempotent(
        session,
        key=key,
        principal=f"u:{principal.user_id}",
        # Hashed, never stored: the body may hold an IMEI.
        fingerprint=f"fleet-device:{organization_id}:{body.model_dump_json()}",
    )
    if handle.replay:
        response.status_code = handle.replay.status_code
        return dict(handle.replay.body)
    category = (await catalog.require_active(session, [body.category_id]))[0]
    if category.kind != "device":
        raise AppError("device.category_invalid", status=422, title="Not a kind of device")
    device = await fleet.add_device(
        session,
        ctx,
        organisation_id=organization_id,
        user_id=principal.user_id,
        category_id=category.id,
        data=body.model_dump(exclude={"category_id"}),
        now=utcnow(),
    )
    out = {"id": str(device.id)}
    await handle.complete(201, out)
    return out


@router.patch("/organizations/{organization_id}/devices/{device_id}", status_code=204)
async def update_fleet_device(
    organization_id: UUID,
    device_id: UUID,
    body: FleetDevicePatch,
    principal: CurrentPrincipal,
    session: DbSession,
) -> None:
    await fleet.update_device(
        session,
        organisation_id=organization_id,
        user_id=principal.user_id,
        device_id=device_id,
        changes=body.model_dump(exclude_unset=True),
    )


@router.post("/organizations/{organization_id}/devices/{device_id}/dispose", status_code=204)
async def dispose_fleet_device(
    organization_id: UUID,
    device_id: UUID,
    body: DisposeDeviceIn,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: DevicesCtx,
) -> None:
    await fleet.dispose_device(
        session,
        ctx,
        organisation_id=organization_id,
        user_id=principal.user_id,
        device_id=device_id,
        reason=body.reason,
        now=utcnow(),
    )


@router.post(
    "/organizations/{organization_id}/devices/{device_id}/transfer", response_model=ReleaseOut
)
async def release_fleet_device(
    organization_id: UUID,
    device_id: UUID,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: DevicesCtx,
) -> ReleaseOut:
    code, expires_at = await fleet.release_device(
        session,
        ctx,
        organisation_id=organization_id,
        user_id=principal.user_id,
        device_id=device_id,
        now=utcnow(),
    )
    return ReleaseOut(code=code, expires_at=expires_at)


@router.post("/organizations/{organization_id}/devices/receive", status_code=201)
async def receive_fleet_device(
    organization_id: UUID,
    body: ReceiveIn,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: DevicesCtx,
) -> dict[str, str]:
    device_id = await fleet.receive_device(
        session,
        ctx,
        organisation_id=organization_id,
        user_id=principal.user_id,
        code=body.code,
        department_id=body.department_id,
        asset_tag=(body.asset_tag or "").strip() or None,
        now=utcnow(),
    )
    return {"id": str(device_id)}


@router.post("/organizations/{organization_id}/imports", response_model=ImportOut)
async def import_fleet_devices(
    organization_id: UUID,
    body: ImportIn,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: DevicesCtx,
    key: IdemKey,
) -> object:
    handle = await begin_idempotent(
        session,
        key=key,
        principal=f"u:{principal.user_id}",
        fingerprint=f"fleet-import:{organization_id}:{body.model_dump_json()}",
    )
    if handle.replay:
        return handle.replay.body
    result = await fleet.import_devices(
        session,
        ctx,
        organisation_id=organization_id,
        user_id=principal.user_id,
        rows=[fleet.ImportRow(**r.model_dump()) for r in body.rows],
        dry_run=body.dry_run,
        skip_invalid=body.skip_invalid,
        now=utcnow(),
    )
    out = ImportOut(
        dry_run=result.dry_run,
        total=result.total,
        created=result.created,
        departments_added=result.departments_added,
        errors=[ImportErrorOut(row=e.row, field=e.field, code=e.code) for e in result.errors],
    )
    await handle.complete(200, out.model_dump(mode="json"))
    return out


# --- group quotes: the organisation ---------------------------------------------------------


@router.post(
    "/organizations/{organization_id}/requests", status_code=201, response_model=GroupRequestOut
)
async def create_group_request(
    organization_id: UUID,
    body: GroupRequestIn,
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
        fingerprint=f"fleet-request:{organization_id}:{body.model_dump_json()}",
    )
    if handle.replay:
        response.status_code = handle.replay.status_code
        return handle.replay.body
    if body.district_id:
        await _district(session, body.district_id)
    row = await fleet.create_request(
        session,
        organisation_id=organization_id,
        user_id=principal.user_id,
        title=body.title,
        note=body.note,
        district_id=body.district_id,
        items=[fleet.Item(x.device_id, x.problem) for x in body.lines],
        now=utcnow(),
    )
    out = await _request_out(session, ctx, organization_id, principal.user_id, row.id, lang)
    categories = await devices.categories_of(session, [x.device_id for x in body.lines])
    await flows.announce(
        session,
        request_id=row.id,
        category_ids=list(categories.values()),
        district_id=row.district_id,
        author_user_id=principal.user_id,
    )
    await handle.complete(201, out.model_dump(mode="json"))
    return out


@router.get("/organizations/{organization_id}/requests", response_model=GroupRequestPage)
async def group_requests(
    organization_id: UUID,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: BusinessCtx,
    before: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=30)] = 20,
    lang: LangQ = "rw",
) -> GroupRequestPage:
    found = await fleet.my_requests(
        session,
        organisation_id=organization_id,
        user_id=principal.user_id,
        before=before,
        limit=limit,
    )
    return GroupRequestPage(
        items=await _request_outs(session, ctx, found.items, lang),
        next_cursor=found.next_cursor,
    )


@router.get(
    "/organizations/{organization_id}/requests/{request_id}", response_model=GroupRequestOut
)
async def group_request(
    organization_id: UUID,
    request_id: UUID,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> GroupRequestOut:
    return await _request_out(session, ctx, organization_id, principal.user_id, request_id, lang)


@router.post(
    "/organizations/{organization_id}/requests/{request_id}/cancel",
    response_model=GroupRequestOut,
)
async def cancel_group_request(
    organization_id: UUID,
    request_id: UUID,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> GroupRequestOut:
    told = await fleet.cancel_request(
        session,
        organisation_id=organization_id,
        user_id=principal.user_id,
        request_id=request_id,
        now=utcnow(),
    )
    for business_id in told:
        await flows.tell_shop(
            session,
            business_id,
            "fleet.shop_closed",
            request_id,
            dedupe=f"{request_id}:{business_id}",
        )
    return await _request_out(session, ctx, organization_id, principal.user_id, request_id, lang)


@router.post(
    "/organizations/{organization_id}/requests/{request_id}/quotes/{quote_id}/award",
    response_model=GroupRequestOut,
)
async def award_group_quote(
    organization_id: UUID,
    request_id: UUID,
    quote_id: UUID,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> GroupRequestOut:
    view = await fleet.request_view(
        session, organisation_id=organization_id, user_id=principal.user_id, request_id=request_id
    )
    offered = next((q for q in view.quotes if q.row.id == quote_id), None)
    if offered is not None:
        await flows.check_award(session, offered.row.business_id, organization_id)
    chosen, lost = await fleet.award(
        session,
        organisation_id=organization_id,
        user_id=principal.user_id,
        request_id=request_id,
        quote_id=quote_id,
        now=utcnow(),
    )
    await flows.tell_shop(session, chosen, "fleet.shop_awarded", request_id, dedupe=str(quote_id))
    for business_id in lost:
        await flows.tell_shop(
            session,
            business_id,
            "fleet.shop_closed",
            request_id,
            dedupe=f"{request_id}:{business_id}",
        )
    return await _request_out(session, ctx, organization_id, principal.user_id, request_id, lang)


@router.post(
    "/organizations/{organization_id}/requests/{request_id}/confirm",
    response_model=GroupRequestOut,
)
async def confirm_group_work(
    organization_id: UUID,
    request_id: UUID,
    body: FleetConfirmIn,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: BusinessCtx,
    devices_ctx: DevicesCtx,
    lang: LangQ = "rw",
) -> GroupRequestOut:
    now = utcnow()
    work, business_id, _ = await fleet.confirm_lines(
        session,
        organisation_id=organization_id,
        user_id=principal.user_id,
        request_id=request_id,
        line_ids=body.line_ids,
        agree=body.agree,
        now=now,
    )
    await flows.record_work(session, devices_ctx, work, now=now)
    await flows.tell_shop(
        session,
        business_id,
        "fleet.shop_confirmed" if body.agree else "fleet.shop_rejected",
        request_id,
        dedupe=f"{request_id}:{now.isoformat()}",
    )
    return await _request_out(session, ctx, organization_id, principal.user_id, request_id, lang)


# --- group quotes: the shop -----------------------------------------------------------------


@router.get("/businesses/{business_id}/fleet-requests", response_model=ShopFleetRequestPage)
async def shop_requests(
    business_id: UUID,
    principal: Sellers,
    session: DbSession,
    view: Literal["open", "answered", "won"] = "open",
    before: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=30)] = 20,
    lang: LangQ = "rw",
) -> ShopFleetRequestPage:
    shop = await businesses.get_business(session, business_id)
    can_quote = shop.status == "active" and shop.verification_tier in flows.QUOTING_TIERS
    if not can_quote and view == "open":
        return ShopFleetRequestPage(items=[], can_quote=False)
    found = await fleet.board(
        session,
        await flows.shop_of(session, business_id),
        view=view,
        before=before,
        limit=limit,
        now=utcnow(),
    )
    return ShopFleetRequestPage(
        items=await _shop_outs(session, found.items, lang),
        next_cursor=found.next_cursor,
        can_quote=can_quote,
    )


@router.get(
    "/businesses/{business_id}/fleet-requests/{request_id}", response_model=ShopFleetRequestOut
)
async def shop_request(
    business_id: UUID,
    request_id: UUID,
    principal: Sellers,
    session: DbSession,
    lang: LangQ = "rw",
) -> ShopFleetRequestOut:
    return await _shop_out(session, business_id, request_id, lang)


@router.put(
    "/businesses/{business_id}/fleet-requests/{request_id}/quote",
    response_model=ShopFleetRequestOut,
)
async def quote_group_request(
    business_id: UUID,
    request_id: UUID,
    body: QuoteIn,
    principal: Managers,
    session: DbSession,
    lang: LangQ = "rw",
) -> ShopFleetRequestOut:
    shop = await _quoting_shop(session, business_id)
    amounts = {x.line_id: x.amount for x in body.lines}
    if len(amounts) != len(body.lines):
        raise AppError("fleet.quote_incomplete", status=422, title="Answer every device once")
    if any(a is not None and a < 1 for a in amounts.values()):
        raise AppError("fleet.quote_empty", status=422, title="An amount must be above zero")
    quote, created = await fleet.offer_quote(
        session,
        shop,
        request_id=request_id,
        user_id=principal.user_id,
        amounts=amounts,
        days=body.days,
        warranty_days=body.warranty_days,
        note=body.note,
        now=utcnow(),
    )
    out = await _shop_out(session, business_id, request_id, lang)
    if created:
        view_org = await fleet.organisation_of(session, request_id)
        await flows.tell_organisation(
            session, view_org, "fleet.quote_new", request_id, dedupe=str(quote.id)
        )
    return out


@router.delete("/businesses/{business_id}/fleet-requests/{request_id}/quote", status_code=204)
async def withdraw_group_quote(
    business_id: UUID, request_id: UUID, principal: Managers, session: DbSession
) -> None:
    await fleet.withdraw_quote(session, business_id, request_id)


@router.post(
    "/businesses/{business_id}/fleet-requests/{request_id}/lines/{line_id}",
    response_model=ShopFleetRequestOut,
)
async def report_group_line(
    business_id: UUID,
    request_id: UUID,
    line_id: UUID,
    body: LineDoneIn,
    principal: Sellers,
    session: DbSession,
    lang: LangQ = "rw",
) -> ShopFleetRequestOut:
    if (await businesses.get_business(session, business_id)).status != "active":
        raise AppError("business.not_active", status=409, title="This shop is not active")
    row, _ = await fleet.mark_line(
        session,
        business_id=business_id,
        request_id=request_id,
        line_id=line_id,
        done=body.outcome == "done",
        note=body.note,
        now=utcnow(),
    )
    out = await _shop_out(session, business_id, request_id, lang)
    # One notice a day per request, however many devices are reported.
    await flows.tell_organisation(
        session,
        row.organization_id,
        "fleet.line_done",
        request_id,
        dedupe=f"{request_id}:{utcnow().date().isoformat()}",
    )
    return out


# --- reports --------------------------------------------------------------------------------


def _range(since: date | None, until: date | None) -> tuple[date, date]:
    end = until or utcnow().date()
    start = since or end - timedelta(days=365)
    if start > end or (end - start).days > 1100:
        raise AppError("fleet.period_invalid", status=422, title="Check the dates")
    return start, end


@router.get("/organizations/{organization_id}/report", response_model=FleetReportOut)
async def department_report(
    organization_id: UUID,
    principal: CurrentPrincipal,
    session: DbSession,
    since: date | None = None,
    until: date | None = None,
    lang: LangQ = "rw",
) -> FleetReportOut:
    start, end = _range(since, until)
    data = await fleet.report(
        session,
        organisation_id=organization_id,
        user_id=principal.user_id,
        since=start,
        until=end,
    )
    departments_named = {
        d.id: d.name
        for d in await fleet.departments(
            session, organisation_id=organization_id, user_id=principal.user_id
        )
    }
    categories = await _category_names(session, [g.key for g in data.categories if g.key], lang)

    def group(g: Any, names: dict[UUID, str]) -> GroupOut:
        return GroupOut(
            id=g.key,
            name=names.get(g.key) if g.key else None,
            devices=g.devices,
            disposed=g.disposed,
            in_request=g.in_request,
            repairs=g.repairs,
            spend=g.spend,
        )

    return FleetReportOut(
        since=start,
        until=end,
        total=group(data.total, {}),
        departments=[group(g, departments_named) for g in data.departments],
        categories=[group(g, categories) for g in data.categories],
        watch=await _device_outs(session, data.watch, lang),
    )


@router.get("/organizations/{organization_id}/export", response_model=CsvOut)
async def export_fleet(
    organization_id: UUID,
    principal: CurrentPrincipal,
    session: DbSession,
    kind: Literal["devices", "departments"] = "devices",
    since: date | None = None,
    until: date | None = None,
    lang: LangQ = "rw",
) -> CsvOut:
    start, end = _range(since, until)
    departments_named = {
        d.id: d.name
        for d in await fleet.departments(
            session, organisation_id=organization_id, user_id=principal.user_id
        )
    }
    if kind == "devices":
        rows = await fleet.device_rows(
            session, organisation_id=organization_id, user_id=principal.user_id
        )
        categories = await _category_names(session, [r.device.category_id for r in rows], lang)
        text = fleet.devices_csv(rows, categories, departments_named)
    else:
        data = await fleet.report(
            session,
            organisation_id=organization_id,
            user_id=principal.user_id,
            since=start,
            until=end,
        )
        text = fleet.report_csv(data, departments_named, none_label="-")
    return CsvOut(filename=f"rekebo-{kind}-{end.isoformat()}.csv", csv=text)


# --- staff ----------------------------------------------------------------------------------


async def _staff_outs(
    session: AsyncSession, rows: list[tuple[Any, int]], lang: str
) -> list[StaffOrganisationOut]:
    names = await _district_names(session, [o.district_id for o, _ in rows], lang)
    return [
        StaffOrganisationOut(
            id=o.id,
            name=o.name,
            kind=o.kind,
            district_name=names.get(o.district_id),
            contact_phone=o.contact_phone,
            status=o.status,
            verified=o.verified_at is not None,
            device_limit=o.device_limit,
            devices=n,
            created_at=o.created_at,
        )
        for o, n in rows
    ]


@router.get("/admin/organizations", response_model=StaffOrganisationPage)
async def staff_organisations(
    principal: Moderators,
    session: DbSession,
    unverified: bool = False,
    before: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 30,
    lang: LangQ = "en",
) -> StaffOrganisationPage:
    rows = await fleet.search(session, unverified_only=unverified, before=before, limit=limit)
    return StaffOrganisationPage(
        items=await _staff_outs(session, rows, lang),
        next_cursor=str(rows[-1][0].id) if len(rows) == limit else None,
    )


@router.post("/admin/organizations/{organization_id}/verification", status_code=204)
async def verify_organisation(
    organization_id: UUID,
    body: VerifyOrganisationIn,
    principal: Moderators,
    session: DbSession,
) -> None:
    await fleet.set_verified(
        session,
        organisation_id=organization_id,
        staff_id=principal.user_id,
        verified=body.verified,
        now=utcnow(),
    )


@router.put("/admin/organizations/{organization_id}/device-limit", status_code=204)
async def set_organisation_limit(
    organization_id: UUID,
    body: DeviceLimitIn,
    principal: Moderators,
    session: DbSession,
) -> None:
    await fleet.set_device_limit(
        session, organisation_id=organization_id, staff_id=principal.user_id, limit=body.limit
    )


@router.get("/admin/fleet/numbers", response_model=FleetNumbersOut)
async def fleet_numbers(principal: StatsReader, session: DbSession) -> object:
    return await fleet.numbers(session)
