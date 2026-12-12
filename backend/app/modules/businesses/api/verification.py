from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response

from app.api.deps import (
    BusinessCtx,
    BusinessPrincipal,
    CurrentPrincipal,
    IpHash,
    StaffPrincipal,
    require_agent_of,
    require_membership,
    require_permission,
)
from app.core.clock import utcnow
from app.db.session import DbSession
from app.modules.businesses import service
from app.modules.businesses.schemas import BusinessOut, BusinessUpdateIn, HoursReplaceIn
from app.modules.businesses.schemas.verification import (
    AgentBusinessOut,
    AgentOnboardIn,
    AssignKitIn,
    ClaimOut,
    EvidenceIn,
    KitOut,
    OnboardedOut,
    PremisesCheckIn,
    PremisesResultOut,
    VerificationRequestIn,
    VerificationRequestOut,
    VerificationStatusOut,
)
from app.modules.businesses.service import field, verification

Managers = Annotated[BusinessPrincipal, Depends(require_membership("owner", "manager"))]
Owners = Annotated[BusinessPrincipal, Depends(require_membership("owner"))]
Staff = Annotated[BusinessPrincipal, Depends(require_membership())]
AgentOf = Annotated[BusinessPrincipal, Depends(require_agent_of())]
AgentUser = Annotated[StaffPrincipal, Depends(require_permission("agent.onboard"))]

owner_router = APIRouter(prefix="/businesses/{business_id}", tags=["verification"])
claims_router = APIRouter(prefix="/me", tags=["me"])
agent_router = APIRouter(prefix="/agent", tags=["agent"])


def request_out(r: object) -> VerificationRequestOut:
    return VerificationRequestOut(
        id=r.id,  # type: ignore[attr-defined]
        requested_tier=r.requested_tier,  # type: ignore[attr-defined]
        status=r.status,  # type: ignore[attr-defined]
        source=r.source,  # type: ignore[attr-defined]
        created_at=r.created_at,  # type: ignore[attr-defined]
        evidence_count=len(r.evidence_media_ids),  # type: ignore[attr-defined]
        decision_reason=r.decision_reason,  # type: ignore[attr-defined]
        decision_note=r.decision_note,  # type: ignore[attr-defined]
        qa_state=r.qa_state,  # type: ignore[attr-defined]
    )


@owner_router.get(
    "/verification", response_model=VerificationStatusOut, summary="Tier, open request, history"
)
async def verification_status(p: Staff, session: DbSession) -> VerificationStatusOut:
    v = await verification.status_view(session, business_id=p.business_id)
    return VerificationStatusOut(
        tier=v["tier"],
        tier_since=v["tier_since"],
        open_request=request_out(v["open_request"]) if v["open_request"] else None,
        requests=[request_out(r) for r in v["requests"]],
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
            for e in v["events"]
        ],
    )


@owner_router.post(
    "/verification-requests",
    status_code=201,
    response_model=VerificationRequestOut,
    summary="Ask for the Verified badge (owner). It cannot be bought.",
    description=(
        "Evidence = READY uploads with purpose `evidence` (ID document + a premises photo, 2-10). "
        "A person from the Rekebo team reviews it; the badge is never sold."
    ),
)
async def request_verification(
    body: VerificationRequestIn, p: Owners, session: DbSession, ip_hash: IpHash
) -> VerificationRequestOut:
    req = await verification.submit_request(
        session,
        user_id=p.user_id,
        business_id=p.business_id,
        evidence_media_ids=body.evidence_media_ids,
        note=body.note,
        ip_hash=ip_hash,
    )
    return request_out(req)


@owner_router.post(
    "/verification-requests/{request_id}/evidence",
    response_model=VerificationRequestOut,
    summary="Send more files when the team asked for them",
)
async def add_evidence(
    request_id: UUID, body: EvidenceIn, p: Owners, session: DbSession
) -> VerificationRequestOut:
    req = await verification.add_evidence(
        session,
        user_id=p.user_id,
        business_id=p.business_id,
        request_id=request_id,
        ids=body.media_ids,
    )
    return request_out(req)


@owner_router.delete(
    "/verification-requests/{request_id}", status_code=204, summary="Withdraw a request"
)
async def withdraw_request(request_id: UUID, p: Owners, session: DbSession) -> Response:
    await verification.withdraw(
        session, user_id=p.user_id, business_id=p.business_id, request_id=request_id
    )
    return Response(status_code=204)


# ------------------------------------------------------------------ claims (owner)


@claims_router.get("/claims", response_model=list[ClaimOut], summary="Shops an agent set up for me")
async def my_claims(principal: CurrentPrincipal, session: DbSession) -> list[ClaimOut]:
    return [ClaimOut(**c) for c in await field.my_claims(session, now=utcnow())]


