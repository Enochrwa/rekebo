"""Field-agent mode (S3-06): onboard a shop for an owner, check the premises, hand out QR kits,
and let the owner claim the shop with the phone number the agent recorded."""

import math
import secrets
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFound
from app.core.phone import mask_phone, normalise_phone
from app.db.rls import set_rls_context
from app.db.uuid7 import uuid7
from app.modules.audit import service as audit
from app.modules.businesses import repo
from app.modules.businesses.models import Business, Membership
from app.modules.businesses.models.verification import AgentOnboarding, PremisesCheck, QrKit
from app.modules.businesses.repo import verification as vrepo
from app.modules.businesses.schemas import BusinessCreateIn
from app.modules.businesses.service import indexing, manage, verification
from app.modules.businesses.service.context import BusinessContext
from app.modules.media import service as media

CHECKLIST_KEYS = (
    "signage_visible",
    "address_matches",
    "equipment_present",
    "owner_present",
    "open_for_business",
)
MIN_PHOTOS = 3
CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def _problems(*pairs: tuple[str, str]) -> AppError:
    return AppError(
        "validation.failed",
        status=422,
        title="Validation failed",
        extra={"errors": [{"field": f, "code": c} for f, c in pairs]},
    )


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> int:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(a)))


async def onboard(
    session: AsyncSession,
    ctx: BusinessContext,
    *,
    agent_id: UUID,
    data: BusinessCreateIn,
    owner_phone: str,
    now: datetime,
    ip_hash: str | None,
) -> tuple[Business, AgentOnboarding]:
    e164 = normalise_phone(owner_phone, ctx.settings.default_country_code)
    if not e164:
        raise _problems(("owner_phone", "phone.invalid"))
    if await vrepo.count_onboardings_since(session, agent_id, now - timedelta(days=1)) >= (
        ctx.settings.agent_daily_onboard_limit
    ):
        raise AppError("agent.daily_limit", status=429, title="Daily onboarding limit reached")
    biz = await manage.create_business(
        session, ctx, user_id=agent_id, data=data, now=now, ip_hash=ip_hash, as_agent=True
    )
    ob = AgentOnboarding(
        business_id=biz.id,
        agent_user_id=agent_id,
        owner_phone_e164=e164,
        claim_expires_at=now + timedelta(days=ctx.settings.agent_claim_ttl_days),
    )
    session.add(ob)
    await session.flush()
    await audit.record(
        session,
        action="agent.onboarded",
        entity_type="business",
        entity_id=biz.id,
        actor_user_id=agent_id,
        ip_hash=ip_hash,
        meta={"slug": biz.slug},
    )
    return biz, ob


async def agent_businesses(session: AsyncSession, *, agent_id: UUID) -> list[dict[str, Any]]:
    return [
        {
            "business_id": b.id,
            "name": b.name,
            "slug": b.slug,
            "tier": b.verification_tier,
            "status": b.status,
            "claim_status": o.status,
            "claim_expires_at": o.claim_expires_at,
            "owner_phone_masked": mask_phone(o.owner_phone_e164),
            "created_at": o.created_at,
        }
        for o, b in await vrepo.onboardings_of_agent(session, agent_id)
    ]


