"""Shared FastAPI dependencies (composition layer). Modules' routers import from here; this file
depends on module *service facades* only."""

from typing import Annotated

from fastapi import Depends, Request

from app.core.client_ip import client_ip
from app.core.clock import utcnow
from app.core.config import Settings
from app.core.errors import Forbidden, Unauthorized
from app.db.rls import set_rls_context
from app.db.session import DbSession
from app.modules.identity.service import IdentityContext, Principal, authenticate_access_token


def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_identity_context(request: Request) -> IdentityContext:
    ctx: IdentityContext = request.app.state.identity
    return ctx


IdentityCtx = Annotated[IdentityContext, Depends(get_identity_context)]


def request_ip_hash(request: Request, ctx: IdentityCtx) -> str | None:
    ip = client_ip(request, ctx.settings.trusted_proxy_count)
    return ctx.hasher.ip_hash(ip)


IpHash = Annotated[str | None, Depends(request_ip_hash)]


def _bearer(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    return token.strip() if scheme.lower() == "bearer" and token.strip() else None


async def current_principal(request: Request, session: DbSession, ctx: IdentityCtx) -> Principal:
    token = _bearer(request)
    if token is None:
        raise Unauthorized("auth.unauthorized")
    principal = await authenticate_access_token(session, ctx, token, now=utcnow())
    # Second line of defence (ADR-0003): policies read these transaction-local settings.
    await set_rls_context(session, user_id=principal.user_id)
    return principal


async def optional_principal(
    request: Request, session: DbSession, ctx: IdentityCtx
) -> Principal | None:
    if _bearer(request) is None:
        return None
    return await current_principal(request, session, ctx)


CurrentPrincipal = Annotated[Principal, Depends(current_principal)]
OptionalPrincipal = Annotated[Principal | None, Depends(optional_principal)]


def require_platform_role(*allowed: str):  # type: ignore[no-untyped-def]
    """`Depends(require_platform_role("admin"))` — deny by default."""

    async def _dep(principal: CurrentPrincipal) -> Principal:
        if not principal.roles.intersection(allowed):
            raise Forbidden("auth.role_required")
        return principal

    return _dep
