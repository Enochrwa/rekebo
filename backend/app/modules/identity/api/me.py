from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Response

from app.api.deps import CurrentPrincipal, IdentityCtx, IpHash
from app.core.clock import utcnow
from app.db.session import DbSession
from app.modules.identity import service
from app.modules.identity.api.mappers import me_out
from app.modules.identity.schemas import (
    ConsentPurposeOut,
    ConsentStatusOut,
    ConsentsUpdateIn,
    MeOut,
    MeUpdateIn,
    RevokedOut,
    SessionOut,
)

router = APIRouter(prefix="/me", tags=["me"])
public_router = APIRouter(prefix="/meta", tags=["meta"])


@router.get("", response_model=MeOut, summary="Current user")
async def get_me(principal: CurrentPrincipal, session: DbSession) -> MeOut:
    return me_out(await service.get_profile(session, principal.user_id, now=utcnow()))


@router.patch("", response_model=MeOut, summary="Update display name / language")
async def patch_me(body: MeUpdateIn, principal: CurrentPrincipal, session: DbSession) -> MeOut:
    fields = body.model_fields_set
    profile = await service.update_profile(
        session,
        principal.user_id,
        display_name=body.display_name,
        clear_display_name="display_name" in fields and body.display_name is None,
        lang=body.lang,
        now=utcnow(),
    )
    return me_out(profile)


@router.get("/sessions", response_model=list[SessionOut], summary="Signed-in devices")
async def list_my_sessions(principal: CurrentPrincipal, session: DbSession) -> list[SessionOut]:
    rows = await service.list_sessions(session, user_id=principal.user_id, now=utcnow())
    return [
        SessionOut(
            id=r.family_id,
            device_label=r.device_label,
            client=r.client,
            created_at=r.family_created_at,
            last_seen_at=r.last_seen_at,
            current=r.family_id == principal.session_id,
        )
        for r in rows
    ]


@router.delete("/sessions/{session_id}", status_code=204, summary="Sign out one device")
async def revoke_my_session(
    session_id: UUID, principal: CurrentPrincipal, session: DbSession, ip_hash: IpHash
) -> Response:
    await service.revoke_session(
        session, user_id=principal.user_id, family_id=session_id, now=utcnow(), ip_hash=ip_hash
    )
    return Response(status_code=204)


@router.delete("/sessions", response_model=RevokedOut, summary="Sign out all other devices")
async def revoke_other_sessions(
    principal: CurrentPrincipal, session: DbSession, ip_hash: IpHash
) -> RevokedOut:
    count = await service.revoke_other_sessions(
        session,
        user_id=principal.user_id,
        keep_family=principal.session_id,
        now=utcnow(),
        ip_hash=ip_hash,
    )
    return RevokedOut(revoked=count)


def _consent_out(s: service.ConsentStatus) -> ConsentStatusOut:
    return ConsentStatusOut(
        purpose=s.purpose,
        required=s.required,
        current_version=s.current_version,
        granted=s.granted,
        granted_version=s.granted_version,
        granted_at=s.granted_at,
        up_to_date=s.up_to_date,
    )


@router.get("/consents", response_model=list[ConsentStatusOut], summary="Consent ledger status")
async def get_consents(principal: CurrentPrincipal, session: DbSession) -> list[ConsentStatusOut]:
    return [
        _consent_out(s) for s in await service.status_for(session, principal.user_id, now=utcnow())
    ]


@router.put(
    "/consents",
    response_model=list[ConsentStatusOut],
    summary="Grant or withdraw consents (idempotent)",
    description=(
        "Granting requires the *current* version (409 `consent.version_stale` otherwise). "
        "Required purposes (terms, privacy) cannot be withdrawn here."
    ),
)
async def put_consents(
    body: ConsentsUpdateIn,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: IdentityCtx,
    ip_hash: IpHash,
    x_client: Annotated[str | None, Header()] = None,
    accept_language: Annotated[str | None, Header()] = None,
) -> list[ConsentStatusOut]:
    now = utcnow()
    await service.apply_consents(
        session,
        principal.user_id,
        [service.ConsentRequest(i.purpose, i.version, i.granted) for i in body.items],
        evidence={
            "client": (x_client or "")[:80],
            "lang": (accept_language or "rw")[:5],
            "via": "me_consents",
        },
        now=now,
        ip_hash=ip_hash,
    )
    return [_consent_out(s) for s in await service.status_for(session, principal.user_id, now=now)]


@public_router.get(
    "/consent-purposes",
    response_model=list[ConsentPurposeOut],
    summary="Current consent purposes and versions (public)",
)
async def consent_purposes(session: DbSession) -> list[ConsentPurposeOut]:
    notices = await service.current_purposes(session, now=utcnow())
    return [
        ConsentPurposeOut(
            purpose=n.purpose,
            version=n.version,
            required=n.required,
            effective_from=n.effective_from,
        )
        for n in notices
    ]
