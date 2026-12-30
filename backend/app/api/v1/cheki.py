"""Cheki (S22, ADR-0041): independent inspections. A composition router."""

from datetime import datetime
from typing import Annotated, Literal, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentPrincipal, StaffPrincipal, require_permission
from app.core.clock import utcnow
from app.core.errors import AppError, Conflict, NotFound
from app.core.idempotency import begin_idempotent
from app.core.phone import normalise_phone
from app.core.truth import TruthLabel
from app.db.rls import system_context
from app.db.session import DbSession
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.devices import service as devices
from app.modules.geo import service as geo
from app.modules.inspections import service as cheki
from app.modules.inspections.service import pure
from app.modules.marketplace import service as marketplace
from app.modules.media import service as media
from app.workers import cheki as flows

router = APIRouter(tags=["cheki"])

LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$")]
IdemKey = Annotated[str, Header(alias="Idempotency-Key")]
Phone = Annotated[str, Field(min_length=6, max_length=20)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
Long = Annotated[str, StringConstraints(strip_whitespace=True, max_length=600)]
Grade = Literal["a", "b", "c", "d"]
Result = Literal["pass", "attention", "fail"]
Answer = Literal["pass", "fail", "na"]
Kind = Literal["phone", "computer", "tv", "generic"]
InspectorStatus = Literal["applied", "approved", "suspended", "rejected"]
JobStatus = Literal["requested", "accepted", "completed", "cancelled", "expired"]
Reason = Literal["wrong_result", "no_show", "conduct", "payment"]

Moderators = Annotated[StaffPrincipal, Depends(require_permission("inspectors.manage"))]
Treasurers = Annotated[StaffPrincipal, Depends(require_permission("inspectors.payments"))]


def _devices_ctx(request: Request) -> devices.DevicesContext:
    ctx: devices.DevicesContext = request.app.state.devices
    return ctx


DevicesCtx = Annotated[devices.DevicesContext, Depends(_devices_ctx)]


def _terms(request: Request) -> cheki.Terms:
    settings = request.app.state.settings
    if not settings.cheki_enabled:
        raise Conflict("cheki.disabled")
    return cheki.Terms(
        settings.cheki_fee_rwf, settings.cheki_platform_bps, settings.cheki_max_owed_rwf
    )


def _phone(raw: str) -> str:
    found = normalise_phone(raw)
    if found is None:
        raise AppError("phone.invalid", status=422, title="Invalid phone number")
    return found


async def _district(session: AsyncSession, district_id: UUID) -> None:
    area = await geo.get_area(session, district_id)
    if area is None or await geo.district_id_of(session, district_id) != district_id:
        raise AppError("cheki.district_invalid", status=422, title="Choose a district")


# --- shapes ---------------------------------------------------------------------------------


class ChekiInfoOut(BaseModel):
    enabled: bool
    fee: int
    currency: str
    conduct_version: int
    report_valid_days: int


class BookingIn(BaseModel):
    listing_id: UUID | None = None
    device_id: UUID | None = None
    district_id: UUID
    contact_phone: Phone
    note: Note = ""
    share_contact: bool


class InspectorIn(BaseModel):
    display_name: Name
    contact_phone: Phone
    bio: Long = ""
    experience_years: Annotated[int, Field(ge=0, le=60)]
    district_id: UUID
    category_ids: Annotated[list[UUID], Field(min_length=1, max_length=8)]
    accepting: bool = True
    conduct_version: int


class InspectorRecordOut(BaseModel):
    reports: int
    audits_passed: int
    audits_failed: int


class InspectorPublicOut(BaseModel):
    code: str
    display_name: str
    bio: str
    experience_years: int
    district_name: str | None
    certified: bool
    record: InspectorRecordOut


class InspectorOut(BaseModel):
    id: UUID
    code: str
    display_name: str
    contact_phone: str | None
    bio: str
    experience_years: int
    district_id: UUID
    district_name: str | None
    category_ids: list[UUID]
    accepting: bool
    status: InspectorStatus
    status_note: str
    certified: bool
    certified_until: datetime | None
    owed: int
    currency: str
    record: InspectorRecordOut


class ChecklistItemOut(BaseModel):
    key: str
    label: str
    critical: bool
    answer: Answer | None = None


class ContactOut(BaseModel):
    name: str | None
    phone: str | None


class InspectionShopOut(BaseModel):
    name: str
    slug: str
    phone: str | None


class IdentifiersOut(BaseModel):
    imei_last4: str | None
    serial_last4: str | None


class InspectorRefOut(BaseModel):
    code: str
    display_name: str


class InspectionPhotoOut(BaseModel):
    id: UUID
    url: str


class InspectionPhotoIn(BaseModel):
    content_type: Literal["image/jpeg", "image/png", "image/webp"]
    size_bytes: Annotated[int, Field(gt=0)]


class InspectionPhotoUploadOut(BaseModel):
    id: UUID
    method: Literal["PUT"]
    url: str
    headers: dict[str, str]
    expires_in: int
    max_bytes: int


class InspectionPhotoReadyOut(BaseModel):
    id: UUID
    variants: dict[str, str]


class InspectionReportOut(BaseModel):
    code: str
    title: str
    grade: Grade
    result: Result
    truth_label: TruthLabel
    identity_match: bool
    summary: str
    created_at: datetime
    valid_until: datetime
    current: bool
    voided: bool
    sha256: str
    items: list[ChecklistItemOut]
    inspector: InspectorPublicOut
    photo_count: int = 0
    photos: list[InspectionPhotoOut] = []  # only for the two people in the job, and staff


class ChekiComplaintOut(BaseModel):
    reason: Reason
    status: Literal["open", "upheld", "rejected"]
    decision_note: str


class InspectionOut(BaseModel):
    id: UUID
    status: JobStatus
    role: Literal["requester", "inspector", "open"]
    subject: Literal["listing", "device"]
    listing_id: UUID | None
    device_id: UUID | None
    title: str
    category_name: str
    district_name: str | None
    note: str
    fee: int
    platform_fee: int | None
    currency: str
    created_at: datetime
    expires_at: datetime
    accepted_at: datetime | None
    completed_at: datetime | None
    inspector: InspectorRefOut | None = None
    contact: ContactOut | None = None
    shop: InspectionShopOut | None = None
    identifiers: IdentifiersOut | None = None
    checklist: list[ChecklistItemOut] = []
    report: InspectionReportOut | None = None
    complaint: ChekiComplaintOut | None = None
    can_complain: bool = False


class ChekiJobsOut(BaseModel):
    open: list[InspectionOut]
    mine: list[InspectionOut]


class InspectionReportIn(BaseModel):
    answers: Annotated[dict[str, Answer], Field(min_length=1, max_length=40)]
    identity_match: bool
    summary: Long = ""
    payment_method: Literal["momo", "cash"]
    payment_ref: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] = ""
    photo_media_ids: Annotated[list[UUID], Field(max_length=cheki.MAX_PHOTOS)] = []


