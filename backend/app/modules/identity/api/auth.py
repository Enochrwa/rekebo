from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Request, Response
from fastapi.responses import JSONResponse

from app.api.deps import IdentityCtx, IpHash, current_principal
from app.core.clock import utcnow
from app.core.errors import Unauthorized
from app.core.idempotency import begin_idempotent
from app.core.security import new_csrf_token
from app.db.session import DbSession
from app.modules.identity import service
from app.modules.identity.api import cookies
from app.modules.identity.api.mappers import me_out
from app.modules.identity.schemas import (
    AuthTokensOut,
    CsrfOut,
    OtpRequestIn,
    OtpRequestOut,
    OtpVerifyIn,
    RefreshIn,
)

router = APIRouter(prefix="/auth", tags=["auth"])

RESEND_AFTER = 30


def _accept_language(value: str | None) -> str:
    return (value or "rw").split(",")[0].split("-")[0].strip().lower()[:2] or "rw"


@router.post(
    "/otp/request",
    status_code=202,
    response_model=OtpRequestOut,
    summary="Request a one-time code",
    description=(
        "Always answers 202 for a well-formed number, whether or not an account exists "
        "(no enumeration). Throttled per phone, per IP and by a daily channel budget (429)."
    ),
)
async def request_otp(
    body: OtpRequestIn,
    session: DbSession,
    ctx: IdentityCtx,
    ip_hash: IpHash,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    accept_language: Annotated[str | None, Header()] = None,
) -> OtpRequestOut | JSONResponse:
    e164 = service.parse_phone(body.phone, ctx)
    handle = await begin_idempotent(
        session,
        key=idempotency_key,
        principal=f"ip:{ip_hash or 'unknown'}",
        fingerprint=f"POST /v1/auth/otp/request|{e164}|{body.channel}|{body.purpose}",
    )
    if handle.replay is not None:
        return JSONResponse(handle.replay.body, status_code=handle.replay.status_code)
    expires_in = await service.request_otp(
        session,
        ctx,
        phone=body.phone,
        requested_channel=body.channel,
        purpose=body.purpose,
        ip_hash=ip_hash,
        lang=_accept_language(accept_language),
        now=utcnow(),
    )
    out = OtpRequestOut(expires_in=expires_in, resend_after=RESEND_AFTER)
    await handle.complete(202, out.model_dump(mode="json"))
    return out


async def _tokens_response(
    request: Request,
    response: Response,
    ctx: service.IdentityContext,
    session: DbSession,
    pair: service.TokenPair,
    user_id: UUID,
    *,
    is_new_user: bool,
) -> AuthTokensOut:
    profile = await service.get_profile(session, user_id, now=utcnow())
    web = cookies.is_web_client(request)
    csrf: str | None = None
    refresh_in_body: str | None = pair.refresh_token
    if web:
        csrf = new_csrf_token()
        cookies.set_session_cookies(
            response, ctx.settings, refresh_token=pair.refresh_token, csrf_token=csrf
        )
        refresh_in_body = None
    response.headers["Cache-Control"] = "no-store"
    return AuthTokensOut(
        access_token=pair.access_token,
        expires_in=pair.expires_in,
        session_id=pair.session_id,
        refresh_token=refresh_in_body,
        csrf_token=csrf,
        is_new_user=is_new_user,
        user=me_out(profile),
    )


@router.post(
    "/otp/verify",
    response_model=AuthTokensOut,
    summary="Verify the code and sign in (creates the account on first use)",
    description=(
        "First sign-in requires `age_confirmed` and the required consents at their current "
        "version (see `GET /v1/meta/consent-purposes`); otherwise 422 `consent.required` and the "
        "code stays valid. Web clients (`X-Client: web/…`) receive the refresh token as an "
        "httpOnly cookie; mobile receives it in the body."
    ),
)
async def verify_otp(
    body: OtpVerifyIn,
    request: Request,
    response: Response,
    session: DbSession,
    ctx: IdentityCtx,
    ip_hash: IpHash,
    x_client: Annotated[str | None, Header()] = None,
    accept_language: Annotated[str | None, Header()] = None,
) -> AuthTokensOut:
    result = await service.verify_otp(
        session,
        ctx,
        phone=body.phone,
        code=body.code,
        device_label=body.device_label,
        client=x_client,
        ip_hash=ip_hash,
        lang=_accept_language(accept_language),
        consents=[service.ConsentRequest(c.purpose, c.version, c.granted) for c in body.consents],
        age_confirmed=body.age_confirmed,
        now=utcnow(),
    )
    return await _tokens_response(
        request,
        response,
        ctx,
        session,
        result.tokens,
        result.user.id,
        is_new_user=result.is_new_user,
    )


def _refresh_token_from(request: Request, body: RefreshIn | None) -> tuple[str, bool]:
    """Returns (token, from_cookie). Cookie-sourced tokens require the CSRF double-submit."""
    if body is not None and body.refresh_token:
        return body.refresh_token, False
    cookie = request.cookies.get(cookies.REFRESH_COOKIE)
    if cookie:
        cookies.require_csrf(request)
        return cookie, True
    raise Unauthorized("auth.refresh_missing")


@router.get(
    "/csrf",
    response_model=CsrfOut,
    summary="Recover the CSRF token after a page reload (web)",
    description=(
        "Returns the token matching the httpOnly `rekebo_csrf` cookie so a reloaded SPA can call "
        "`/auth/refresh`. Safe: CORS only lets the configured web origin read the response."
    ),
)
async def csrf(request: Request, response: Response) -> CsrfOut:
    response.headers["Cache-Control"] = "no-store"
    return CsrfOut(csrf_token=request.cookies.get(cookies.CSRF_COOKIE))


@router.post(
    "/refresh",
    response_model=AuthTokensOut,
    summary="Rotate the refresh token",
    description=(
        "Each refresh token works once. Replaying an already-used token revokes the whole "
        "session family (`401 auth.refresh_reused`). A replay within a few seconds of the first "
        "use answers `409 auth.refresh_in_flight` — retry with the newest token."
    ),
)
async def refresh(
    request: Request,
    response: Response,
    session: DbSession,
    ctx: IdentityCtx,
    ip_hash: IpHash,
    body: RefreshIn | None = None,
    x_client: Annotated[str | None, Header()] = None,
) -> AuthTokensOut:
    token, _ = _refresh_token_from(request, body)
    pair, user_id = await service.refresh_session(
        session, ctx, refresh_token=token, client=x_client, ip_hash=ip_hash, now=utcnow()
    )
    return await _tokens_response(request, response, ctx, session, pair, user_id, is_new_user=False)


@router.post("/logout", status_code=204, summary="Sign out this device")
async def logout(
    request: Request,
    response: Response,
    session: DbSession,
    ctx: IdentityCtx,
    ip_hash: IpHash,
    body: RefreshIn | None = None,
) -> Response:
    """Works with only a refresh token (the access token may have expired) or with a valid
    access token; always clears the web cookies."""
    now = utcnow()
    has_bearer = request.headers.get("authorization", "").lower().startswith("bearer ")
    if has_bearer:
        principal = await current_principal(request, session, ctx)
        await service.logout_family(
            session,
            user_id=principal.user_id,
            family_id=principal.session_id,
            reason="logout",
            now=now,
            ip_hash=ip_hash,
        )
    else:
        token, _ = _refresh_token_from(request, body)
        await service.logout_by_refresh_token(
            session, refresh_token=token, now=now, ip_hash=ip_hash
        )
    out = Response(status_code=204)
    cookies.clear_session_cookies(out, ctx.settings)
    return out
