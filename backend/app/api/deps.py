"""Shared FastAPI dependencies (composition layer). Modules' routers import from here; this file
depends on module *service facades* only."""

from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request

from app.core.client_ip import client_ip
from app.core.clock import utcnow
from app.core.config import Settings
from app.core.errors import Forbidden, NotFound, Unauthorized
from app.db.rls import set_rls_context
from app.db.session import DbSession
from app.modules.admin.permissions import allows, permissions_of
from app.modules.businesses import service as businesses
from app.modules.identity import service as identity_service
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


async def enforce_staff_mfa(principal: Principal, session: DbSession, ctx: IdentityContext) -> None:
    """Platform staff must have passed their second factor on this device (S11-02). The
    check runs AFTER the role check, so a person without the role learns nothing about MFA."""
    await identity_service.mfa.require_step_up(
        session,
        ctx,
        user_id=principal.user_id,
        roles=principal.roles,
        mfa_at=principal.mfa_at,
        now=utcnow(),
    )


async def require_recent_mfa_if_enrolled(
    principal: CurrentPrincipal, session: DbSession, ctx: IdentityCtx
) -> Principal:
    """Dependency for sensitive self-service routes (data export, account deletion)."""
    await identity_service.mfa.require_recent_if_enrolled(
        session, ctx, user_id=principal.user_id, mfa_at=principal.mfa_at, now=utcnow()
    )
    return principal


StepUpPrincipal = Annotated[Principal, Depends(require_recent_mfa_if_enrolled)]


def require_platform_role(*allowed: str):  # type: ignore[no-untyped-def]
    """`Depends(require_platform_role("admin"))` — deny by default."""

    async def _dep(principal: CurrentPrincipal, session: DbSession, ctx: IdentityCtx) -> Principal:
        if not principal.roles.intersection(allowed):
            raise Forbidden("auth.role_required")
        await enforce_staff_mfa(principal, session, ctx)
        return principal

    return _dep


@dataclass(frozen=True)
class StaffPrincipal:
    """A platform-staff caller (admin, moderator or agent) with the permissions their roles give."""

    user_id: UUID
    roles: frozenset[str]
    permissions: frozenset[str]


def require_permission(*needed: str):  # type: ignore[no-untyped-def]
    """`Depends(require_permission("verification.review"))` — ANY listed permission suffices.

    On success the transaction's RLS context carries the caller's platform roles, which is what
    lets the staff policies on verification/agent tables (and cross-shop reads) apply — and only
    for this request (ADR-0020)."""

    async def _dep(
        principal: CurrentPrincipal, session: DbSession, ctx: IdentityCtx
    ) -> StaffPrincipal:
        if not any(allows(principal.roles, n) for n in needed):
            raise Forbidden("auth.role_required")
        await enforce_staff_mfa(principal, session, ctx)
        await set_rls_context(
            session, user_id=principal.user_id, platform_roles=frozenset(principal.roles)
        )
        return StaffPrincipal(principal.user_id, principal.roles, permissions_of(principal.roles))

    return _dep


def require_agent_of(*, allow_staff: bool = False):  # type: ignore[no-untyped-def]
    """Route with `{business_id}`: the caller must be the field agent who onboarded this shop
    (or, with `allow_staff`, an admin/moderator). Switches RLS to the shop so the agent can edit
    exactly that shop and nothing else. Anyone else gets 404 — never a hint the shop exists."""

    async def _dep(
        business_id: UUID, principal: CurrentPrincipal, session: DbSession, ctx: IdentityCtx
    ) -> BusinessPrincipal:
        is_agent = allows(principal.roles, "agent.onboard")
        is_staff = allow_staff and allows(principal.roles, "business.moderate")
        if not (is_agent or is_staff):
            raise Forbidden("auth.role_required")
        await enforce_staff_mfa(principal, session, ctx)
        await set_rls_context(
            session, user_id=principal.user_id, platform_roles=frozenset(principal.roles)
        )
        if not is_staff and not await businesses.is_onboarding_agent(
            session, agent_id=principal.user_id, business_id=business_id
        ):
            raise NotFound("business.not_found")
        await set_rls_context(session, user_id=principal.user_id, business_id=business_id)
        return BusinessPrincipal(principal.user_id, business_id, "agent")

    return _dep


def get_business_context(request: Request) -> businesses.BusinessContext:
    ctx: businesses.BusinessContext = request.app.state.business
    return ctx


BusinessCtx = Annotated[businesses.BusinessContext, Depends(get_business_context)]


@dataclass(frozen=True)
class BusinessPrincipal:
    """A signed-in user acting inside ONE business, with their role there."""

    user_id: UUID
    business_id: UUID
    role: str


def require_membership(*roles: str):  # type: ignore[no-untyped-def]
    """`Depends(require_membership("owner", "manager"))` on a route with `{business_id}`.

    Non-members get 404 (never confirm that a business exists). On success the transaction's RLS
    context switches to this business — the database now enforces tenancy too (ADR-0003).
    """

    async def _dep(
        business_id: UUID, principal: CurrentPrincipal, session: DbSession
    ) -> BusinessPrincipal:
        membership = await businesses.get_membership(
            session, user_id=principal.user_id, business_id=business_id
        )
        if membership is None:
            raise NotFound("business.not_found")
        if roles and membership.role not in roles:
            raise Forbidden("business.role_required")
        await set_rls_context(session, user_id=principal.user_id, business_id=business_id)
        return BusinessPrincipal(principal.user_id, business_id, membership.role)

    return _dep