@claims_router.post("/claims/{claim_id}/accept", summary="This is my shop — make me its owner")
async def accept_claim(
    claim_id: UUID, principal: CurrentPrincipal, session: DbSession, ip_hash: IpHash
) -> dict[str, UUID]:
    bid = await field.accept_claim(
        session, user_id=principal.user_id, onboarding_id=claim_id, now=utcnow(), ip_hash=ip_hash
    )
    return {"business_id": bid}


@claims_router.post("/claims/{claim_id}/decline", status_code=204, summary="Not my shop")
async def decline_claim(
    claim_id: UUID, principal: CurrentPrincipal, session: DbSession, ip_hash: IpHash
) -> Response:
    await field.decline_claim(
        session, user_id=principal.user_id, onboarding_id=claim_id, now=utcnow(), ip_hash=ip_hash
    )
    return Response(status_code=204)


# ------------------------------------------------------------------ field agent


@agent_router.post(
    "/onboard-business",
    status_code=201,
    response_model=OnboardedOut,
    summary="Create a shop for an owner who is not on Rekebo yet (agent)",
)
async def onboard_business(
    body: AgentOnboardIn, agent: AgentUser, session: DbSession, ctx: BusinessCtx, ip_hash: IpHash
) -> OnboardedOut:
    biz, ob = await field.onboard(
        session,
        ctx,
        agent_id=agent.user_id,
        data=body.business,
        owner_phone=body.owner_phone,
        now=utcnow(),
        ip_hash=ip_hash,
    )
    return OnboardedOut(business_id=biz.id, slug=biz.slug, claim_expires_at=ob.claim_expires_at)


@agent_router.get(
    "/my-businesses", response_model=list[AgentBusinessOut], summary="Shops I onboarded"
)
async def my_businesses(agent: AgentUser, session: DbSession) -> list[AgentBusinessOut]:
    return [
        AgentBusinessOut(**b) for b in await field.agent_businesses(session, agent_id=agent.user_id)
    ]


@agent_router.get("/businesses/{business_id}", response_model=BusinessOut, summary="One of mine")
async def agent_get_business(
    p: AgentOf, session: DbSession, ctx: BusinessCtx, lang: str = "rw"
) -> BusinessOut:
    return BusinessOut(
        **await service.member_view(
            session, ctx, business_id=p.business_id, role="agent", lang=lang
        )
    )


@agent_router.patch(
    "/businesses/{business_id}", response_model=BusinessOut, summary="Edit one of mine"
)
async def agent_patch_business(
    body: BusinessUpdateIn,
    p: AgentOf,
    session: DbSession,
    ctx: BusinessCtx,
    ip_hash: IpHash,
    lang: str = "rw",
) -> BusinessOut:
    await service.update_business(
        session, ctx, user_id=p.user_id, business_id=p.business_id, data=body, ip_hash=ip_hash
    )
    return BusinessOut(
        **await service.member_view(
            session, ctx, business_id=p.business_id, role="agent", lang=lang
        )
    )


@agent_router.put("/businesses/{business_id}/hours", status_code=204, summary="Set opening hours")
async def agent_put_hours(body: HoursReplaceIn, p: AgentOf, session: DbSession) -> Response:
    await service.replace_hours(
        session, user_id=p.user_id, business_id=p.business_id, hours=body.hours
    )
    return Response(status_code=204)


@agent_router.post(
    "/businesses/{business_id}/verify-premises",
    response_model=PremisesResultOut,
    summary="Record the on-site check; a passing check verifies the shop",
    description=(
        "Pass needs: every checklist item true, owner consent, >=3 `evidence` photos, and the "
        "visit GPS within the configured distance of the shop pin. A failing or follow-up visit is "
        "recorded without changing the tier. Grants are spot-checked by an admin afterwards."
    ),
)
async def verify_premises(
    body: PremisesCheckIn, p: AgentOf, session: DbSession, ctx: BusinessCtx, ip_hash: IpHash
) -> PremisesResultOut:
    check, granted = await field.verify_premises(
        session,
        ctx,
        agent_id=p.user_id,
        business_id=p.business_id,
        checklist=body.checklist,
        owner_consented=body.owner_consented,
        visit_lat=body.visit_lat,
        visit_lng=body.visit_lng,
        photo_media_ids=body.photo_media_ids,
        requested_result=body.result,
        notes=body.notes,
        ip_hash=ip_hash,
    )
    return PremisesResultOut(
        id=check.id, result=check.result, verified=granted, distance_m=check.distance_m
    )


@agent_router.post(
    "/businesses/{business_id}/qr-kit", response_model=KitOut, summary="Hand a QR kit to this shop"
)
async def assign_kit(body: AssignKitIn, p: AgentOf, session: DbSession) -> KitOut:
    kit = await field.assign_kit(
        session, actor_id=p.user_id, business_id=p.business_id, code=body.code, now=utcnow()
    )
    return KitOut(
        id=kit.id,
        code=kit.code,
        batch=kit.batch,
        status=kit.status,
        business_id=kit.business_id,
        assigned_at=kit.assigned_at,
        created_at=kit.created_at,
    )


routers = [owner_router, claims_router, agent_router]