class ChekiComplaintIn(BaseModel):
    reason: Reason
    detail: Long = ""


class InspectorDecisionIn(BaseModel):
    decision: Literal["approve", "reject", "suspend"]
    note: Note = ""


class ChekiComplaintDecisionIn(BaseModel):
    upheld: bool
    note: Note = ""


class InspectionAuditIn(BaseModel):
    verdict: Literal["passed", "failed"]
    note: Note = ""


class RemittanceIn(BaseModel):
    amount: Annotated[int, Field(ge=1, le=100_000_000)]
    reference: Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=40)]


class StaffComplaintOut(BaseModel):
    id: UUID
    reason: Reason
    detail: str
    inspection_id: UUID
    title: str
    inspector: InspectorRefOut | None
    report_code: str | None


class AuditItemOut(BaseModel):
    inspection_id: UUID
    title: str
    completed_at: datetime | None
    inspector: InspectorRefOut | None
    report: InspectionReportOut


class ChekiNumbersOut(BaseModel):
    certified_inspectors: int
    waiting_applications: int
    reports: int
    audits_passed: int
    audits_failed: int
    open_complaints: int
    open_jobs: int


class ChecklistLabels(BaseModel):
    rw: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    en: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    fr: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class ChecklistItemIn(BaseModel):
    key: Annotated[str, Field(pattern="^[a-z0-9_]{1,40}$")]
    critical: bool
    labels: ChecklistLabels


class ChecklistIn(BaseModel):
    items: Annotated[list[ChecklistItemIn], Field(min_length=3, max_length=40)]


class ChecklistOut(BaseModel):
    kind: Kind
    version: int
    items: list[ChecklistItemIn]


# --- builders -------------------------------------------------------------------------------


async def _district_name(session: AsyncSession, district_id: UUID, lang: str) -> str | None:
    area = await geo.get_area(session, district_id)
    return geo.area_name(area, lang) if area else None


