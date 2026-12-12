from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import BusinessCtx, BusinessPrincipal, require_agent_of, require_membership
from app.core.clock import utcnow
from app.core.pagination import decode_cursor, encode_cursor
from app.db.session import DbSession
from app.modules.businesses import service as businesses
from app.modules.catalog import service
from app.modules.catalog.schemas import (
    FromTemplateIn,
    ItemIn,
    ItemOut,
    ItemPage,
    ItemPatch,
    PhotosIn,
    PublicItemOut,
    PublicItemPage,
    StockIn,
    TemplateOut,
)

LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$")]
Staff = Annotated[BusinessPrincipal, Depends(require_membership())]
Managers = Annotated[BusinessPrincipal, Depends(require_membership("owner", "manager"))]

AgentOf = Annotated[BusinessPrincipal, Depends(require_agent_of())]

router = APIRouter(prefix="/businesses/{business_id}/items", tags=["catalogue"])
agent_router = APIRouter(prefix="/agent/businesses/{business_id}/items", tags=["agent"])
templates_router = APIRouter(prefix="/catalog", tags=["catalogue"])
public_router = APIRouter(prefix="/public", tags=["public"])


async def _shop(session: DbSession, business_id: UUID) -> service.ShopRef:
    biz = await businesses.get_business(session, business_id)
    return service.ShopRef(biz.id, biz.name, biz.lang, biz.plan_id)


async def _one(
    session: DbSession, ctx: BusinessCtx, item_id: UUID, business_id: UUID, lang: str
) -> ItemOut:
    item = await service.get_item(session, business_id=business_id, item_id=item_id)
    (view,) = await service.build_views(session, ctx.media, [item], lang=lang, now=utcnow())
    return ItemOut(**view)


@templates_router.get(
    "/templates",
    response_model=list[TemplateOut],
    summary="'Photo to listing' templates (no AI): a few answers become a full listing",
)
async def list_templates(
    session: DbSession, category_id: UUID | None = None, lang: LangQ = "rw"
) -> list[TemplateOut]:
    return [
        TemplateOut(**v)
        for v in await service.template_views(session, category_id=category_id, lang=lang)
    ]


@router.get("", response_model=ItemPage, summary="Your catalogue (members)")
async def list_items(
    principal: Staff,
    session: DbSession,
    ctx: BusinessCtx,
    status: Annotated[list[str] | None, Query()] = None,
    type: Annotated[str | None, Query(pattern="^(service|product|part|device)$")] = None,
    category_id: UUID | None = None,
    q: Annotated[str | None, Query(max_length=80)] = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    lang: LangQ = "rw",
) -> ItemPage:
    before = decode_cursor(cursor)
    rows, more = await service.list_items(
        session,
        business_id=principal.business_id,
        statuses=status or ["draft", "active", "hidden"],
        item_type=type,
        category_id=category_id,
        q=q,
        before_id=UUID(before["id"]) if before else None,
        limit=limit,
    )
    views = await service.build_views(session, ctx.media, rows, lang=lang, now=utcnow())
    return ItemPage(
        items=[ItemOut(**v) for v in views],
        next_cursor=encode_cursor({"id": str(rows[-1].id)}) if more and rows else None,
    )


