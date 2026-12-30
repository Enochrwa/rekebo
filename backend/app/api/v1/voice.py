"""Sauti voice requests and regional readiness (S24). A composition router."""

import time
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field

from app.api.deps import CurrentPrincipal, StaffPrincipal, require_permission
from app.core.clock import utcnow
from app.core.config import Settings
from app.core.errors import AppError, Forbidden
from app.core.speech import AUDIO_TYPES, AsrError, AsrProvider
from app.db.rls import system_context
from app.db.session import DbSession, get_sessionmaker
from app.modules.catalog import service as catalog
from app.modules.devices import service as devices
from app.modules.geo import service as geo
from app.modules.identity import service as identity
from app.modules.requests import service as requests
from app.modules.voice import service

router = APIRouter(tags=["voice"])
Lang = Annotated[str, Query(pattern="^(rw|en|fr)$")]
Days = Annotated[int, Query(ge=1, le=180)]
Viewers = Annotated[StaffPrincipal, Depends(require_permission("stats.read"))]

# Stage 3 gate (business document) and the proposed Stage 8 bar (docs/delivery/stage-8-plan.md).
DEVICES_GATE, REPAIRS_GATE, MODEL_MIN_DEVICES, MODELS_GATE = 500, 100, 20, 10


class VoiceStatusOut(BaseModel):
    enabled: bool
    consent_granted: bool
    consent_version: int
    remaining_today: int
    max_seconds: int
    max_bytes: int


class VoiceDraftOut(BaseModel):
    category_id: UUID | None = None
    category_name: str | None = None
    fault_code: str | None = None
    district_id: UUID | None = None
    district_name: str | None = None
    urgency: str | None = None


class VoiceResultOut(BaseModel):
    attempt_id: UUID
    status: Literal["ok", "no_speech", "failed"]
    transcript: str
    draft: VoiceDraftOut


class VoiceOutcomeIn(BaseModel):
    corrected: list[Literal["category", "fault", "district", "urgency"]] = Field(max_length=4)


class VoicePilotOut(BaseModel):
    enabled: bool
    days: int
    attempts: int
    understood_pct: int | None
    submitted: int
    clean_pct: int | None
    p95_ms: int | None
    corrections: dict[str, int]
    by_language: dict[str, int]
    verdict: Literal["collecting", "passing", "failing"]


class DataGateOut(BaseModel):
    code: Literal["devices", "verified_repairs", "publishable_models"]
    value: int
    target: int
    met: bool


class ReadinessOut(BaseModel):
    model_min_devices: int
    gates: list[DataGateOut]


def _provider(request: Request) -> AsrProvider | None:
    settings: Settings = request.app.state.settings
    provider: AsrProvider | None = request.app.state.asr
    return provider if settings.sauti_enabled else None


async def _consent(session: DbSession, user_id: UUID) -> identity.ConsentStatus | None:
    statuses = await identity.status_for(session, user_id, now=utcnow())
    return next((s for s in statuses if s.purpose == service.PURPOSE), None)


@router.get("/voice/status", response_model=VoiceStatusOut, summary="Can I speak a request?")
async def status(principal: CurrentPrincipal, request: Request, session: DbSession) -> object:
    settings: Settings = request.app.state.settings
    consent = await _consent(session, principal.user_id)
    async with system_context(session):
        used = await service.used_today(session, now=utcnow(), user_id=principal.user_id)
    return VoiceStatusOut(
        enabled=_provider(request) is not None,
        consent_granted=bool(consent and consent.up_to_date),
        consent_version=consent.current_version if consent else 1,
        remaining_today=max(0, settings.sauti_daily_limit - used),
        max_seconds=settings.sauti_max_seconds,
        max_bytes=settings.sauti_max_bytes,
    )