async def _public_inspector(
    session: AsyncSession, row: object, lang: str, now: datetime
) -> InspectorPublicOut:
    return InspectorPublicOut(
        code=row.public_code,  # type: ignore[attr-defined]
        display_name=row.display_name,  # type: ignore[attr-defined]
        bio=row.bio,  # type: ignore[attr-defined]
        experience_years=row.experience_years,  # type: ignore[attr-defined]
        district_name=await _district_name(session, row.district_id, lang),  # type: ignore[attr-defined]
        certified=cheki.is_certified(row, now),  # type: ignore[arg-type]
        record=InspectorRecordOut(**await cheki.record_of(session, row.id)),  # type: ignore[attr-defined]
    )


async def _inspector_out(
    session: AsyncSession, row: object, lang: str, now: datetime
) -> InspectorOut:
    public = await _public_inspector(session, row, lang, now)
    owed = (await cheki.owed(session, [row.id])).get(row.id, 0)  # type: ignore[attr-defined]
    return InspectorOut(
        id=row.id,  # type: ignore[attr-defined]
        **public.model_dump(),
        contact_phone=row.contact_phone,  # type: ignore[attr-defined]
        district_id=row.district_id,  # type: ignore[attr-defined]
        category_ids=row.category_ids,  # type: ignore[attr-defined]
        accepting=row.accepting,  # type: ignore[attr-defined]
        status=row.status,  # type: ignore[attr-defined]
        status_note=row.status_note,  # type: ignore[attr-defined]
        certified_until=row.certified_until,  # type: ignore[attr-defined]
        owed=owed,
        currency="RWF",
    )


def _items(checklist: object, lang: str, answers: dict[str, str] | None) -> list[ChecklistItemOut]:
    return [
        ChecklistItemOut(
            key=i["key"],
            label=i["labels"].get(lang) or i["labels"]["en"],
            critical=i["critical"],
            answer=(answers or {}).get(i["key"]),
        )
        for i in checklist.items  # type: ignore[attr-defined]
    ]


async def _report_out(
    session: AsyncSession, report: object, job: object, lang: str, now: datetime
) -> InspectionReportOut:
    checklist = (await cheki.checklists_by_id(session, [job.checklist_id]))[job.checklist_id]  # type: ignore[attr-defined]
    complaint = (await cheki.complaints_of(session, [job.id])).get(job.id)  # type: ignore[attr-defined]
    voided = bool(complaint and complaint.status == "upheld")
    valid_until = report.created_at + cheki.REPORT_VALID_FOR  # type: ignore[attr-defined]
    inspector = (await cheki.inspectors_by_id(session, [report.inspector_id]))[report.inspector_id]  # type: ignore[attr-defined]
    current = (
        not voided
        and valid_until > now
        and await flows.fingerprint_now(session, job, now=now) == job.subject_fingerprint  # type: ignore[attr-defined]
    )
    return InspectionReportOut(
        code=report.public_code,  # type: ignore[attr-defined]
        title=job.title,  # type: ignore[attr-defined]
        grade=report.grade,  # type: ignore[attr-defined]
        result=report.result,  # type: ignore[attr-defined]
        truth_label="inspected",
        identity_match=report.identity_match,  # type: ignore[attr-defined]
        summary=report.summary,  # type: ignore[attr-defined]
        created_at=report.created_at,  # type: ignore[attr-defined]
        valid_until=valid_until,
        current=current,
        voided=voided,
        sha256=report.sha256.hex(),  # type: ignore[attr-defined]
        items=_items(checklist, lang, report.answers),  # type: ignore[attr-defined]
        photo_count=len(report.photo_media_ids),  # type: ignore[attr-defined]
        inspector=await _public_inspector(session, inspector, lang, now),
    )


def _media_ctx(request: Request) -> media.MediaContext:
    ctx: media.MediaContext = request.app.state.media
    return ctx


MediaCtx = Annotated[media.MediaContext, Depends(_media_ctx)]


async def _with_photos(
    session: AsyncSession, store: media.MediaContext, out: InspectionReportOut, ids: list[UUID]
) -> InspectionReportOut:
    """Short-lived links. Callers have already checked who is asking."""
    if not ids:
        return out
    async with system_context(session):
        found = await media.private_assets(session, store, ids, expires_in=600)
    for asset in found:
        variants = cast("dict[str, dict[str, object]]", asset["variants"])
        best = variants.get("md") or next(iter(variants.values()), None)
        if best:
            out.photos.append(InspectionPhotoOut(id=cast(UUID, asset["id"]), url=str(best["url"])))
    return out


