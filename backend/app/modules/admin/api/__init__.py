from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import BusinessCtx, IpHash, StaffPrincipal, require_permission
from app.core.pagination import decode_cursor, encode_cursor
from app.db.rls import set_rls_context
from app.db.session import DbSession
from app.modules.admin.schemas import (
    AuditEntryOut,
    AuditPage,
    ModerationIn,
    RoleGrantedOut,
    RoleGrantIn,
    RoleHolderOut,
    RoleRevokeIn,
    StatsOut,
)
from app.modules.audit import service as audit
from app.modules.businesses import service as businesses
from app.modules.businesses.schemas.verification import (
    DecisionIn,
    KitBatchIn,
    KitOut,
    KitPage,
    QaIn,
    QueueItemOut,
    QueuePage,
    RequestDetailOut,
    TierChangeIn,
    VerificationRequestOut,
)
from app.modules.identity import service as identity
from app.modules.identity.schemas import MfaResetIn

router = APIRouter(prefix="/admin", tags=["admin"])


def request_out(r: Any) -> VerificationRequestOut:
    return VerificationRequestOut(
        id=r.id,
        requested_tier=r.requested_tier,
        status=r.status,
        source=r.source,
        created_at=r.created_at,
        evidence_count=len(r.evidence_media_ids),
        decision_reason=r.decision_reason,
        decision_note=r.decision_note,
        qa_state=r.qa_state,
    )


Reviewer = Annotated[StaffPrincipal, Depends(require_permission("verification.review"))]
Granter = Annotated[StaffPrincipal, Depends(require_permission("verification.grant"))]
Revoker = Annotated[StaffPrincipal, Depends(require_permission("verification.revoke"))]
Moderator = Annotated[StaffPrincipal, Depends(require_permission("business.moderate"))]
AuditReader = Annotated[StaffPrincipal, Depends(require_permission("audit.read"))]
RoleManager = Annotated[StaffPrincipal, Depends(require_permission("roles.manage"))]
KitManager = Annotated[StaffPrincipal, Depends(require_permission("qr_kits.manage"))]
StatsReader = Annotated[StaffPrincipal, Depends(require_permission("stats.read"))]


def _role(staff: StaffPrincipal) -> str:
    return "admin" if "admin" in staff.roles else "moderator"


async def _scope(session: DbSession, staff: StaffPrincipal, business_id: UUID) -> None:
    """Act inside one shop: its tenant policies let staff write exactly this shop's rows."""
    await set_rls_context(session, user_id=staff.user_id, business_id=business_id)


def _time_cursor(cursor: str | None) -> tuple[datetime, UUID] | None:
    c = decode_cursor(cursor)
    return (datetime.fromisoformat(c["t"]), UUID(c["id"])) if c else None


# ------------------------------------------------------------ verification queue


