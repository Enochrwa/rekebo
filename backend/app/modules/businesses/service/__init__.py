"""Businesses public facade."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.modules.billing import service as billing
from app.modules.businesses import repo
from app.modules.businesses.models import Business, Membership
from app.modules.businesses.service import field, indexing, verification
from app.modules.businesses.service.context import BusinessContext
from app.modules.businesses.service.manage import (
    admin_change_slug,
    change_slug,
    create_business,
    replace_hours,
    slug_status,
    update_business,
)
from app.modules.businesses.service.team import (
    accept_invitation,
    change_role,
    create_invitation,
    decline_invitation,
    list_invitations,
    list_members,
    my_invitations,
    remove_member,
    revoke_invitation,
)
from app.modules.businesses.service.views import build_view, public_summaries
from app.modules.media import service as media


async def get_membership(
    session: AsyncSession, *, user_id: UUID, business_id: UUID
) -> Membership | None:
    return await repo.membership(session, user_id=user_id, business_id=business_id)


async def get_business(session: AsyncSession, business_id: UUID) -> Business:
    biz = await repo.get_business(session, business_id)
    if biz is None:
        raise NotFound("business.not_found")
    return biz


@dataclass(frozen=True)
class RequestCandidate:
    business_id: UUID
    name: str
    verification_tier: str
    distance_m: int | None


async def request_candidates(
    session: AsyncSession,
    *,
    category_ids: list[UUID],
    area_ids: list[UUID],
    point: tuple[float, float] | None,
    radius_m: int,
    limit: int,
) -> list[RequestCandidate]:
    rows = await repo.request_candidates(
        session,
        category_ids=category_ids,
        area_ids=area_ids,
        point=point,
        radius_m=radius_m,
        limit=limit,
    )
    return [RequestCandidate(b.id, b.name, b.verification_tier, d) for b, d in rows]


async def member_ids(
    session: AsyncSession, business_id: UUID, *, roles: tuple[str, ...]
) -> list[UUID]:
    """Caller must have set the RLS context to this business."""
    return [m.user_id for m in await repo.members(session, business_id) if m.role in roles]


async def resolve_public(session: AsyncSession, slug: str) -> Business:
    """An ACTIVE shop by its current or an old address (RLS hides the rest)."""
    biz = await repo.get_by_any_slug(session, slug.lower())
    if biz is None or biz.status != "active":
        raise NotFound("business.not_found")
    return biz


async def is_onboarding_agent(session: AsyncSession, *, agent_id: UUID, business_id: UUID) -> bool:
    """Whether this user onboarded the shop on an owner's behalf (field-agent mode, S3-06)."""
    from app.modules.businesses.repo import verification as vrepo

    return (
        await vrepo.onboarding_for(session, business_id=business_id, agent_id=agent_id) is not None
    )


async def member_view(
    session: AsyncSession, ctx: BusinessContext, *, business_id: UUID, role: str, lang: str
) -> dict[str, Any]:
    return await build_view(
        session, ctx, await get_business(session, business_id), lang=lang, my_role=role
    )


async def sitemap_page(
    session: AsyncSession, *, after: str | None, limit: int
) -> tuple[list[tuple[str, datetime]], str | None]:
    rows = await repo.indexable_shops(session, after=after, limit=limit + 1)
    page = rows[:limit]
    return page, page[-1][0] if len(rows) > limit else None


async def public_view(
    session: AsyncSession, ctx: BusinessContext, *, slug: str, lang: str
) -> dict[str, Any]:
    biz = await repo.get_by_any_slug(session, slug.lower())  # old addresses resolve to the shop
    if biz is None or biz.status != "active":  # RLS already hides non-active; belt and braces
        raise NotFound("business.not_found")
    return await build_view(session, ctx, biz, lang=lang)


async def my_businesses(
    session: AsyncSession, ctx: BusinessContext, *, user_id: UUID
) -> list[dict[str, Any]]:
    out = []
    for m in await repo.memberships_of_user(session, user_id):
        biz = await repo.get_business(session, m.business_id)
        if biz is None:
            continue
        assets = await media.public_assets(
            session, [biz.logo_media_id] if biz.logo_media_id else []
        )
        logo = assets.get(biz.logo_media_id) if biz.logo_media_id else None
        out.append(
            {
                "id": biz.id,
                "slug": biz.slug,
                "name": biz.name,
                "role": m.role,
                "verification_tier": biz.verification_tier,
                "status": biz.status,
                "logo": {"id": logo.id, "variants": media.public_variants(ctx.media, logo)}
                if logo
                else None,
            }
        )
    return out


async def entitlements_view(session: AsyncSession, *, business_id: UUID) -> dict[str, Any]:
    biz = await get_business(session, business_id)
    from app.core.clock import utcnow

    seats = len(await repo.members(session, business_id)) + len(
        await repo.pending_invitations(session, business_id, now=utcnow())
    )
    return {
        "plan_code": await billing.plan_code(session, plan_id=biz.plan_id),
        "capabilities": await billing.capabilities(session, plan_id=biz.plan_id),
        "usage": {
            "staff.members": seats,
            "shop.photos": len(await repo.photos_of(session, business_id)),
            "shop.categories": len(await repo.category_ids_of(session, business_id)),
        },
    }


__all__ = [
    "BusinessContext",
    "RequestCandidate",
    "accept_invitation",
    "admin_change_slug",
    "change_role",
    "change_slug",
    "create_business",
    "create_invitation",
    "decline_invitation",
    "entitlements_view",
    "field",
    "get_business",
    "get_membership",
    "indexing",
    "is_onboarding_agent",
    "list_invitations",
    "list_members",
    "member_ids",
    "member_view",
    "my_businesses",
    "my_invitations",
    "public_summaries",
    "public_view",
    "remove_member",
    "replace_hours",
    "request_candidates",
    "resolve_public",
    "revoke_invitation",
    "slug_status",
    "update_business",
    "verification",
]


async def set_plan(session: AsyncSession, *, business_id: UUID, plan_id: UUID) -> None:
    """Billing's only write into a shop. Caller must have set the RLS context to this shop."""
    (await get_business(session, business_id)).plan_id = plan_id
    await session.flush()


async def category_ids(session: AsyncSession, business_id: UUID) -> list[UUID]:
    """The kinds of work a shop does. Caller has proven membership."""
    return await repo.category_ids_of(session, business_id)