async def _out(
    session: AsyncSession,
    ctx: devices.DevicesContext,
    job: object,
    role: str,
    *,
    user_id: UUID,
    lang: str,
    now: datetime,
    detail: bool = True,
    store: media.MediaContext | None = None,
) -> InspectionOut:
    found = await catalog.get_categories(session, [job.category_id])  # type: ignore[attr-defined]
    complaint = (await cheki.complaints_of(session, [job.id])).get(job.id)  # type: ignore[attr-defined]
    # An open job shows no one's contact details, and not the free text either.
    out = InspectionOut(
        id=job.id,  # type: ignore[attr-defined]
        status=job.status,  # type: ignore[attr-defined]
        role=role,
        subject=job.subject,  # type: ignore[attr-defined]
        listing_id=job.listing_id,  # type: ignore[attr-defined]
        device_id=job.device_id if role == "requester" else None,  # type: ignore[attr-defined]
        title=job.title,  # type: ignore[attr-defined]
        category_name=catalog.category_name(found[0], lang),
        district_name=await _district_name(session, job.district_id, lang),  # type: ignore[attr-defined]
        note=job.note if role != "open" else "",  # type: ignore[attr-defined]
        fee=job.fee,  # type: ignore[attr-defined]
        platform_fee=job.platform_fee if role != "requester" else None,  # type: ignore[attr-defined]
        currency=job.currency,  # type: ignore[attr-defined]
        created_at=job.created_at,  # type: ignore[attr-defined]
        expires_at=job.expires_at,  # type: ignore[attr-defined]
        accepted_at=job.accepted_at,  # type: ignore[attr-defined]
        completed_at=job.completed_at,  # type: ignore[attr-defined]
        complaint=ChekiComplaintOut(
            reason=complaint.reason, status=complaint.status, decision_note=complaint.decision_note
        )
        if complaint and role != "open"
        else None,
    )
    if not detail:
        return out
    inspector = None
    if job.inspector_id:  # type: ignore[attr-defined]
        inspector = (await cheki.inspectors_by_id(session, [job.inspector_id]))[job.inspector_id]  # type: ignore[attr-defined]
        out.inspector = InspectorRefOut(
            code=inspector.public_code, display_name=inspector.display_name
        )
    live = job.status in ("accepted", "completed")  # type: ignore[attr-defined]
    if live and role == "requester" and inspector:
        out.contact = ContactOut(name=inspector.display_name, phone=inspector.contact_phone)
    if live and role == "inspector":
        out.contact = ContactOut(name=None, phone=job.contact_phone)  # type: ignore[attr-defined]
    if job.listing_id:  # type: ignore[attr-defined]
        business_id = await flows.listing_business(session, job.listing_id, now=now)  # type: ignore[attr-defined]
        if business_id:
            try:
                shop = await businesses.get_business(session, business_id)
            except NotFound:
                shop = None
            if shop and shop.status == "active":
                out.shop = InspectionShopOut(
                    name=shop.name, slug=shop.slug, phone=shop.contact_phone
                )
    if (
        role == "inspector"
        and job.status == "accepted"  # type: ignore[attr-defined]
        and job.subject == "device"  # type: ignore[attr-defined]
        and job.device_id  # type: ignore[attr-defined]
        and job.requester_user_id  # type: ignore[attr-defined]
    ):
        try:
            device = await flows.held_device(session, job.requester_user_id, job.device_id)  # type: ignore[attr-defined]
        except NotFound:
            device = None  # it changed hands after the booking
        if device:
            imei, serial = devices.identifiers_last4(ctx, device)
            out.identifiers = IdentifiersOut(imei_last4=imei, serial_last4=serial)
    checklist = (await cheki.checklists_by_id(session, [job.checklist_id]))[job.checklist_id]  # type: ignore[attr-defined]
    out.checklist = _items(checklist, lang, None)
    report = (await cheki.reports_of(session, [job.id])).get(job.id)  # type: ignore[attr-defined]
    if report:
        out.report = await _report_out(session, report, job, lang, now)
        if store:
            await _with_photos(session, store, out.report, report.photo_media_ids)
    done = job.completed_at  # type: ignore[attr-defined]
    out.can_complain = (
        role == "requester"
        and complaint is None
        and live
        and job.inspector_id is not None  # type: ignore[attr-defined]
        and (done is None or now <= done + cheki.COMPLAIN_WITHIN)
    )
    return out


