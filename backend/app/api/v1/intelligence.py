"""Intelligence v1 and Impact Ledger API (Sprint 12): a composition router. The modules own the
rules; this file proves who is asking and joins devices, catalogue, media and intelligence."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    BusinessPrincipal,
    CurrentPrincipal,
    StaffPrincipal,
    require_membership,
    require_permission,
)
from app.api.v1.quotes import _who
from app.core.clock import utcnow
from app.core.errors import AppError
from app.db.rls import set_customer_ref
from app.db.session import DbSession
from app.modules.audit import service as audit
from app.modules.catalog import service as catalog
from app.modules.devices import service as devices
from app.modules.impact import service as impact
from app.modules.intelligence import service
from app.modules.intelligence.schemas import (
    ComponentStat,
    CuratedModelOut,
    FindingOut,
    HealthCheckIn,
    HealthCheckOut,
    ImpactOut,
    ModelProfileIn,
    ModelProfileOut,
    ModelSummaryOut,
    NewModelIn,
    QuestionOut,
    ReminderOut,
    ReminderPrefsIn,
    ReminderPrefsOut,
    RepairStatsOut,
)
from app.modules.media import service as media
from app.modules.quotes import service as quotes

router = APIRouter(tags=["intelligence"])
LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$")]
Curator = Annotated[StaffPrincipal, Depends(require_permission("models.curate"))]
Members = Annotated[BusinessPrincipal, Depends(require_membership())]


def _devices_ctx(request: Request) -> devices.DevicesContext:
    ctx: devices.DevicesContext = request.app.state.devices
    return ctx


def _quotes_ctx(request: Request) -> quotes.QuotesContext:
    ctx: quotes.QuotesContext = request.app.state.quotes
    return ctx


DevicesCtx = Annotated[devices.DevicesContext, Depends(_devices_ctx)]
QuotesCtx = Annotated[quotes.QuotesContext, Depends(_quotes_ctx)]


async def _me(session: AsyncSession, ctx: quotes.QuotesContext, principal: Any) -> str:
    ref: str = await _who(session, ctx, principal, None)
    await set_customer_ref(session, ref)
    return ref


async def _names(session: AsyncSession, ids: list[UUID], lang: str) -> dict[UUID, str]:
    return {
        c.id: catalog.category_name(c, lang)
        for c in await catalog.get_categories(session, list(set(ids)))
    }


# --- public: Know Your Device ------------------------------------------------------------------


@router.get("/device-catalogue", response_model=list[ModelSummaryOut])
async def device_catalogue(
    session: DbSession,
    q: Annotated[str | None, Query(max_length=40)] = None,
    category_id: UUID | None = None,
    lang: LangQ = "rw",
) -> list[ModelSummaryOut]:
    profiles = await service.published_profiles(session)
    models = await devices.models_by_id(session, [p.model_id for p in profiles])
    names = await _names(session, [m.category_id for m in models.values()], lang)
    needle = (q or "").strip().lower()
    out = [
        ModelSummaryOut(
            slug=p.slug,
            brand=m.brand,
            name=m.name,
            category_id=m.category_id,
            category=names.get(m.category_id, ""),
            release_year=p.release_year,
            truth_label=p.truth_label,
        )
        for p in profiles
        if (m := models.get(p.model_id))
        and (not needle or needle in f"{m.brand} {m.name}".lower())
        and (category_id is None or m.category_id == category_id)
    ]
    return out[:100]


async def _model_profile_out(session: AsyncSession, profile: Any, lang: str) -> ModelProfileOut:
    model = await devices.get_model(session, profile.model_id)
    names = await _names(session, [model.category_id], lang)
    count, rows = service.pure.repair_stats(await devices.model_repairs(session, model.id))
    lines = service.pure.localised
    return ModelProfileOut(
        slug=profile.slug,
        brand=model.brand,
        name=model.name,
        category_id=model.category_id,
        category=names.get(model.category_id, ""),
        release_year=profile.release_year,
        truth_label=profile.truth_label,
        source_note=profile.source_note,
        support_until=profile.support_until,
        specs=profile.specs,
        strengths=lines(profile.strengths, lang),
        limits=lines(profile.limits, lang),
        common_issues=lines(profile.common_issues, lang),
        care_tips=lines(profile.care_tips, lang),
        repair_stats=RepairStatsOut(
            devices_repaired=count,
            components=[ComponentStat(component=c, devices=n) for c, n in rows],
        )
        if count
        else None,
        updated_at=profile.updated_at,
    )


@router.get("/device-catalogue/{slug}", response_model=ModelProfileOut)
async def device_profile(slug: str, session: DbSession, lang: LangQ = "rw") -> ModelProfileOut:
    return await _model_profile_out(session, await service.profile_by_slug(session, slug), lang)


@router.get("/me/devices/{device_id}/know", response_model=ModelProfileOut | None)
async def know_my_device(
    device_id: UUID,
    session: DbSession,
    quotes_ctx: QuotesCtx,
    principal: CurrentPrincipal,
    lang: LangQ = "rw",
) -> ModelProfileOut | None:
    ref = await _me(session, quotes_ctx, principal)
    device, _ = await devices.get_mine(session, ref, device_id)
    if device.model_id is None:
        return None
    found = await service.published_profiles(session, model_ids=[device.model_id])
    return await _model_profile_out(session, found[0], lang) if found else None


# --- curation ----------------------------------------------------------------------------------


def _model_profile_in(row: Any) -> ModelProfileIn:
    return ModelProfileIn(**{k: getattr(row, k) for k in ModelProfileIn.model_fields})


@router.get("/admin/device-models", response_model=list[CuratedModelOut])
async def curation_list(
    session: DbSession,
    staff: Curator,
    q: Annotated[str | None, Query(max_length=40)] = None,
    lang: LangQ = "en",
) -> list[CuratedModelOut]:
    models = await devices.search_models(session, category_id=None, q=q, limit=200)
    profiles = {p.model_id: p for p in await service.all_profiles(session)}
    names = await _names(session, [m.category_id for m in models], lang)
    return [
        CuratedModelOut(
            model_id=m.id,
            category_id=m.category_id,
            category=names.get(m.category_id, ""),
            brand=m.brand,
            name=m.name,
            status=p.status if (p := profiles.get(m.id)) else "none",
            profile=_model_profile_in(p) if p else None,
            slug=p.slug if p else None,
        )
        for m in models
    ]


@router.post("/admin/device-models", response_model=CuratedModelOut, status_code=201)
async def add_model(body: NewModelIn, session: DbSession, staff: Curator) -> CuratedModelOut:
    category = (await catalog.require_active(session, [body.category_id]))[0]
    if category.kind != "device":
        raise AppError("device.category_invalid", status=422, title="Not a kind of device")
    model = await devices.add_model(
        session, category_id=category.id, brand=body.brand, name=body.name
    )
    await audit.record(
        session,
        action="model.added",
        entity_type="device_model",
        entity_id=model.id,
        actor_user_id=staff.user_id,
    )
    return CuratedModelOut(
        model_id=model.id,
        category_id=model.category_id,
        category=catalog.category_name(category, "en"),
        brand=model.brand,
        name=model.name,
        status="none",
    )


@router.put("/admin/device-models/{model_id}/profile", response_model=CuratedModelOut)
async def save_profile(
    model_id: UUID, body: ModelProfileIn, session: DbSession, staff: Curator
) -> CuratedModelOut:
    model = await devices.get_model(session, model_id)
    row = await service.save_profile(
        session,
        model_id=model.id,
        brand=model.brand,
        name=model.name,
        data=body.model_dump(),
        by=staff.user_id,
        now=utcnow(),
    )
    await audit.record(
        session,
        action="model.profile_saved",
        entity_type="device_model",
        entity_id=model.id,
        actor_user_id=staff.user_id,
        meta={"status": body.status},
    )
    names = await _names(session, [model.category_id], "en")
    return CuratedModelOut(
        model_id=model.id,
        category_id=model.category_id,
        category=names.get(model.category_id, ""),
        brand=model.brand,
        name=model.name,
        status=body.status,
        profile=_model_profile_in(row),
        slug=row.slug,
    )


# --- guided health checks ----------------------------------------------------------------------


@router.get("/health-questions", response_model=list[QuestionOut])
async def health_questions() -> list[QuestionOut]:
    return [QuestionOut(id=q, answers=list(a)) for q, a in service.pure.QUESTIONS.items()]


async def _check_out(session: AsyncSession, ctx: devices.DevicesContext, row: Any) -> Any:
    url = None
    if row.screenshot_media_id:
        for asset in await media.private_assets(session, ctx.media, [row.screenshot_media_id]):
            variants: Any = asset["variants"]
            best = variants.get("w1600") or variants.get("w480")
            url = best["url"] if best else None
    return HealthCheckOut(
        id=row.id,
        overall=row.overall,
        findings=[FindingOut(**f) for f in row.findings],
        answers=row.answers,
        screenshot_url=url,
        created_at=row.created_at,
    )


@router.post(
    "/me/devices/{device_id}/health-checks", response_model=HealthCheckOut, status_code=201
)
async def run_health_check(
    device_id: UUID,
    body: HealthCheckIn,
    session: DbSession,
    ctx: DevicesCtx,
    quotes_ctx: QuotesCtx,
    principal: CurrentPrincipal,
) -> HealthCheckOut:
    ref = await _me(session, quotes_ctx, principal)
    answers = service.pure.clean_answers(body.answers)
    if answers is None:
        raise AppError("health.answers_invalid", status=422, title="Check the answers")
    device, _ = await devices.get_mine(session, ref, device_id)
    if body.screenshot_media_id:
        # The private device-document upload (S7): the caller's own, processed, EXIF stripped.
        await media.ready_request_photos(
            session,
            [body.screenshot_media_id],
            user_id=principal.user_id,
            guest_ref=None,
            purpose=devices.RECEIPT,
        )
    fields = service.pure.passport_fields(answers)
    if fields:
        await devices.record_health(
            session,
            ctx,
            owner_ref=ref,
            user_id=principal.user_id,
            device_id=device.id,
            health=fields,
            now=utcnow(),
        )
    elif device.status != "active":
        raise AppError("device.not_active", status=409, title="This device is closed")
    row = await service.record_check(
        session,
        device_id=device.id,
        owner_ref=ref,
        answers=answers,
        screenshot_media_id=body.screenshot_media_id,
        now=utcnow(),
    )
    out: HealthCheckOut = await _check_out(session, ctx, row)
    return out


@router.get("/me/devices/{device_id}/health-checks", response_model=list[HealthCheckOut])
async def health_history(
    device_id: UUID,
    session: DbSession,
    ctx: DevicesCtx,
    quotes_ctx: QuotesCtx,
    principal: CurrentPrincipal,
) -> list[HealthCheckOut]:
    ref = await _me(session, quotes_ctx, principal)
    await devices.get_mine(session, ref, device_id)
    rows = await service.checks_of(session, device_id, ref)
    return [await _check_out(session, ctx, r) for r in rows]


# --- reminders ---------------------------------------------------------------------------------


def _prefs(row: Any) -> ReminderPrefsOut:
    return ReminderPrefsOut(**{k: getattr(row, k) for k in ReminderPrefsOut.model_fields})


@router.get("/me/reminder-preferences", response_model=ReminderPrefsOut)
async def reminder_prefs(session: DbSession, principal: CurrentPrincipal) -> ReminderPrefsOut:
    return _prefs(await service.preferences(session, principal.user_id))


@router.put("/me/reminder-preferences", response_model=ReminderPrefsOut)
async def set_reminder_prefs(
    body: ReminderPrefsIn, session: DbSession, principal: CurrentPrincipal
) -> ReminderPrefsOut:
    row = await service.set_preferences(
        session, principal.user_id, body.model_dump(exclude_none=True), now=utcnow()
    )
    return _prefs(row)


@router.get("/me/reminders", response_model=list[ReminderOut])
async def my_reminders(
    session: DbSession, quotes_ctx: QuotesCtx, principal: CurrentPrincipal
) -> list[ReminderOut]:
    ref = await _me(session, quotes_ctx, principal)
    held = await devices.held_devices(session, ref)
    return [
        ReminderOut(
            id=r.id,
            device_id=r.device_id,
            device=" ".join(filter(None, (d.brand, d.model_name))),
            kind=r.kind,
            due_at=r.due_at,
            expires_on=r.expires_on,
            status=r.status,
        )
        for r in await service.reminders_of(session, ref)
        if (d := held.get(r.device_id))
    ]


@router.post("/me/reminders/{reminder_id}/dismiss", status_code=204)
async def dismiss_reminder(
    reminder_id: UUID, session: DbSession, quotes_ctx: QuotesCtx, principal: CurrentPrincipal
) -> Response:
    ref = await _me(session, quotes_ctx, principal)
    await service.dismiss(session, reminder_id, ref, now=utcnow())
    return Response(status_code=204)


# --- impact ------------------------------------------------------------------------------------


async def _category_slugs(
    session: AsyncSession, rows: list[tuple[UUID, UUID]]
) -> list[tuple[UUID, str]]:
    found = await catalog.get_categories(session, list({c for _, c in rows}))
    slugs = {c.id: c.slug for c in found}
    return [(d, slugs.get(c, "")) for d, c in rows]


def _impact(result: impact.Estimate | None) -> ImpactOut:
    return ImpactOut(
        devices=result.devices if result else None,
        grams=result.grams if result else None,
        method_version=impact.METHOD_VERSION,
    )


@router.get("/impact", response_model=ImpactOut)
async def public_impact(session: DbSession, response: Response) -> ImpactOut:
    rows = await _category_slugs(session, await devices.repaired_devices(session))
    response.headers["Cache-Control"] = "public, max-age=3600"
    return _impact(impact.public_estimate(rows))


@router.get("/me/impact", response_model=ImpactOut)
async def my_impact(
    session: DbSession, quotes_ctx: QuotesCtx, principal: CurrentPrincipal
) -> ImpactOut:
    ref = await _me(session, quotes_ctx, principal)
    found = await devices.repaired_devices(session, owner_ref=ref)
    return _impact(impact.estimate(await _category_slugs(session, found)))


@router.get("/businesses/{business_id}/impact", response_model=ImpactOut)
async def shop_impact(business_id: UUID, session: DbSession, member: Members) -> ImpactOut:
    found = await devices.repaired_devices(session, business_id=member.business_id)
    return _impact(impact.estimate(await _category_slugs(session, found)))
