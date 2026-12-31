from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response
from fastapi.responses import JSONResponse

from app.api.deps import (
    BusinessCtx,
    BusinessPrincipal,
    CurrentPrincipal,
    IpHash,
    require_membership,
)
from app.core.clock import utcnow
from app.core.idempotency import begin_idempotent
from app.db.session import DbSession
from app.modules.businesses import service
from app.modules.businesses.schemas import (
    BusinessCreateIn,
    BusinessOut,
    BusinessUpdateIn,
    EntitlementsOut,
    HoursReplaceIn,
    InvitationCreateIn,
    InvitationOut,
    MemberOut,
    MyBusinessOut,
    PublicBusinessOut,
    RoleChangeIn,
    SitemapPageOut,
    SitemapShopOut,
    SlugChangeIn,
    SlugCheckOut,
)

LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$", description="Language for names")]
Staff = Annotated[BusinessPrincipal, Depends(require_membership())]
Managers = Annotated[BusinessPrincipal, Depends(require_membership("owner", "manager"))]
Owners = Annotated[BusinessPrincipal, Depends(require_membership("owner"))]

router = APIRouter(prefix="/businesses", tags=["businesses"])
public_router = APIRouter(prefix="/public", tags=["public"])
me_router = APIRouter(tags=["me"])


@router.get("/slug-check", response_model=SlugCheckOut, summary="Is this shop address usable?")
async def slug_check(
    slug: Annotated[str, Query(max_length=64)], session: DbSession
) -> SlugCheckOut:
    normalised, reason = await service.slug_status(session, slug)
    return SlugCheckOut(slug=normalised, available=reason is None, reason=reason)