@router.get(
    "/verification-queue",
    response_model=QueuePage,
    summary="Open verification requests, oldest first (or agent grants awaiting spot-check)",
)
async def verification_queue(
    staff: Reviewer,
    session: DbSession,
    status: Annotated[list[str] | None, Query()] = None,
    qa_pending: bool = False,
    business_id: UUID | None = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> QueuePage:
    rows, more = await businesses.verification.queue_view(
        session,
        statuses=status or ["pending", "needs_info"],
        qa_pending=qa_pending,
        business_id=business_id,
        cursor=_time_cursor(cursor),
        limit=limit,
    )
    items = [
        QueueItemOut(
            id=r.id,
            business_id=b.id,
            business_name=b.name,
            business_slug=b.slug,
            current_tier=b.verification_tier,
            requested_tier=r.requested_tier,
            status=r.status,
            source=r.source,
            created_at=r.created_at,
            evidence_count=len(r.evidence_media_ids),
            qa_state=r.qa_state,
        )
        for r, b in rows
    ]
    last = rows[-1][0] if rows else None
    return QueuePage(
        items=items,
        next_cursor=encode_cursor({"t": last.created_at.isoformat(), "id": str(last.id)})
        if more and last
        else None,
    )


@router.get(
    "/verification-requests/{request_id}",
    response_model=RequestDetailOut,
    summary="One request with evidence (short-lived signed URLs)",
)
async def request_detail(
    request_id: UUID, staff: Reviewer, session: DbSession, ctx: BusinessCtx, ip_hash: IpHash
) -> RequestDetailOut:
    d = await businesses.verification.request_detail(session, ctx, request_id=request_id)
    await audit.record(
        session,
        action="verification.evidence_viewed",
        entity_type="business",
        entity_id=d["business"].id,
        actor_user_id=staff.user_id,
        actor_type="admin",
        ip_hash=ip_hash,
        meta={"request": str(request_id)},
    )
    b, check = d["business"], d["premises_check"]
    return RequestDetailOut(
        request=request_out(d["request"]),
        business={
            "id": b.id,
            "name": b.name,
            "slug": b.slug,
            "tier": b.verification_tier,
            "status": b.status,
            "contact_phone": b.contact_phone,
            "address_hint": b.address_hint,
            "lat": b.lat,
            "lng": b.lng,
        },
        evidence=d["evidence"],
        premises_check={
            "id": check.id,
            "agent_user_id": check.agent_user_id,
            "checklist": check.checklist,
            "owner_consented": check.owner_consented,
            "distance_m": check.distance_m,
            "photo_count": len(check.photo_media_ids),
            "result": check.result,
            "notes": check.notes,
            "created_at": check.created_at,
        }
        if check
        else None,
        events=[
            {
                "id": e.id,
                "from_tier": e.from_tier,
                "to_tier": e.to_tier,
                "kind": e.kind,
                "by_role": e.by_role,
                "reason_code": e.reason_code,
                "at": e.at,
            }
            for e in d["events"]
        ],
    )


@router.post(
    "/verification-requests/{request_id}/decision",
    response_model=VerificationRequestOut,
    summary="Approve (needs both attestations), reject (with a reason) or ask for more",
)
async def decide(
    request_id: UUID, body: DecisionIn, staff: Reviewer, session: DbSession, ip_hash: IpHash
) -> VerificationRequestOut:
    bid = await businesses.verification.request_business_id(session, request_id)
    await _scope(session, staff, bid)
    req = await businesses.verification.decide(
        session,
        actor_id=staff.user_id,
        actor_role=_role(staff),
        request_id=request_id,
        decision=body.decision,
        identity_checked=body.identity_checked,
        premises_checked=body.premises_checked,
        reason=body.reason,
        note=body.note,
        ip_hash=ip_hash,
    )
    return request_out(req)


@router.post(
    "/verification-requests/{request_id}/qa",
    response_model=VerificationRequestOut,
    summary="Spot-check a verification an agent granted on site",
)
async def qa_review(
    request_id: UUID, body: QaIn, staff: Reviewer, session: DbSession, ip_hash: IpHash
) -> VerificationRequestOut:
    bid = await businesses.verification.request_business_id(session, request_id)
    await _scope(session, staff, bid)
    req = await businesses.verification.qa_review(
        session,
        actor_id=staff.user_id,
        actor_role=_role(staff),
        request_id=request_id,
        confirm=body.confirm,
        reason=body.reason,
        ip_hash=ip_hash,
    )
    return request_out(req)


async def _set_tier(
    business_id: UUID,
    body: TierChangeIn,
    staff: StaffPrincipal,
    session: DbSession,
    ctx: BusinessCtx,
    ip_hash: str | None,
) -> dict[str, str]:
    needed = "verification.grant" if body.tier in ("verified", "trusted") else "verification.revoke"
    if needed not in staff.permissions:
        from app.core.errors import Forbidden

        raise Forbidden("auth.role_required")
    await _scope(session, staff, business_id)
    biz = await businesses.verification.set_tier_directly(
        session,
        actor_id=staff.user_id,
        actor_role=_role(staff),
        business_id=business_id,
        tier=body.tier,
        reason=body.reason,
        ip_hash=ip_hash,
        min_trusted_days=ctx.settings.trusted_min_verified_days,
        can_trust="verification.trusted" in staff.permissions,
    )
    return {"business_id": str(biz.id), "tier": biz.verification_tier}


@router.post(
    "/businesses/{business_id}/verify",
    summary="Grant Verified directly after your own identity + premises checks",
)
async def verify_directly(
    business_id: UUID,
    staff: Granter,
    session: DbSession,
    ctx: BusinessCtx,
    ip_hash: IpHash,
    reason: Annotated[str, Query(min_length=3, max_length=40, pattern=r"^[a-z0-9_]+$")] = "checked",
) -> dict[str, str]:
    return await _set_tier(
        business_id, TierChangeIn(tier="verified", reason=reason), staff, session, ctx, ip_hash
    )


@router.post(
    "/businesses/{business_id}/tier",
    summary="Change a tier (Trusted needs admin + 30 days as Verified; downgrades need a reason)",
)
async def change_tier(
    business_id: UUID,
    body: TierChangeIn,
    staff: Reviewer,
    session: DbSession,
    ctx: BusinessCtx,
    ip_hash: IpHash,
) -> dict[str, str]:
    return await _set_tier(business_id, body, staff, session, ctx, ip_hash)


@router.post("/businesses/{business_id}/status", summary="Suspend, close or reinstate a shop")
async def moderate(
    business_id: UUID, body: ModerationIn, staff: Moderator, session: DbSession, ip_hash: IpHash
) -> dict[str, str]:
    await _scope(session, staff, business_id)
    biz = await businesses.verification.moderate_status(
        session,
        actor_id=staff.user_id,
        business_id=business_id,
        status=body.status,
        reason=body.reason,
        ip_hash=ip_hash,
    )
    return {"business_id": str(biz.id), "status": biz.status}


# ------------------------------------------------------------ audit, roles, stats


@router.get("/audit", response_model=AuditPage, summary="The audit log, newest first")
async def audit_log(
    staff: AuditReader,
    session: DbSession,
    entity_type: Annotated[str | None, Query(max_length=40)] = None,
    entity_id: UUID | None = None,
    actor_user_id: UUID | None = None,
    action: Annotated[str | None, Query(max_length=40, description="Action prefix")] = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> AuditPage:
    rows, more = await audit.list_entries(
        session,
        entity_type=entity_type,
        entity_id=entity_id,
        actor_user_id=actor_user_id,
        action_prefix=action,
        before=_time_cursor(cursor),
        limit=limit,
    )
    return AuditPage(
        items=[
            AuditEntryOut(
                id=r.id,
                at=r.at,
                action=r.action,
                entity_type=r.entity_type,
                entity_id=r.entity_id,
                actor_user_id=r.actor_user_id,
                actor_type=r.actor_type,
                meta=r.meta,
            )
            for r in rows
        ],
        next_cursor=encode_cursor({"t": rows[-1].at.isoformat(), "id": str(rows[-1].id)})
        if more and rows
        else None,
    )


@router.get("/users/roles", response_model=list[RoleHolderOut], summary="Who holds platform roles")
async def list_roles(
    staff: RoleManager, session: DbSession, role: str | None = None
) -> list[RoleHolderOut]:
    return [
        RoleHolderOut(user_id=u, role=r) for u, r in await identity.role_holders(session, role=role)
    ]


@router.post(
    "/users/roles",
    response_model=RoleGrantedOut,
    summary="Give the person with this phone a platform role",
)
async def grant_role(
    body: RoleGrantIn, staff: RoleManager, session: DbSession, ctx: BusinessCtx, ip_hash: IpHash
) -> RoleGrantedOut:
    from app.core.errors import AppError
    from app.core.phone import normalise_phone

    e164 = normalise_phone(body.phone, ctx.settings.default_country_code)
    if not e164:
        raise AppError("phone.invalid", status=422, title="Invalid phone number")
    user_id, changed = await identity.grant_role(session, phone_e164=e164, role=body.role)
    if changed:
        await audit.record(
            session,
            action="roles.granted",
            entity_type="user",
            entity_id=user_id,
            actor_user_id=staff.user_id,
            actor_type="admin",
            ip_hash=ip_hash,
            meta={"role": body.role},
        )
    return RoleGrantedOut(user_id=user_id, role=body.role, changed=changed)


@router.delete("/users/roles", status_code=204, summary="Take a platform role away")
async def revoke_role(
    body: RoleRevokeIn, staff: RoleManager, session: DbSession, ip_hash: IpHash
) -> Response:
    from app.core.errors import AppError

    if body.user_id == staff.user_id and body.role == "admin":
        raise AppError("roles.self_demotion", status=409, title="You cannot remove your own admin")
    if await identity.revoke_role(session, user_id=body.user_id, role=body.role):
        await audit.record(
            session,
            action="roles.revoked",
            entity_type="user",
            entity_id=body.user_id,
            actor_user_id=staff.user_id,
            actor_type="admin",
            ip_hash=ip_hash,
            meta={"role": body.role},
        )
    return Response(status_code=204)


@router.post(
    "/users/{user_id}/mfa/reset",
    status_code=204,
    summary="Clear a colleague's second factor (lost phone, no recovery codes)",
    description="They enrol again at next sign-in and lose every verified device now. "
    "Needs your own verified second factor; recorded in the audit log with the reason.",
)
async def reset_mfa(
    user_id: UUID, body: MfaResetIn, staff: RoleManager, session: DbSession, ip_hash: IpHash
) -> Response:
    await identity.mfa.admin_reset(
        session,
        target_user_id=user_id,
        admin_id=staff.user_id,
        reason=body.reason,
        ip_hash=ip_hash,
    )
    return Response(status_code=204)


@router.get("/stats", response_model=StatsOut, summary="Headline numbers for the admin home")
async def stats(staff: StatsReader, session: DbSession) -> StatsOut:
    return StatsOut(**await businesses.verification.platform_stats(session))


# ------------------------------------------------------------ QR kits


def _kit(k: object) -> KitOut:
    return KitOut(
        id=k.id,  # type: ignore[attr-defined]
        code=k.code,  # type: ignore[attr-defined]
        batch=k.batch,  # type: ignore[attr-defined]
        status=k.status,  # type: ignore[attr-defined]
        business_id=k.business_id,  # type: ignore[attr-defined]
        assigned_at=k.assigned_at,  # type: ignore[attr-defined]
        created_at=k.created_at,  # type: ignore[attr-defined]
    )


@router.post(
    "/qr-kits", status_code=201, response_model=list[KitOut], summary="Mint a batch of kits"
)
async def create_kits(body: KitBatchIn, staff: KitManager, session: DbSession) -> list[KitOut]:
    kits = await businesses.field.create_kits(
        session, actor_id=staff.user_id, count=body.count, batch=body.batch
    )
    return [_kit(k) for k in kits]


@router.get("/qr-kits", response_model=KitPage, summary="Kits by status")
async def list_kits(
    staff: KitManager,
    session: DbSession,
    status: Annotated[str | None, Query(pattern="^(available|assigned|void)$")] = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> KitPage:
    c = decode_cursor(cursor)
    kits = await businesses.field.list_kits(
        session, status=status, after_id=UUID(c["id"]) if c else None, limit=limit
    )
    page = kits[:limit]
    return KitPage(
        items=[_kit(k) for k in page],
        next_cursor=encode_cursor({"id": str(page[-1].id)}) if len(kits) > limit else None,
    )


@router.post("/qr-kits/{code}/void", response_model=KitOut, summary="Void an unassigned kit")
async def void_kit(code: str, staff: KitManager, session: DbSession) -> KitOut:
    return _kit(await businesses.field.void_kit(session, actor_id=staff.user_id, code=code))
