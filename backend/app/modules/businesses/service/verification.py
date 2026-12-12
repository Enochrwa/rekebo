"""Verification tiers (S3-05, PRD §5.4).

* `basic`   — automatic once the profile is complete.
* `verified` — a person checked identity AND premises: admin/moderator on an owner's request,
  admin directly, or a field agent on a passing premises check (spot-checked by an admin later).
* `trusted` — admin only, after `trusted_min_verified_days` as verified.
The badge cannot be bought: no plan capability, setting or payment path reaches this module."""

from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, Forbidden, NotFound
from app.modules.audit import service as audit
from app.modules.businesses import repo
from app.modules.businesses.models import Business
from app.modules.businesses.models.verification import VerificationRequest
from app.modules.businesses.repo import verification as vrepo
from app.modules.businesses.service import indexing
from app.modules.businesses.service.context import BusinessContext
from app.modules.media import service as media

TIER_ORDER = {"none": 0, "basic": 1, "verified": 2, "trusted": 3}
MIN_EVIDENCE = 2
REJECT_REASONS = {
    "id_unreadable",
    "id_mismatch",
    "premises_not_shown",
    "duplicate",
    "incomplete",
    "other",
}


def _problems(*pairs: tuple[str, str]) -> AppError:
    return AppError(
        "validation.failed",
        status=422,
        title="Validation failed",
        extra={"errors": [{"field": f, "code": c} for f, c in pairs]},
    )


def profile_complete(biz: Business, category_count: int) -> bool:
    has_place = (biz.lat is not None and biz.lng is not None) or bool(biz.address_hint)
    return bool(biz.name and biz.contact_phone and category_count > 0 and has_place)


async def _set_tier(
    session: AsyncSession,
    biz: Business,
    *,
    to_tier: str,
    kind: str,
    by_user_id: UUID | None,
    by_role: str,
    request_id: UUID | None = None,
    reason_code: str | None = None,
    evidence: list[UUID] | None = None,
    ip_hash: str | None = None,
) -> None:
    before = biz.verification_tier
    if before == to_tier:
        return
    biz.verification_tier = to_tier
    await session.flush()
    await vrepo.add_event(
        session,
        business_id=biz.id,
        from_tier=before,
        to_tier=to_tier,
        kind=kind,
        by_user_id=by_user_id,
        by_role=by_role,
        request_id=request_id,
        reason_code=reason_code,
        evidence_media_ids=evidence or [],
    )
    await audit.record(
        session,
        action=f"verification.{kind}",
        entity_type="business",
        entity_id=biz.id,
        actor_user_id=by_user_id,
        actor_type="user" if by_user_id else "system",
        ip_hash=ip_hash,
        meta={"from": before, "to": to_tier, "role": by_role, "reason": reason_code or ""},
    )
    await indexing.reindex(session, biz)


async def maybe_award_basic(session: AsyncSession, biz: Business) -> bool:
    """none -> basic when the profile is complete. Never touches a higher tier."""
    if biz.verification_tier != "none" or biz.status != "active":
        return False
    if not profile_complete(biz, len(await repo.category_ids_of(session, biz.id))):
        return False
    await _set_tier(
        session, biz, to_tier="basic", kind="auto_basic", by_user_id=None, by_role="system"
    )
    return True


async def status_view(session: AsyncSession, *, business_id: UUID) -> dict[str, Any]:
    biz = await _biz(session, business_id)
    reqs = await vrepo.requests_for(session, business_id)
    events = await vrepo.events_for(session, business_id)
    since = await vrepo.tier_since(session, business_id, biz.verification_tier)
    return {
        "tier": biz.verification_tier,
        "tier_since": since,
        "open_request": next((r for r in reqs if r.status in ("pending", "needs_info")), None),
        "requests": reqs,
        "events": events,
    }


async def _biz(session: AsyncSession, business_id: UUID, *, lock: bool = False) -> Business:
    biz = await repo.get_business(session, business_id, lock=lock)
    if biz is None:
        raise NotFound("business.not_found")
    return biz


async def submit_request(
    session: AsyncSession,
    *,
    user_id: UUID,
    business_id: UUID,
    evidence_media_ids: list[UUID],
    note: str | None,
    ip_hash: str | None,
) -> VerificationRequest:
    biz = await _biz(session, business_id, lock=True)
    if TIER_ORDER[biz.verification_tier] >= TIER_ORDER["verified"]:
        raise AppError("verification.already_verified", status=409, title="Already verified")
    if biz.verification_tier == "none":
        raise AppError(
            "verification.profile_incomplete",
            status=409,
            title="Complete your shop profile first",
        )
    ids = list(dict.fromkeys(evidence_media_ids))
    if len(ids) < MIN_EVIDENCE:
        raise _problems(("evidence_media_ids", "verification.evidence_required"))
    await media.ready_owned_assets(session, ids=ids, user_id=user_id, purposes={"evidence"})
    req = VerificationRequest(
        business_id=business_id,
        requested_tier="verified",
        status="pending",
        source="owner",
        submitted_by_user_id=user_id,
        evidence_media_ids=ids,
        note=(note or "").strip() or None,
    )
    try:
        async with session.begin_nested():
            session.add(req)
            await session.flush()
    except IntegrityError as exc:
        raise AppError(
            "verification.request_open", status=409, title="A request is already open"
        ) from exc
    await audit.record(
        session,
        action="verification.requested",
        entity_type="business",
        entity_id=business_id,
        actor_user_id=user_id,
        ip_hash=ip_hash,
        meta={"request": str(req.id)},
    )
    return req