# --- public ---------------------------------------------------------------------------------


@router.get("/public/cheki/info", response_model=ChekiInfoOut)
async def cheki_info(request: Request) -> object:
    settings = request.app.state.settings
    return ChekiInfoOut(
        enabled=settings.cheki_enabled,
        fee=settings.cheki_fee_rwf,
        currency="RWF",
        conduct_version=cheki.CONDUCT_VERSION,
        report_valid_days=cheki.REPORT_VALID_FOR.days,
    )


@router.get("/public/cheki/reports/{code}", response_model=InspectionReportOut)
async def public_report(code: str, session: DbSession, lang: LangQ = "rw") -> object:
    report, job = await cheki.report_by_code(session, code)
    return await _report_out(session, report, job, lang, utcnow())


@router.get("/public/cheki/inspectors/{code}", response_model=InspectorPublicOut)
async def public_inspector(code: str, session: DbSession, lang: LangQ = "rw") -> object:
    row = await cheki.by_code(session, code)
    if row.status not in ("approved", "suspended"):
        raise NotFound("cheki.not_found")
    return await _public_inspector(session, row, lang, utcnow())


@router.get("/public/listings/{listing_id}/cheki", response_model=InspectionReportOut | None)
async def listing_cheki(listing_id: UUID, session: DbSession, lang: LangQ = "rw") -> object:
    now = utcnow()
    row = await marketplace.public_one(session, listing_id, now=now)
    found = await cheki.listing_report(
        session, listing_id, current_fingerprint=flows.listing_fingerprint(row), now=now
    )
    return await _report_out(session, *found, lang, now) if found else None


# --- the person who asks --------------------------------------------------------------------


@router.post("/cheki/inspections", status_code=201, response_model=InspectionOut)
async def book_inspection(
    body: BookingIn,
    request: Request,
    response: Response,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: DevicesCtx,
    key: IdemKey,
    lang: LangQ = "rw",
) -> object:
    terms = _terms(request)
    handle = await begin_idempotent(
        session,
        key=key,
        principal=f"u:{principal.user_id}",
        fingerprint=f"cheki-book:{body.model_dump_json()}",
    )
    if handle.replay:
        response.status_code = handle.replay.status_code
        return handle.replay.body
    if (body.listing_id is None) == (body.device_id is None):
        raise AppError("cheki.one_subject", status=422, title="Choose a listing or a device")
    if not body.share_contact:
        raise AppError("cheki.consent_needed", status=422, title="Consent needed")
    await _district(session, body.district_id)
    now = utcnow()
    if body.listing_id:
        subject = await flows.listing_subject(session, body.listing_id, now=now)
    else:
        assert body.device_id
        subject = await flows.device_subject(session, principal.user_id, body.device_id)
    checklist = (await cheki.latest_checklists(session))[
        await flows.kind_of(session, subject.category_id)
    ]
    job = await cheki.book(
        session,
        principal.user_id,
        subject,
        district_id=body.district_id,
        contact_phone=_phone(body.contact_phone),
        note=body.note,
        checklist=checklist,
        terms=terms,
        now=now,
    )
    await flows.announce(session, job, caller=principal.user_id, now=now)
    out = await _out(session, ctx, job, "requester", user_id=principal.user_id, lang=lang, now=now)
    await handle.complete(201, out.model_dump(mode="json"))
    return out


@router.get("/me/cheki/inspections", response_model=list[InspectionOut])
async def my_inspections(
    principal: CurrentPrincipal, session: DbSession, ctx: DevicesCtx, lang: LangQ = "rw"
) -> object:
    now = utcnow()
    return [
        await _out(
            session,
            ctx,
            job,
            "requester",
            user_id=principal.user_id,
            lang=lang,
            now=now,
            detail=False,
        )
        for job in await cheki.mine(session, principal.user_id)
    ]


@router.get("/cheki/inspections/{inspection_id}", response_model=InspectionOut)
async def inspection(
    inspection_id: UUID,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: DevicesCtx,
    store: MediaCtx,
    lang: LangQ = "rw",
) -> object:
    job, role = await cheki.view(session, inspection_id, principal.user_id)
    return await _out(
        session,
        ctx,
        job,
        role,
        user_id=principal.user_id,
        lang=lang,
        now=utcnow(),
        store=store,
    )