async def verify_premises(
    session: AsyncSession,
    ctx: BusinessContext,
    *,
    agent_id: UUID,
    business_id: UUID,
    checklist: dict[str, bool],
    owner_consented: bool,
    visit_lat: float,
    visit_lng: float,
    photo_media_ids: list[UUID],
    requested_result: str,
    notes: str | None,
    ip_hash: str | None,
) -> tuple[PremisesCheck, bool]:
    """Record the visit; grant `verified` only when every rule holds. Returns (check, granted)."""
    biz = await repo.get_business(session, business_id, lock=True)
    if biz is None:
        raise NotFound("business.not_found")
    if set(checklist) != set(CHECKLIST_KEYS):
        raise _problems(("checklist", "premises.checklist_incomplete"))
    ids = list(dict.fromkeys(photo_media_ids))
    if ids:
        await media.ready_owned_assets(session, ids=ids, user_id=agent_id, purposes={"evidence"})
    distance: int | None = None
    if biz.lat is not None and biz.lng is not None:
        distance = haversine_m(visit_lat, visit_lng, biz.lat, biz.lng)

    failures: list[str] = []
    if not all(checklist.values()):
        failures.append("premises.checklist_failed")
    if not owner_consented:
        failures.append("premises.consent_missing")
    if len(ids) < MIN_PHOTOS:
        failures.append("premises.photos_missing")
    if distance is None:
        failures.append("premises.no_pin")
    elif distance > ctx.settings.agent_visit_max_distance_m:
        failures.append("premises.too_far")

    wants_pass = requested_result == "pass"
    if wants_pass and failures:
        raise _problems(*[("result", f) for f in failures])
    if biz.verification_tier in ("verified", "trusted") and wants_pass:
        raise AppError("verification.already_verified", status=409, title="Already verified")

    check = PremisesCheck(
        id=uuid7(),
        business_id=business_id,
        agent_user_id=agent_id,
        checklist=checklist,
        owner_consented=owner_consented,
        visit_lat=visit_lat,
        visit_lng=visit_lng,
        distance_m=distance,
        photo_media_ids=ids,
        result="pass" if wants_pass else requested_result,
        notes=(notes or "").strip() or None,
    )
    session.add(check)
    await session.flush()
    await audit.record(
        session,
        action="agent.premises_checked",
        entity_type="business",
        entity_id=business_id,
        actor_user_id=agent_id,
        ip_hash=ip_hash,
        meta={"result": check.result, "distance_m": distance or -1},
    )
    if wants_pass:
        await verification.agent_grant(
            session, biz, agent_id=agent_id, check_id=check.id, evidence=ids, ip_hash=ip_hash
        )
    return check, wants_pass


# ---------------------------------------------------------------- owner claims


async def my_claims(session: AsyncSession, *, now: datetime) -> list[dict[str, Any]]:
    return [
        {
            "id": o.id,
            "business_id": b.id,
            "business_name": b.name,
            "business_slug": b.slug,
            "expires_at": o.claim_expires_at,
            "created_at": o.created_at,
        }
        for o, b in await vrepo.claimable_onboardings(session, now)
    ]


async def _open_claim(
    session: AsyncSession, *, user_id: UUID, onboarding_id: UUID, now: datetime
) -> AgentOnboarding:
    probe = await vrepo.get_onboarding(session, onboarding_id)  # claimant policy: only mine
    if probe is None:
        raise NotFound("claim.not_found")
    await set_rls_context(session, user_id=user_id, business_id=probe.business_id)
    ob = await vrepo.get_onboarding(session, onboarding_id, lock=True)
    if ob is None or ob.status != "pending_claim":
        raise NotFound("claim.not_found")
    if ob.claim_expires_at <= now:
        raise AppError("claim.expired", status=410, title="This claim has expired")
    return ob


async def accept_claim(
    session: AsyncSession, *, user_id: UUID, onboarding_id: UUID, now: datetime, ip_hash: str | None
) -> UUID:
    ob = await _open_claim(session, user_id=user_id, onboarding_id=onboarding_id, now=now)
    biz = await repo.get_business(session, ob.business_id, lock=True)
    if biz is None or biz.status != "active":
        raise NotFound("claim.not_found")
    session.add(Membership(business_id=biz.id, user_id=user_id, role="owner"))
    ob.status, ob.claimed_by_user_id, ob.resolved_at = "claimed", user_id, now
    await session.flush()
    await verification.maybe_award_basic(session, biz)
    await audit.record(
        session,
        action="claim.accepted",
        entity_type="business",
        entity_id=biz.id,
        actor_user_id=user_id,
        ip_hash=ip_hash,
    )
    return biz.id