async def add_evidence(
    session: AsyncSession, *, user_id: UUID, business_id: UUID, request_id: UUID, ids: list[UUID]
) -> VerificationRequest:
    """Owner answers a 'needs_info' request with more files; it goes back to pending."""
    req = await vrepo.get_request(session, request_id, lock=True)
    if req is None or req.business_id != business_id:
        raise NotFound("verification.not_found")
    if req.status != "needs_info":
        raise AppError("verification.not_waiting", status=409, title="Request is not waiting")
    fresh = [i for i in dict.fromkeys(ids) if i not in req.evidence_media_ids]
    await media.ready_owned_assets(session, ids=fresh, user_id=user_id, purposes={"evidence"})
    req.evidence_media_ids = [*req.evidence_media_ids, *fresh][:12]
    req.status = "pending"
    await session.flush()
    return req


async def withdraw(
    session: AsyncSession, *, user_id: UUID, business_id: UUID, request_id: UUID
) -> None:
    req = await vrepo.get_request(session, request_id, lock=True)
    if req is None or req.business_id != business_id:
        raise NotFound("verification.not_found")
    if req.status not in ("pending", "needs_info"):
        raise AppError("verification.not_open", status=409, title="Request is closed")
    req.status = "withdrawn"
    await session.flush()
    await audit.record(
        session,
        action="verification.withdrawn",
        entity_type="business",
        entity_id=business_id,
        actor_user_id=user_id,
        meta={"request": str(req.id)},
    )


# ---------------------------------------------------------------- staff side


async def queue_view(
    session: AsyncSession,
    *,
    statuses: list[str],
    qa_pending: bool,
    business_id: UUID | None = None,
    cursor: tuple[datetime, UUID] | None,
    limit: int,
) -> tuple[list[tuple[VerificationRequest, Business]], bool]:
    rows = await vrepo.queue(
        session,
        statuses=statuses,
        qa_pending=qa_pending,
        business_id=business_id,
        before=cursor,
        limit=limit,
    )
    return rows[:limit], len(rows) > limit


async def request_detail(
    session: AsyncSession, ctx: BusinessContext, *, request_id: UUID
) -> dict[str, Any]:
    req = await vrepo.get_request(session, request_id)
    if req is None:
        raise NotFound("verification.not_found")
    biz = await _biz(session, req.business_id)
    assets = await media.private_assets(session, ctx.media, list(req.evidence_media_ids))
    check = await vrepo.get_check(session, req.premises_check_id) if req.premises_check_id else None
    return {
        "request": req,
        "business": biz,
        "evidence": assets,
        "premises_check": check,
        "events": await vrepo.events_for(session, biz.id),
    }


async def decide(
    session: AsyncSession,
    *,
    actor_id: UUID,
    actor_role: str,
    request_id: UUID,
    decision: str,
    identity_checked: bool,
    premises_checked: bool,
    reason: str | None,
    note: str | None,
    ip_hash: str | None,
) -> VerificationRequest:
    req = await vrepo.get_request(session, request_id, lock=True)
    if req is None:
        raise NotFound("verification.not_found")
    if req.status not in ("pending", "needs_info"):
        raise AppError("verification.not_open", status=409, title="Request is closed")
    if req.submitted_by_user_id == actor_id:
        raise Forbidden("verification.self_review")
    biz = await _biz(session, req.business_id, lock=True)
    if decision == "approve":
        if not (identity_checked and premises_checked):
            raise _problems(("identity_checked", "verification.attestation_required"))
        req.status = "approved"
        await _set_tier(
            session,
            biz,
            to_tier="verified",
            kind="granted",
            by_user_id=actor_id,
            by_role=actor_role,
            request_id=req.id,
            evidence=list(req.evidence_media_ids),
            ip_hash=ip_hash,
        )
    elif decision == "reject":
        if reason not in REJECT_REASONS:
            raise _problems(("reason", "verification.reason_required"))
        req.status = "rejected"
    elif decision == "needs_info":
        if not (note or "").strip():
            raise _problems(("note", "verification.note_required"))
        req.status = "needs_info"
    else:  # pragma: no cover - schema restricts the value
        raise _problems(("decision", "verification.bad_decision"))
    req.reviewed_by_user_id, req.reviewed_at = actor_id, _now()
    req.decision_reason = reason
    req.decision_note = (note or "").strip() or None
    await session.flush()
    await audit.record(
        session,
        action=f"verification.request_{req.status}",
        entity_type="business",
        entity_id=biz.id,
        actor_user_id=actor_id,
        ip_hash=ip_hash,
        meta={"request": str(req.id), "reason": reason or ""},
    )
    return req