@router.post(
    "/voice/requests/draft",
    response_model=VoiceResultOut,
    summary="Speak a problem, get a form to check",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"audio/*": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
async def draft(
    principal: CurrentPrincipal,
    request: Request,
    response: Response,
    language: Lang = "rw",
    lang: Lang = "en",
) -> object:
    """The recording is the raw request body. It is transcribed and dropped: nothing here
    stores the sound or the words, and nothing is sent to any shop."""
    settings: Settings = request.app.state.settings
    provider = _provider(request)
    if provider is None:
        raise AppError("voice.disabled", status=404, title="Voice is not available")
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type not in AUDIO_TYPES:
        raise AppError("voice.unsupported_type", status=415, title="Unsupported recording")
    audio = await request.body()
    if not audio:
        raise AppError("voice.empty", status=422, title="Empty recording")
    if len(audio) > settings.sauti_max_bytes:
        raise AppError("voice.too_large", status=413, title="Recording too long")

    # Short transactions on both sides: no database connection waits on the provider.
    sessions = get_sessionmaker()
    async with sessions() as session, session.begin():
        consent = await _consent(session, principal.user_id)
        if not (consent and consent.up_to_date):
            raise Forbidden("voice.consent_needed")
        async with system_context(session):
            attempt_id = await service.reserve(
                session,
                user_id=principal.user_id,
                language=language,
                provider=provider.name,
                size=len(audio),
                daily_limit=settings.sauti_daily_limit,
                global_limit=settings.sauti_global_daily_limit,
                now=utcnow(),
            )

    started = time.monotonic()
    heard, outcome = "", "failed"
    try:
        heard = (
            await provider.transcribe(audio, content_type=content_type, language=language)
        ).text[:600]
        outcome = "ok" if heard else "no_speech"
    except AsrError:
        pass
    latency = int((time.monotonic() - started) * 1000)

    async with sessions() as session, session.begin():
        result = await _fields(session, heard, lang) if outcome == "ok" else VoiceDraftOut()
        values = {
            "category": result.category_id,
            "fault": result.fault_code,
            "district": result.district_id,
            "urgency": result.urgency,
        }
        async with system_context(session):
            await service.finish(
                session,
                attempt_id,
                status=outcome,
                latency_ms=latency,
                found=[k for k, v in values.items() if v],
                now=utcnow(),
            )
    response.headers["Cache-Control"] = "no-store"
    return VoiceResultOut(attempt_id=attempt_id, status=outcome, transcript=heard, draft=result)


async def _fields(session: DbSession, heard: str, lang: str) -> VoiceDraftOut:
    by_slug = {c.slug: c for c in await catalog.device_categories(session)}
    areas = await geo.list_areas(session, level="district")
    names: dict[str, UUID] = {}
    for area in areas:
        for name in (area.name_rw, area.name_en, area.name_fr):
            if name:
                names[name] = area.id
    found = service.parse(
        heard,
        districts=names,
        faults_by_category={slug: requests.faults_for(slug) for slug in by_slug},
    )
    category = by_slug.get(found.category_slug or "")
    district = next((a for a in areas if a.id == names.get(found.district or "")), None)
    return VoiceDraftOut(
        category_id=category.id if category else None,
        category_name=catalog.category_name(category, lang) if category else None,
        fault_code=found.fault_code if category else None,
        district_id=district.id if district else None,
        district_name=geo.area_name(district, lang) if district else None,
        urgency=found.urgency,
    )


@router.post("/voice/attempts/{attempt_id}/outcome", status_code=204)
async def outcome(
    attempt_id: UUID, body: VoiceOutcomeIn, principal: CurrentPrincipal, session: DbSession
) -> None:
    async with system_context(session):
        await service.record_outcome(
            session,
            attempt_id,
            user_id=principal.user_id,
            corrected=list(body.corrected),
            now=utcnow(),
        )


@router.get("/admin/voice/pilot", response_model=VoicePilotOut, summary="Sauti pilot numbers")
async def pilot(staff: Viewers, request: Request, session: DbSession, days: Days = 30) -> object:
    async with system_context(session):
        found = await service.pilot(session, days=days, now=utcnow())
    return VoicePilotOut(enabled=_provider(request) is not None, days=days, **found.__dict__)


@router.get("/admin/readiness", response_model=ReadinessOut, summary="Stage 8 data gates")
async def readiness(staff: Viewers, session: DbSession) -> object:
    async with system_context(session):
        stats = await devices.model_statistics(session, min_devices=MODEL_MIN_DEVICES)
    gates = [
        ("devices", stats.devices, DEVICES_GATE),
        ("verified_repairs", stats.verified_repairs, REPAIRS_GATE),
        ("publishable_models", stats.publishable_models, MODELS_GATE),
    ]
    return ReadinessOut(
        model_min_devices=MODEL_MIN_DEVICES,
        gates=[DataGateOut(code=c, value=v, target=t, met=v >= t) for c, v, t in gates],
    )