@router.post("/cheki/inspections/{inspection_id}/cancel", status_code=204)
async def cancel_inspection(
    inspection_id: UUID, principal: CurrentPrincipal, session: DbSession
) -> None:
    job, inspector_id = await cheki.cancel(session, principal.user_id, inspection_id, now=utcnow())
    if inspector_id:
        found = await cheki.inspectors_by_id(session, [inspector_id])
        await flows.tell(
            session,
            found[inspector_id].user_id,
            "cheki.inspector_cancelled",
            job.id,
            dedupe=str(job.id),
        )


@router.post("/cheki/inspections/{inspection_id}/complaint", status_code=204)
async def complain(
    inspection_id: UUID, body: ChekiComplaintIn, principal: CurrentPrincipal, session: DbSession
) -> None:
    await cheki.complain(
        session,
        principal.user_id,
        inspection_id,
        reason=body.reason,
        detail=body.detail,
        now=utcnow(),
    )


# --- the inspector --------------------------------------------------------------------------


@router.get("/me/cheki/inspector", response_model=InspectorOut | None)
async def my_inspector_profile(
    principal: CurrentPrincipal, session: DbSession, lang: LangQ = "rw"
) -> object:
    row = await cheki.inspector_of(session, principal.user_id)
    return await _inspector_out(session, row, lang, utcnow()) if row else None


@router.put("/me/cheki/inspector", response_model=InspectorOut)
async def save_inspector_profile(
    body: InspectorIn,
    request: Request,
    principal: CurrentPrincipal,
    session: DbSession,
    lang: LangQ = "rw",
) -> object:
    _terms(request)
    await _district(session, body.district_id)
    wanted = set(body.category_ids)
    if len(await catalog.get_categories(session, list(wanted))) != len(wanted):
        raise AppError("cheki.category_invalid", status=422, title="Unknown category")
    now = utcnow()
    fields = body.model_dump(exclude={"conduct_version", "contact_phone", "category_ids"})
    row = await cheki.apply(
        session,
        principal.user_id,
        cheki.Profile(
            **fields, contact_phone=_phone(body.contact_phone), category_ids=list(wanted)
        ),
        conduct_version=body.conduct_version,
        now=now,
    )
    return await _inspector_out(session, row, lang, now)


@router.get("/me/cheki/jobs", response_model=ChekiJobsOut)
async def my_jobs(
    principal: CurrentPrincipal, session: DbSession, ctx: DevicesCtx, lang: LangQ = "rw"
) -> object:
    me = await cheki.require_inspector(session, principal.user_id)
    now = utcnow()
    categories = await flows.categories_for(session, me.category_ids)
    open_jobs = [
        await _out(
            session,
            ctx,
            job,
            "open",
            user_id=principal.user_id,
            lang=lang,
            now=now,
            detail=False,
        )
        for job in await cheki.board(session, me, categories=categories, now=now)
        if not await flows.conflicted(
            session, principal.user_id, job, caller=principal.user_id, now=now
        )
    ]
    mine = [
        await _out(
            session,
            ctx,
            job,
            "inspector",
            user_id=principal.user_id,
            lang=lang,
            now=now,
            detail=False,
        )
        for job in await cheki.of_inspector(session, me.id)
    ]
    return ChekiJobsOut(open=open_jobs, mine=mine)


@router.post("/cheki/inspections/{inspection_id}/accept", status_code=204)
async def accept_job(
    inspection_id: UUID, request: Request, principal: CurrentPrincipal, session: DbSession
) -> None:
    terms = _terms(request)
    me = await cheki.require_inspector(session, principal.user_id)
    now = utcnow()
    categories = await flows.categories_for(session, me.category_ids)
    job = await cheki.accept(
        session, me, inspection_id, categories=categories, max_owed=terms.max_owed, now=now
    )
    # Raising here rolls the acceptance back.
    if await flows.conflicted(session, principal.user_id, job, caller=principal.user_id, now=now):
        raise Conflict("cheki.conflict_of_interest")
    await flows.tell(
        session, job.requester_user_id, "cheki.accepted", job.id, dedupe=f"{job.id}:{me.id}"
    )


@router.post("/cheki/inspections/{inspection_id}/release", status_code=204)
async def release_job(inspection_id: UUID, principal: CurrentPrincipal, session: DbSession) -> None:
    me = await cheki.require_inspector(session, principal.user_id)
    now = utcnow()
    job = await cheki.release(session, me, inspection_id, now=now)
    await flows.tell(
        session, job.requester_user_id, "cheki.released", job.id, dedupe=f"{job.id}:{me.id}"
    )