def _now() -> datetime:
    from app.core.clock import utcnow

    return utcnow()


async def set_tier_directly(
    session: AsyncSession,
    *,
    actor_id: UUID,
    actor_role: str,
    business_id: UUID,
    tier: str,
    reason: str,
    ip_hash: str | None,
    min_trusted_days: int,
    can_trust: bool,
) -> Business:
    """Admin grant / revoke / downgrade with a mandatory reason."""
    biz = await _biz(session, business_id, lock=True)
    cur = TIER_ORDER[biz.verification_tier]
    new = TIER_ORDER[tier]
    if new == cur:
        raise AppError("verification.no_change", status=409, title="Tier already set")
    if new > cur:
        if tier == "trusted":
            if not can_trust:
                raise Forbidden("verification.trusted_admin_only")
            since = await vrepo.tier_since(session, business_id, "verified")
            if (
                biz.verification_tier != "verified"
                or since is None
                or _now() - since < timedelta(days=min_trusted_days)
            ):
                raise AppError(
                    "verification.trusted_too_early",
                    status=409,
                    title="Not verified long enough for Trusted",
                )
        kind = "granted"
    else:
        kind = "revoked" if tier in ("none", "basic") else "downgraded"
    if tier == "basic" and kind == "granted":
        kind = "granted"
    open_req = await vrepo.open_request(session, business_id)
    if open_req is not None and tier in ("verified", "trusted") and new > cur:
        open_req.status = "approved" if tier == "verified" else open_req.status
        open_req.reviewed_by_user_id, open_req.reviewed_at = actor_id, _now()
    await _set_tier(
        session,
        biz,
        to_tier=tier,
        kind=kind,
        by_user_id=actor_id,
        by_role=actor_role,
        reason_code=reason[:40],
        ip_hash=ip_hash,
    )
    return biz


async def qa_review(
    session: AsyncSession,
    *,
    actor_id: UUID,
    actor_role: str,
    request_id: UUID,
    confirm: bool,
    reason: str | None,
    ip_hash: str | None,
) -> VerificationRequest:
    """Admin spot-check of a verification an agent granted on site."""
    req = await vrepo.get_request(session, request_id, lock=True)
    if req is None or req.qa_state != "pending":
        raise NotFound("verification.not_found")
    req.qa_by_user_id, req.qa_at = actor_id, _now()
    if confirm:
        req.qa_state = "confirmed"
    else:
        req.qa_state = "revoked"
        biz = await _biz(session, req.business_id, lock=True)
        await _set_tier(
            session,
            biz,
            to_tier="basic",
            kind="qa_revoked",
            by_user_id=actor_id,
            by_role=actor_role,
            request_id=req.id,
            reason_code=(reason or "qa_failed")[:40],
            ip_hash=ip_hash,
        )
    await session.flush()
    return req


async def agent_grant(
    session: AsyncSession,
    biz: Business,
    *,
    agent_id: UUID,
    check_id: UUID,
    evidence: list[UUID],
    ip_hash: str | None,
) -> VerificationRequest:
    """A passing premises check verifies the shop at once; an admin spot-checks it later."""
    req = VerificationRequest(
        business_id=biz.id,
        requested_tier="verified",
        status="approved",
        source="agent",
        submitted_by_user_id=agent_id,
        evidence_media_ids=evidence,
        premises_check_id=check_id,
        reviewed_by_user_id=agent_id,
        reviewed_at=_now(),
        qa_state="pending",
    )
    session.add(req)
    await session.flush()
    await _set_tier(
        session,
        biz,
        to_tier="verified",
        kind="granted",
        by_user_id=agent_id,
        by_role="agent",
        request_id=req.id,
        evidence=evidence,
        ip_hash=ip_hash,
    )
    return req


async def moderate_status(
    session: AsyncSession,
    *,
    actor_id: UUID,
    business_id: UUID,
    status: str,
    reason: str,
    ip_hash: str | None,
) -> Business:
    """Suspend / close / reinstate a shop (moderation). Leaves search at once when not active."""
    biz = await _biz(session, business_id, lock=True)
    before = biz.status
    if before == status:
        raise AppError("business.status_unchanged", status=409, title="Status already set")
    biz.status = status
    await session.flush()
    await indexing.reindex(session, biz)
    if status == "active":
        await maybe_award_basic(session, biz)
    await audit.record(
        session,
        action="business.moderated",
        entity_type="business",
        entity_id=biz.id,
        actor_user_id=actor_id,
        actor_type="admin",
        ip_hash=ip_hash,
        meta={"from": before, "to": status, "reason": reason},
    )
    return biz


async def platform_stats(session: AsyncSession) -> dict[str, Any]:
    return await vrepo.platform_stats(session)


async def request_business_id(session: AsyncSession, request_id: UUID) -> UUID:
    req = await vrepo.get_request(session, request_id)
    if req is None:
        raise NotFound("verification.not_found")
    return req.business_id