async def decline_claim(
    session: AsyncSession, *, user_id: UUID, onboarding_id: UUID, now: datetime, ip_hash: str | None
) -> None:
    """'This is not my shop' — the listing is closed and leaves search; the address stays taken."""
    ob = await _open_claim(session, user_id=user_id, onboarding_id=onboarding_id, now=now)
    biz = await repo.get_business(session, ob.business_id, lock=True)
    ob.status, ob.resolved_at = "declined", now
    if biz is not None:
        biz.status = "closed"
        await session.flush()
        await indexing.reindex(session, biz)
    await audit.record(
        session,
        action="claim.declined",
        entity_type="business",
        entity_id=ob.business_id,
        actor_user_id=user_id,
        ip_hash=ip_hash,
    )


# ---------------------------------------------------------------- QR kits


def new_kit_code() -> str:
    return "".join(secrets.choice(CROCKFORD) for _ in range(8))


async def create_kits(
    session: AsyncSession, *, actor_id: UUID, count: int, batch: str | None
) -> list[QrKit]:
    kits: dict[str, QrKit] = {}
    while len(kits) < count:
        code = new_kit_code()
        if code in kits or await vrepo.kit_by_code(session, code):
            continue
        kits[code] = QrKit(code=code, batch=batch, created_by_user_id=actor_id)
    session.add_all(kits.values())
    await session.flush()
    await audit.record(
        session,
        action="qr_kits.created",
        entity_type="qr_kit",
        actor_user_id=actor_id,
        meta={"count": count, "batch": batch or ""},
    )
    return list(kits.values())


async def assign_kit(
    session: AsyncSession,
    *,
    actor_id: UUID,
    business_id: UUID,
    code: str,
    now: datetime,
) -> QrKit:
    kit = await vrepo.kit_by_code(session, code.strip().upper(), lock=True)
    if kit is None:
        raise NotFound("qr_kit.not_found")
    if kit.status != "available":
        raise AppError("qr_kit.not_available", status=409, title="This kit is not available")
    biz = await repo.get_business(session, business_id, lock=True)
    if biz is None:
        raise NotFound("business.not_found")
    kit.status, kit.business_id = "assigned", business_id
    kit.assigned_by_user_id, kit.assigned_at = actor_id, now
    if biz.qr_kit_requested_at is None:
        biz.qr_kit_requested_at = now  # closes the free slug-change window (ADR-0019)
    await session.flush()
    await audit.record(
        session,
        action="qr_kit.assigned",
        entity_type="business",
        entity_id=business_id,
        actor_user_id=actor_id,
        meta={"code": kit.code},
    )
    return kit


async def void_kit(session: AsyncSession, *, actor_id: UUID, code: str) -> QrKit:
    kit = await vrepo.kit_by_code(session, code.strip().upper(), lock=True)
    if kit is None:
        raise NotFound("qr_kit.not_found")
    if kit.status == "assigned":
        raise AppError("qr_kit.in_use", status=409, title="Kit is assigned to a shop")
    kit.status = "void"
    await session.flush()
    await audit.record(
        session,
        action="qr_kit.voided",
        entity_type="qr_kit",
        entity_id=kit.id,
        actor_user_id=actor_id,
    )
    return kit


async def resolve_kit(session: AsyncSession, *, code: str) -> str:
    """QR scan → the shop's current slug (404 for unknown, void or closed)."""
    kit = await vrepo.kit_by_code(session, code.strip().upper())
    if kit is None or kit.status != "assigned" or kit.business_id is None:
        raise NotFound("qr_kit.not_found")
    biz = await repo.get_business(session, kit.business_id)
    if biz is None or biz.status != "active":
        raise NotFound("qr_kit.not_found")
    return biz.slug


async def kits_for_business(session: AsyncSession, business_id: UUID) -> list[QrKit]:
    return await vrepo.kits_of(session, business_id)


async def list_kits(
    session: AsyncSession, *, status: str | None, after_id: UUID | None, limit: int
) -> list[QrKit]:
    return await vrepo.list_kits(session, status=status, after_id=after_id, limit=limit)