@router.post("/cheki/inspections/{inspection_id}/report", response_model=InspectionOut)
async def submit_report(
    inspection_id: UUID,
    body: InspectionReportIn,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: DevicesCtx,
    store: MediaCtx,
    key: IdemKey,
    lang: LangQ = "rw",
) -> object:
    handle = await begin_idempotent(
        session,
        key=key,
        principal=f"u:{principal.user_id}",
        fingerprint=f"cheki-report:{inspection_id}:{body.model_dump_json()}",
    )
    if handle.replay:
        return handle.replay.body
    me = await cheki.require_inspector(session, principal.user_id)
    job, _ = await cheki.view(session, inspection_id, principal.user_id)
    now = utcnow()
    photo_ids = list(dict.fromkeys(body.photo_media_ids))
    if photo_ids:  # must be this inspector's own finished uploads, made for a report
        await media.ready_owned_assets(
            session, ids=photo_ids, user_id=principal.user_id, purposes={"inspection_photo"}
        )
    job, report = await cheki.submit(
        session,
        me,
        inspection_id,
        answers=dict(body.answers),
        identity_match=body.identity_match,
        summary=body.summary,
        payment_method=body.payment_method,
        payment_ref=body.payment_ref,
        current_fingerprint=await flows.fingerprint_now(session, job, now=now),
        now=now,
        photo_ids=photo_ids,
    )
    # The holder asked about their own device, so the finding joins its history.
    if job.subject == "device" and job.device_id:
        await devices.record_inspection(
            session,
            ctx,
            device_id=job.device_id,
            inspector_user_id=principal.user_id,
            inspector_code=me.public_code,
            report_code=report.public_code,
            grade=report.grade,
            result=report.result,
            now=now,
        )
    await flows.tell(
        session, job.requester_user_id, "cheki.report_ready", job.id, dedupe=str(job.id)
    )
    out = await _out(
        session,
        ctx,
        job,
        "inspector",
        user_id=principal.user_id,
        lang=lang,
        now=now,
        store=store,
    )
    await handle.complete(200, out.model_dump(mode="json"))
    return out


# --- staff ----------------------------------------------------------------------------------


@router.get("/admin/cheki/inspectors", response_model=list[InspectorOut])
async def staff_inspectors(
    staff: Moderators,
    session: DbSession,
    status: InspectorStatus | None = None,
    lang: LangQ = "en",
) -> object:
    now = utcnow()
    rows = await cheki.inspectors(session, status=status, limit=100)
    return [await _inspector_out(session, r, lang, now) for r in rows]


@router.post("/admin/cheki/inspectors/{inspector_id}/decision", status_code=204)
async def decide_inspector(
    inspector_id: UUID, body: InspectorDecisionIn, staff: Moderators, session: DbSession
) -> None:
    now = utcnow()
    row = await cheki.decide(
        session,
        inspector_id,
        decision=body.decision,
        note=body.note,
        staff_id=staff.user_id,
        now=now,
    )
    await flows.tell(
        session,
        row.user_id,
        "cheki.inspector_decided",
        row.id,
        dedupe=f"{row.id}:{row.status}:{now.isoformat()}",
    )


@router.get("/admin/cheki/complaints", response_model=list[StaffComplaintOut])
async def staff_complaints(staff: Moderators, session: DbSession) -> object:
    rows = await cheki.open_complaints(session)
    people = await cheki.inspectors_by_id(
        session, [j.inspector_id for _, j in rows if j.inspector_id]
    )
    reports = await cheki.reports_of(session, [j.id for _, j in rows])
    out = []
    for complaint, job in rows:
        who = people.get(job.inspector_id) if job.inspector_id else None
        out.append(
            StaffComplaintOut(
                id=complaint.id,
                reason=complaint.reason,
                detail=complaint.detail,
                inspection_id=job.id,
                title=job.title,
                inspector=InspectorRefOut(code=who.public_code, display_name=who.display_name)
                if who
                else None,
                report_code=reports[job.id].public_code if job.id in reports else None,
            )
        )
    return out


@router.post("/admin/cheki/complaints/{complaint_id}/decide", status_code=204)
async def decide_complaint(
    complaint_id: UUID, body: ChekiComplaintDecisionIn, staff: Moderators, session: DbSession
) -> None:
    _, job = await cheki.decide_complaint(
        session,
        complaint_id,
        upheld=body.upheld,
        note=body.note,
        staff_id=staff.user_id,
        now=utcnow(),
    )
    await flows.tell(
        session,
        job.requester_user_id,
        "cheki.complaint_decided",
        job.id,
        dedupe=str(complaint_id),
    )


