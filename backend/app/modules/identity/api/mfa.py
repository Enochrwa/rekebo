from fastapi import APIRouter, Response

from app.api.deps import CurrentPrincipal, IdentityCtx, IpHash
from app.core.clock import utcnow
from app.core.errors import AppError
from app.db.session import DbSession
from app.modules.identity import service
from app.modules.identity.schemas import (
    MfaCodeIn,
    MfaEnrolmentOut,
    MfaRecoveryCodesOut,
    MfaStatusOut,
    MfaVerifiedOut,
    MfaVerifyIn,
)

router = APIRouter(prefix="/me/mfa", tags=["me", "mfa"])


def _out(s: service.mfa.MfaStatus) -> MfaStatusOut:
    return MfaStatusOut(
        enrolled=s.enrolled,
        required=s.required,
        verified=s.verified,
        recovery_codes_left=s.recovery_codes_left,
        locked_until=s.locked_until,
    )


async def _status(
    principal: CurrentPrincipal, session: DbSession, ctx: IdentityCtx
) -> MfaStatusOut:
    return _out(
        await service.mfa.status(
            session,
            ctx,
            user_id=principal.user_id,
            roles=principal.roles,
            mfa_at=principal.mfa_at,
            now=utcnow(),
        )
    )


@router.get("", response_model=MfaStatusOut, summary="Second-factor state of this device")
async def get_status(
    principal: CurrentPrincipal, session: DbSession, ctx: IdentityCtx
) -> MfaStatusOut:
    return await _status(principal, session, ctx)


@router.post(
    "/enrol",
    response_model=MfaEnrolmentOut,
    summary="Start enrolling an authenticator app",
    description="Returns the secret once. Nothing is active until `/enrol/confirm` succeeds.",
)
async def begin(
    principal: CurrentPrincipal, session: DbSession, ctx: IdentityCtx, ip_hash: IpHash
) -> MfaEnrolmentOut:
    profile = await service.get_profile(session, principal.user_id, now=utcnow())
    phone = next((i.masked for i in profile.identifiers if i.primary), "account")
    out = await service.mfa.begin_enrolment(
        session,
        ctx,
        user_id=principal.user_id,
        account_label=phone,
        ip_hash=ip_hash,
        now=utcnow(),
    )
    return MfaEnrolmentOut(secret=out.secret, otpauth_uri=out.otpauth_uri)


@router.post(
    "/enrol/confirm",
    response_model=MfaRecoveryCodesOut,
    summary="Prove the app works; returns the recovery codes (once)",
)
async def confirm(
    body: MfaCodeIn,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: IdentityCtx,
    ip_hash: IpHash,
    response: Response,
) -> MfaRecoveryCodesOut:
    codes = await service.mfa.confirm_enrolment(
        session,
        ctx,
        user_id=principal.user_id,
        family_id=principal.session_id,
        code=body.code,
        ip_hash=ip_hash,
        now=utcnow(),
    )
    response.headers["Cache-Control"] = "no-store"
    s = await service.mfa.status(
        session,
        ctx,
        user_id=principal.user_id,
        roles=principal.roles,
        mfa_at=utcnow(),
        now=utcnow(),
    )
    return MfaRecoveryCodesOut(recovery_codes=codes, status=_out(s))


@router.post(
    "/verify",
    response_model=MfaVerifiedOut,
    summary="Step-up: unlock staff routes on this device",
    description="Send `code` (6 digits) or `recovery_code`. 401 `mfa.code_invalid`; "
    "429 `mfa.locked` after repeated wrong codes.",
)
async def verify(
    body: MfaVerifyIn,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: IdentityCtx,
    ip_hash: IpHash,
) -> MfaVerifiedOut:
    if bool(body.code) == bool(body.recovery_code):
        raise AppError("mfa.one_code_required", status=422, title="Send a code or a recovery code")
    now = utcnow()
    left = await service.mfa.verify(
        session,
        ctx,
        user_id=principal.user_id,
        family_id=principal.session_id,
        code=body.code,
        recovery_code=body.recovery_code,
        ip_hash=ip_hash,
        now=now,
    )
    s = await service.mfa.status(
        session, ctx, user_id=principal.user_id, roles=principal.roles, mfa_at=now, now=now
    )
    return MfaVerifiedOut(status=_out(s), recovery_codes_left=left)


@router.post(
    "/recovery-codes",
    response_model=MfaRecoveryCodesOut,
    summary="Replace the recovery codes (needs a current authenticator code)",
)
async def regenerate(
    body: MfaCodeIn,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: IdentityCtx,
    ip_hash: IpHash,
    response: Response,
) -> MfaRecoveryCodesOut:
    now = utcnow()
    codes = await service.mfa.regenerate_recovery_codes(
        session, ctx, user_id=principal.user_id, code=body.code, ip_hash=ip_hash, now=now
    )
    response.headers["Cache-Control"] = "no-store"
    return MfaRecoveryCodesOut(recovery_codes=codes, status=await _status(principal, session, ctx))


@router.delete("", status_code=204, summary="Turn the second factor off (not for platform staff)")
async def disable(
    body: MfaCodeIn,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: IdentityCtx,
    ip_hash: IpHash,
) -> Response:
    await service.mfa.disable(
        session,
        ctx,
        user_id=principal.user_id,
        roles=principal.roles,
        code=body.code,
        ip_hash=ip_hash,
        now=utcnow(),
    )
    return Response(status_code=204)