@router.post("", status_code=201, response_model=ItemOut, summary="Add an item (owner/manager)")
async def create_item(
    body: ItemIn,
    principal: Managers,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> ItemOut:
    item = await service.create_item(
        session,
        shop=await _shop(session, principal.business_id),
        user_id=principal.user_id,
        data=body,
        now=utcnow(),
    )
    return await _one(session, ctx, item.id, principal.business_id, lang)


@router.post(
    "/from-template",
    status_code=201,
    response_model=ItemOut,
    summary="Create a listing from a template, a photo and a price",
)
async def create_from_template(
    body: FromTemplateIn,
    principal: Managers,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> ItemOut:
    item = await service.create_from_template(
        session,
        shop=await _shop(session, principal.business_id),
        user_id=principal.user_id,
        data=body,
        now=utcnow(),
    )
    return await _one(session, ctx, item.id, principal.business_id, lang)


@router.post("/confirm-all", summary="Mark every live item 'still correct'")
async def confirm_all(principal: Managers, session: DbSession) -> dict[str, int]:
    n = await service.confirm_all(
        session, shop=await _shop(session, principal.business_id), now=utcnow()
    )
    return {"confirmed": n}


@router.get("/{item_id}", response_model=ItemOut, summary="One item (members)")
async def get_item(
    item_id: UUID, principal: Staff, session: DbSession, ctx: BusinessCtx, lang: LangQ = "rw"
) -> ItemOut:
    return await _one(session, ctx, item_id, principal.business_id, lang)


@router.patch("/{item_id}", response_model=ItemOut, summary="Edit an item (owner/manager)")
async def update_item(
    item_id: UUID,
    body: ItemPatch,
    principal: Managers,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> ItemOut:
    await service.update_item(
        session,
        shop=await _shop(session, principal.business_id),
        user_id=principal.user_id,
        item_id=item_id,
        data=body,
        now=utcnow(),
    )
    return await _one(session, ctx, item_id, principal.business_id, lang)


@router.delete("/{item_id}", status_code=204, summary="Archive an item (kept for history)")
async def archive_item(item_id: UUID, principal: Managers, session: DbSession) -> Response:
    await service.archive_item(
        session, shop=await _shop(session, principal.business_id), item_id=item_id
    )
    return Response(status_code=204)


@router.put("/{item_id}/photos", response_model=ItemOut, summary="Replace the item's photos")
async def set_photos(
    item_id: UUID,
    body: PhotosIn,
    principal: Managers,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> ItemOut:
    await service.set_photos(
        session,
        shop=await _shop(session, principal.business_id),
        user_id=principal.user_id,
        item_id=item_id,
        media_ids=body.media_ids,
    )
    return await _one(session, ctx, item_id, principal.business_id, lang)


@router.post("/{item_id}/confirm", response_model=ItemOut, summary="'Still correct' — one tap")
async def confirm_item(
    item_id: UUID, principal: Staff, session: DbSession, ctx: BusinessCtx, lang: LangQ = "rw"
) -> ItemOut:
    await service.confirm_item(
        session, shop=await _shop(session, principal.business_id), item_id=item_id, now=utcnow()
    )
    return await _one(session, ctx, item_id, principal.business_id, lang)


@router.put("/{item_id}/stock", response_model=ItemOut, summary="Set stock (any member)")
async def set_stock(
    item_id: UUID,
    body: StockIn,
    principal: Staff,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> ItemOut:
    await service.set_stock(
        session, shop=await _shop(session, principal.business_id), item_id=item_id, stock=body.stock
    )
    return await _one(session, ctx, item_id, principal.business_id, lang)


@public_router.get(
    "/businesses/{slug}/items",
    response_model=PublicItemPage,
    summary="A shop's live catalogue (public)",
)
async def public_items(
    slug: str,
    session: DbSession,
    ctx: BusinessCtx,
    type: Annotated[str | None, Query(pattern="^(service|product|part|device)$")] = None,
    category_id: UUID | None = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=60)] = 30,
    lang: LangQ = "rw",
) -> PublicItemPage:
    biz = await businesses.resolve_public(session, slug)
    before = decode_cursor(cursor)
    rows, more = await service.list_items(
        session,
        business_id=biz.id,
        statuses=["active"],
        item_type=type,
        category_id=category_id,
        q=None,
        before_id=UUID(before["id"]) if before else None,
        limit=limit,
    )
    views = await service.build_views(
        session, ctx.media, rows, lang=lang, now=utcnow(), public=True
    )
    return PublicItemPage(
        items=[PublicItemOut(**v) for v in views],
        next_cursor=encode_cursor({"id": str(rows[-1].id)}) if more and rows else None,
    )


@public_router.get("/items/{item_id}", response_model=PublicItemOut, summary="One live item")
async def public_item(
    item_id: UUID, session: DbSession, ctx: BusinessCtx, lang: LangQ = "rw"
) -> PublicItemOut:
    from app.core.errors import NotFound

    item = await service.get_item_public(session, item_id)
    if item is None:
        raise NotFound("item.not_found")
    (view,) = await service.build_views(
        session, ctx.media, [item], lang=lang, now=utcnow(), public=True
    )
    return PublicItemOut(**view)


@agent_router.post(
    "/from-template",
    status_code=201,
    response_model=ItemOut,
    summary="Agent adds a listing to a shop they onboarded, from a template",
)
async def agent_from_template(
    body: FromTemplateIn, p: AgentOf, session: DbSession, ctx: BusinessCtx, lang: LangQ = "rw"
) -> ItemOut:
    item = await service.create_from_template(
        session,
        shop=await _shop(session, p.business_id),
        user_id=p.user_id,
        data=body,
        now=utcnow(),
    )
    return await _one(session, ctx, item.id, p.business_id, lang)