@router.get("/admin/cheki/audits", response_model=list[AuditItemOut])
async def audit_queue(
    staff: Moderators, session: DbSession, store: MediaCtx, lang: LangQ = "en"
) -> object:
    now = utcnow()
    jobs = await cheki.audit_queue(session, limit=10)
    reports = await cheki.reports_of(session, [j.id for j in jobs])
    out = []
    for job in jobs:
        report = await _report_out(session, reports[job.id], job, lang, now)
        await _with_photos(session, store, report, reports[job.id].photo_media_ids)
        out.append(
            AuditItemOut(
                inspection_id=job.id,
                title=job.title,
                completed_at=job.completed_at,
                inspector=InspectorRefOut(
                    code=report.inspector.code, display_name=report.inspector.display_name
                ),
                report=report,
            )
        )
    return out


@router.post("/admin/cheki/inspections/{inspection_id}/audit", status_code=204)
async def audit_inspection(
    inspection_id: UUID, body: InspectionAuditIn, staff: Moderators, session: DbSession
) -> None:
    await cheki.audit(
        session,
        inspection_id,
        verdict=body.verdict,
        note=body.note,
        staff_id=staff.user_id,
        now=utcnow(),
    )


@router.post("/admin/cheki/inspectors/{inspector_id}/remittances", status_code=204)
async def record_remittance(
    inspector_id: UUID, body: RemittanceIn, staff: Treasurers, session: DbSession
) -> None:
    await cheki.remit(
        session,
        inspector_id,
        amount=body.amount,
        reference=body.reference,
        staff_id=staff.user_id,
        currency="RWF",
        now=utcnow(),
    )


@router.get("/admin/cheki/numbers", response_model=ChekiNumbersOut)
async def cheki_numbers(staff: Moderators, session: DbSession) -> object:
    return ChekiNumbersOut(**await cheki.numbers(session, now=utcnow()))


@router.get("/admin/cheki/checklists", response_model=list[ChecklistOut])
async def checklists(staff: Moderators, session: DbSession) -> object:
    rows = await cheki.latest_checklists(session)
    return [ChecklistOut(kind=r.kind, version=r.version, items=r.items) for r in rows.values()]


@router.put("/admin/cheki/checklists/{kind}", response_model=ChecklistOut)
async def publish_checklist(
    kind: Kind, body: ChecklistIn, staff: Moderators, session: DbSession
) -> object:
    items = [i.model_dump() for i in body.items]
    try:
        pure.validate_items(items)
    except pure.ChecklistError as exc:
        raise AppError("cheki.checklist_invalid", status=422, title="Invalid checklist") from exc
    row = await cheki.publish_checklist(session, kind, items)
    return ChecklistOut(kind=row.kind, version=row.version, items=row.items)


# --- report photos: their own endpoints, so the general upload API never describes them ---------


@router.post(
    "/cheki/photos",
    status_code=201,
    response_model=InspectionPhotoUploadOut,
    summary="Start an inspection photo upload",
    description="PUT the bytes to `url` with `headers`, then call the `complete` endpoint.",
)
async def start_inspection_photo(
    body: InspectionPhotoIn, principal: CurrentPrincipal, session: DbSession, store: MediaCtx
) -> InspectionPhotoUploadOut:
    created = await media.create_upload(
        session,
        store,
        user_id=principal.user_id,
        purpose="inspection_photo",
        content_type=body.content_type,
        size_bytes=body.size_bytes,
        now=utcnow(),
    )
    return InspectionPhotoUploadOut(
        id=created.asset.id,
        method="PUT",
        url=created.upload.url,
        headers=created.upload.headers,
        expires_in=created.expires_in,
        max_bytes=created.max_bytes,
    )


@router.post("/cheki/photos/{media_id}/complete", response_model=InspectionPhotoReadyOut)
async def complete_inspection_photo(
    media_id: UUID, principal: CurrentPrincipal, session: DbSession, store: MediaCtx
) -> InspectionPhotoReadyOut:
    asset = await media.complete_upload(
        session,
        store,
        asset_id=media_id,
        user_id=principal.user_id,
        now=utcnow(),
        inspection=True,
    )
    variants = await media.signed_variants(store, asset)
    return InspectionPhotoReadyOut(
        id=asset.id, variants={k: str(v["url"]) for k, v in variants.items()}
    )