@router.post(
    "",
    status_code=201,
    response_model=BusinessOut,
    summary="Create a shop (the caller becomes its owner)",
    description=(
        "Slug rules: 3-32 chars, a-z 0-9 and single hyphens, not all digits, not reserved "
        "(`slug.reserved`). Media ids must be READY uploads of the caller with the matching "
        "purpose. Send an `Idempotency-Key` so a retry on a flaky network cannot create two shops."
    ),
)
async def create_business(
    body: BusinessCreateIn,
    principal: CurrentPrincipal,
    session: DbSession,
    ctx: BusinessCtx,
    ip_hash: IpHash,
    lang: LangQ = "rw",
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> BusinessOut | JSONResponse:
    handle = await begin_idempotent(
        session,
        key=idempotency_key,
        principal=f"user:{principal.user_id}",
        fingerprint=f"POST /v1/businesses|{body.model_dump_json()}",
    )
    if handle.replay is not None:
        return JSONResponse(handle.replay.body, status_code=handle.replay.status_code)
    biz = await service.create_business(
        session, ctx, user_id=principal.user_id, data=body, now=utcnow(), ip_hash=ip_hash
    )
    view = await service.member_view(session, ctx, business_id=biz.id, role="owner", lang=lang)
    out = BusinessOut(**view)
    await handle.complete(201, out.model_dump(mode="json"))
    return out


@router.get("/{business_id}", response_model=BusinessOut, summary="A shop you belong to")
async def get_business(
    p: Staff, session: DbSession, ctx: BusinessCtx, lang: LangQ = "rw"
) -> BusinessOut:
    return BusinessOut(
        **await service.member_view(session, ctx, business_id=p.business_id, role=p.role, lang=lang)
    )


@router.patch(
    "/{business_id}", response_model=BusinessOut, summary="Edit shop details (owner, manager)"
)
async def patch_business(
    body: BusinessUpdateIn,
    p: Managers,
    session: DbSession,
    ctx: BusinessCtx,
    ip_hash: IpHash,
    lang: LangQ = "rw",
) -> BusinessOut:
    await service.update_business(
        session, ctx, user_id=p.user_id, business_id=p.business_id, data=body, ip_hash=ip_hash
    )
    return BusinessOut(
        **await service.member_view(session, ctx, business_id=p.business_id, role=p.role, lang=lang)
    )


@router.post(
    "/{business_id}/slug",
    response_model=BusinessOut,
    summary="Change the shop address once (owner, while nothing is printed)",
    description=(
        "Allowed once, until the QR kit is requested or 7 days after creation. The old address "
        "keeps redirecting forever. Afterwards: 403 `business.slug_locked` (contact support)."
    ),
)
async def post_slug(
    body: SlugChangeIn,
    p: Owners,
    session: DbSession,
    ctx: BusinessCtx,
    ip_hash: IpHash,
    lang: LangQ = "rw",
) -> BusinessOut:
    await service.change_slug(
        session,
        user_id=p.user_id,
        business_id=p.business_id,
        new_slug=body.slug,
        now=utcnow(),
        ip_hash=ip_hash,
    )
    view = await service.member_view(
        session, ctx, business_id=p.business_id, role=p.role, lang=lang
    )
    return BusinessOut(**view)


@router.put(
    "/{business_id}/hours", status_code=204, summary="Replace opening hours (owner, manager)"
)
async def put_hours(body: HoursReplaceIn, p: Managers, session: DbSession) -> Response:
    await service.replace_hours(
        session, user_id=p.user_id, business_id=p.business_id, hours=body.hours
    )
    return Response(status_code=204)


@router.get(
    "/{business_id}/entitlements", response_model=EntitlementsOut, summary="Plan limits and usage"
)
async def get_entitlements(p: Staff, session: DbSession) -> EntitlementsOut:
    return EntitlementsOut(**await service.entitlements_view(session, business_id=p.business_id))


@router.get("/{business_id}/members", response_model=list[MemberOut], summary="Team")
async def get_members(p: Staff, session: DbSession) -> list[MemberOut]:
    rows = await service.list_members(session, business_id=p.business_id, me=p.user_id)
    return [MemberOut(**r) for r in rows]


@router.patch("/{business_id}/members/{user_id}", status_code=204, summary="Change a role (owner)")
async def patch_member(
    user_id: UUID, body: RoleChangeIn, p: Owners, session: DbSession, ip_hash: IpHash
) -> Response:
    await service.change_role(
        session,
        actor_id=p.user_id,
        actor_role=p.role,
        business_id=p.business_id,
        target_user_id=user_id,
        new_role=body.role,
        ip_hash=ip_hash,
    )
    return Response(status_code=204)


@router.delete(
    "/{business_id}/members/{user_id}",
    status_code=204,
    summary="Remove a member, or leave the shop (user_id = yourself)",
)
async def delete_member(user_id: UUID, p: Staff, session: DbSession, ip_hash: IpHash) -> Response:
    await service.remove_member(
        session,
        actor_id=p.user_id,
        actor_role=p.role,
        business_id=p.business_id,
        target_user_id=user_id,
        ip_hash=ip_hash,
    )
    return Response(status_code=204)


def _inv_out(inv: object) -> InvitationOut:
    from app.core.phone import mask_phone

    return InvitationOut(
        id=inv.id,  # type: ignore[attr-defined]
        business_id=inv.business_id,  # type: ignore[attr-defined]
        phone_masked=mask_phone(inv.phone_e164),  # type: ignore[attr-defined]
        role=inv.role,  # type: ignore[attr-defined]
        expires_at=inv.expires_at,  # type: ignore[attr-defined]
        created_at=inv.created_at,  # type: ignore[attr-defined]
    )


@router.post(
    "/{business_id}/invitations",
    status_code=201,
    response_model=InvitationOut,
    summary="Invite by phone",
)
async def post_invitation(
    body: InvitationCreateIn, p: Managers, session: DbSession, ctx: BusinessCtx, ip_hash: IpHash
) -> InvitationOut:
    inv = await service.create_invitation(
        session,
        ctx,
        business_id=p.business_id,
        actor_id=p.user_id,
        actor_role=p.role,
        phone=body.phone,
        role=body.role,
        now=utcnow(),
        ip_hash=ip_hash,
    )
    return _inv_out(inv)


@router.get(
    "/{business_id}/invitations", response_model=list[InvitationOut], summary="Pending invitations"
)
async def get_invitations(p: Managers, session: DbSession) -> list[InvitationOut]:
    return [
        _inv_out(i)
        for i in await service.list_invitations(session, business_id=p.business_id, now=utcnow())
    ]


@router.delete(
    "/{business_id}/invitations/{invitation_id}", status_code=204, summary="Revoke an invitation"
)
async def delete_invitation(
    invitation_id: UUID, p: Managers, session: DbSession, ip_hash: IpHash
) -> Response:
    await service.revoke_invitation(
        session,
        business_id=p.business_id,
        invitation_id=invitation_id,
        actor_id=p.user_id,
        now=utcnow(),
        ip_hash=ip_hash,
    )
    return Response(status_code=204)


@public_router.get(
    "/sitemap/shops",
    response_model=SitemapPageOut,
    summary="Shop addresses that search engines may index",
)
async def sitemap_shops(
    session: DbSession,
    response: Response,
    after: Annotated[str | None, Query(max_length=32)] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 1000,
) -> SitemapPageOut:
    rows, next_after = await service.sitemap_page(session, after=after, limit=limit)
    response.headers["Cache-Control"] = "public, max-age=3600"
    return SitemapPageOut(
        items=[SitemapShopOut(slug=slug, updated_at=at) for slug, at in rows],
        next_after=next_after,
    )


@public_router.get(
    "/businesses/{slug}",
    response_model=PublicBusinessOut,
    summary="Public Duka page data",
    description="Anonymous. Only active shops; contact numbers are the owner's choice.",
)
async def public_business(
    slug: str, session: DbSession, ctx: BusinessCtx, response: Response, lang: LangQ = "rw"
) -> PublicBusinessOut:
    view = await service.public_view(session, ctx, slug=slug, lang=lang)
    response.headers["Cache-Control"] = "public, max-age=30, stale-while-revalidate=120"
    return PublicBusinessOut(**view)


@me_router.get("/me/businesses", response_model=list[MyBusinessOut], summary="Shops I belong to")
async def my_businesses(
    principal: CurrentPrincipal, session: DbSession, ctx: BusinessCtx
) -> list[MyBusinessOut]:
    return [
        MyBusinessOut(**r)
        for r in await service.my_businesses(session, ctx, user_id=principal.user_id)
    ]


@me_router.get(
    "/me/invitations",
    response_model=list[InvitationOut],
    summary="Invitations to my verified number",
)
async def my_invitations(principal: CurrentPrincipal, session: DbSession) -> list[InvitationOut]:
    return [InvitationOut(**r) for r in await service.my_invitations(session, now=utcnow())]


@me_router.post("/invitations/{invitation_id}/accept", summary="Join the shop")
async def accept_invitation(
    invitation_id: UUID, principal: CurrentPrincipal, session: DbSession, ip_hash: IpHash
) -> dict[str, UUID]:
    business_id = await service.accept_invitation(
        session,
        user_id=principal.user_id,
        invitation_id=invitation_id,
        now=utcnow(),
        ip_hash=ip_hash,
    )
    return {"business_id": business_id}


@me_router.post(
    "/invitations/{invitation_id}/decline", status_code=204, summary="Decline an invitation"
)
async def decline_invitation(
    invitation_id: UUID, principal: CurrentPrincipal, session: DbSession, ip_hash: IpHash
) -> Response:
    await service.decline_invitation(
        session,
        user_id=principal.user_id,
        invitation_id=invitation_id,
        now=utcnow(),
        ip_hash=ip_hash,
    )
    return Response(status_code=204)


root = APIRouter()
root.include_router(router)
root.include_router(public_router)
root.include_router(me_router)

from app.modules.businesses.api import verification as _verification  # noqa: E402

for _r in _verification.routers:
    root.include_router(_r)
