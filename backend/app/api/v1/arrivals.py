"""New arrivals, drops, saved items and alerts (Sprint 30, ADR-0047). A composition router over
the arrivals, social, businesses, catalog, devices, media and audit facades.

A separate resource from shop posts on purpose: /v1 responses are additive only (ADR-0015), so
the post `kind` and feed item `type` an installed app already knows keep their values."""

from collections.abc import Iterable
from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    BusinessCtx,
    BusinessPrincipal,
    CurrentPrincipal,
    StaffPrincipal,
    get_settings_dep,
    require_membership,
    require_permission,
)
from app.core.clock import utcnow
from app.core.config import Settings
from app.core.errors import AppError, Conflict, NotFound
from app.core.idempotency import begin_idempotent
from app.core.pagination import decode_cursor, encode_cursor
from app.db.session import DbSession
from app.modules.arrivals import schemas as s
from app.modules.arrivals import service as arrivals
from app.modules.audit import service as audit
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.devices import service as devices
from app.modules.media import service as media
from app.modules.social import service as social
from app.workers.arrivals import upgrade_matches


def _enabled(settings: Annotated[Settings, Depends(get_settings_dep)]) -> None:
    if not settings.social_on:
        raise NotFound("arrivals.disabled")


router = APIRouter(dependencies=[Depends(_enabled)])

SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$")]
LimitQ = Annotated[int, Query(ge=1, le=30)]
IdemKey = Annotated[str, Header(alias="Idempotency-Key")]
Members = Annotated[
    BusinessPrincipal, Depends(require_membership("owner", "manager", "technician"))
]
Managers = Annotated[BusinessPrincipal, Depends(require_membership("owner", "manager"))]
Staff = Annotated[StaffPrincipal, Depends(require_permission("business.moderate"))]
# Below this many, a shop sees "5": a count cannot point at a person.
SMALL_AUDIENCE = 5


def _cursor(raw: str | None) -> arrivals.Cursor | None:
    decoded = decode_cursor(raw)
    if decoded is None:
        return None
    try:
        return datetime.fromisoformat(decoded["at"]), UUID(decoded["id"])
    except (KeyError, TypeError, ValueError) as exc:
        raise AppError("pagination.invalid_cursor", status=400, title="Invalid cursor") from exc


def _next(rows: list[arrivals.Arrival], limit: int) -> str | None:
    """Rows were read one past the page; the cursor is the last row of the page."""
    if len(rows) <= limit:
        return None
    last = rows[limit - 1]
    return encode_cursor({"at": last.released_at.isoformat(), "id": str(last.id)})


def _may_post(shop_status: str, tier: str) -> bool:
    return shop_status == "active" and tier in social.POSTING_TIERS


async def arrival_outs(
    session: AsyncSession,
    ctx: businesses.BusinessContext,
    rows: Iterable[arrivals.Arrival],
    lang: str,
    *,
    own_shop: bool = False,
) -> list[s.ArrivalOut]:
    """Public cards. Shops that may no longer post are left out, except on the shop's own list."""
    rows = list(rows)
    if not rows:
        return []
    now = utcnow()
    business_ids = list({r.business_id for r in rows})
    cards = await businesses.public_summaries(session, ctx, business_ids, lang=lang)
    if own_shop:
        for business_id in business_ids:
            shop = await businesses.get_business(session, business_id)
            cards.setdefault(
                business_id,
                {
                    "id": shop.id,
                    "name": shop.name,
                    "slug": shop.slug,
                    "verification_tier": shop.verification_tier,
                },
            )
    names = {
        c.id: catalog.category_name(c, lang)
        for c in await catalog.get_categories(session, list({r.category_id for r in rows}))
    }
    model_ids = list({r.device_model_id for r in rows if r.device_model_id})
    models = await devices.models_by_id(session, model_ids) if model_ids else {}
    assets = await media.public_assets(session, [p for r in rows for p in r.photo_ids])
    out = []
    for r in rows:
        card = cards.get(r.business_id)
        if card is None or (not own_shop and card["verification_tier"] not in social.POSTING_TIERS):
            continue
        model = models.get(r.device_model_id) if r.device_model_id else None
        state = arrivals.availability(r, now)
        out.append(
            s.ArrivalOut(
                id=r.id,
                shop=s.ArrivalShopOut.model_validate(
                    {k: card[k] for k in ("id", "name", "slug", "verification_tier")}
                ),
                category_id=r.category_id,
                category_name=names.get(r.category_id, ""),
                device_model_id=r.device_model_id,
                device_model_name=f"{model.brand} {model.name}" if model else None,
                title=r.title,
                description=r.description,
                lang=r.lang,
                condition=r.condition,
                price=r.price,
                previous_price=r.previous_price,
                currency=r.currency,
                quantity=None if state == "upcoming" and not own_shop else r.quantity,
                sizes=r.sizes,
                photos=[
                    s.ArrivalPhotoOut(id=p, variants=media.public_variants(ctx.media, assets[p]))
                    for p in r.photo_ids
                    if p in assets
                ],
                availability=state,
                released_at=r.released_at,
            )
        )
    return out


async def _one(
    session: AsyncSession, ctx: businesses.BusinessContext, row: arrivals.Arrival, lang: str
) -> s.ArrivalOut:
    found = await arrival_outs(session, ctx, [row], lang)
    if not found:
        raise NotFound("arrivals.not_found")
    return found[0]


async def _category_filter(session: AsyncSession, category_id: UUID | None) -> list[UUID] | None:
    if category_id is None:
        return None
    return await catalog.with_descendants(session, category_id)


# --- public -----------------------------------------------------------------------------------


@router.get("/public/arrivals", response_model=s.ArrivalPage, tags=["arrivals"])
async def browse(
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
    category_id: UUID | None = None,
    condition: s.Condition | None = None,
    q: Annotated[str | None, Query(min_length=2, max_length=60)] = None,
    upcoming: bool = False,
    cursor: str | None = None,
    limit: LimitQ = 12,
) -> s.ArrivalPage:
    rows = await arrivals.browse(
        session,
        now=utcnow(),
        upcoming=upcoming,
        category_ids=await _category_filter(session, category_id),
        condition=condition,
        term=q,
        cursor=_cursor(cursor),
        limit=limit + 1,
    )
    return s.ArrivalPage(
        items=await arrival_outs(session, ctx, rows[:limit], lang),
        next_cursor=_next(rows, limit),
    )


@router.get("/public/arrivals/{arrival_id}", response_model=s.ArrivalOut, tags=["arrivals"])
async def public_arrival(
    arrival_id: UUID, session: DbSession, ctx: BusinessCtx, lang: LangQ = "rw"
) -> s.ArrivalOut:
    return await _one(session, ctx, await arrivals.published(session, arrival_id), lang)


@router.get("/public/businesses/{slug}/arrivals", response_model=s.ArrivalPage, tags=["arrivals"])
async def shop_public_arrivals(
    slug: str,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
    upcoming: bool = False,
    limit: LimitQ = 6,
) -> s.ArrivalPage:
    shop = await businesses.resolve_public(session, slug)
    rows = await arrivals.browse(
        session, now=utcnow(), upcoming=upcoming, business_id=shop.id, limit=limit
    )
    return s.ArrivalPage(items=await arrival_outs(session, ctx, rows, lang))


# --- the person's side ------------------------------------------------------------------------


@router.get("/me/arrivals", response_model=s.ArrivalPage, tags=["arrivals"])
async def followed_arrivals(
    session: DbSession,
    ctx: BusinessCtx,
    me: CurrentPrincipal,
    lang: LangQ = "rw",
    upcoming: bool = False,
    cursor: str | None = None,
    limit: LimitQ = 12,
) -> s.ArrivalPage:
    """Arrivals from the shops, categories and device models the person follows."""
    shops: list[UUID] = []
    models: list[UUID] = []
    categories: set[UUID] = set()
    for f in await social.follows_of(session, me.user_id):
        if f.target_kind == "shop":
            shops.append(f.target_id)
        elif f.target_kind == "device_model":
            models.append(f.target_id)
        else:
            categories.update(await catalog.with_descendants(session, f.target_id))
    if not (shops or models or categories):
        return s.ArrivalPage(items=[])
    rows = await arrivals.browse(
        session,
        now=utcnow(),
        upcoming=upcoming,
        following=(shops, list(categories), models),
        cursor=_cursor(cursor),
        limit=limit + 1,
    )
    return s.ArrivalPage(
        items=await arrival_outs(session, ctx, rows[:limit], lang),
        next_cursor=_next(rows, limit),
    )


@router.get("/me/arrivals/watches", response_model=s.WatchList, tags=["arrivals"])
async def my_watches(
    session: DbSession, ctx: BusinessCtx, me: CurrentPrincipal, lang: LangQ = "rw"
) -> s.WatchList:
    watches = await arrivals.watches_of(session, me.user_id)
    saved = {w.arrival_id for w in watches if w.kind == "saved"}
    reminding = {w.arrival_id for w in watches if w.kind == "reminder"}
    by_id = {
        r.id: r
        for r in await arrivals.by_ids(session, list(saved | reminding))
        if r.status == "published"
    }
    ordered = [by_id[i] for i in dict.fromkeys(w.arrival_id for w in watches) if i in by_id]
    return s.WatchList(
        items=[
            s.WatchedArrivalOut(**o.model_dump(), saved=o.id in saved, reminder=o.id in reminding)
            for o in await arrival_outs(session, ctx, ordered, lang)
        ]
    )


async def _watch(
    session: AsyncSession, user_id: UUID, arrival_id: UUID, kind: str, on: bool
) -> Response:
    await arrivals.set_watch(
        session, user_id=user_id, arrival_id=arrival_id, kind=kind, on=on, now=utcnow()
    )
    return Response(status_code=204)


@router.put("/me/arrivals/{arrival_id}/saved", status_code=204, tags=["arrivals"])
async def save(arrival_id: UUID, me: CurrentPrincipal, session: DbSession) -> Response:
    return await _watch(session, me.user_id, arrival_id, "saved", True)


@router.delete("/me/arrivals/{arrival_id}/saved", status_code=204, tags=["arrivals"])
async def unsave(arrival_id: UUID, me: CurrentPrincipal, session: DbSession) -> Response:
    return await _watch(session, me.user_id, arrival_id, "saved", False)


@router.put("/me/arrivals/{arrival_id}/reminder", status_code=204, tags=["arrivals"])
async def remind(arrival_id: UUID, me: CurrentPrincipal, session: DbSession) -> Response:
    """ "Notify me" when a drop goes on sale."""
    return await _watch(session, me.user_id, arrival_id, "reminder", True)


@router.delete("/me/arrivals/{arrival_id}/reminder", status_code=204, tags=["arrivals"])
async def unremind(arrival_id: UUID, me: CurrentPrincipal, session: DbSession) -> Response:
    return await _watch(session, me.user_id, arrival_id, "reminder", False)


@router.get("/me/arrivals/preferences", response_model=s.PreferencesIO, tags=["arrivals"])
async def my_preferences(me: CurrentPrincipal, session: DbSession) -> s.PreferencesIO:
    p = await arrivals.preferences(session, me.user_id)
    return s.PreferencesIO(
        follow_alerts=p.follow_alerts,
        push_new=p.push_new,
        upgrade_suggestions=p.upgrade_suggestions,
    )


@router.put("/me/arrivals/preferences", response_model=s.PreferencesIO, tags=["arrivals"])
async def save_preferences(
    body: s.PreferencesIO, me: CurrentPrincipal, session: DbSession
) -> s.PreferencesIO:
    await arrivals.set_preferences(session, me.user_id, arrivals.Preferences(**body.model_dump()))
    return body


@router.get("/me/arrivals/upgrades", response_model=s.UpgradeList, tags=["arrivals"])
async def my_upgrades(
    session: DbSession, ctx: BusinessCtx, me: CurrentPrincipal, lang: LangQ = "rw"
) -> s.UpgradeList:
    """Nothing is looked up unless the person switched suggestions on."""
    if not (await arrivals.preferences(session, me.user_id)).upgrade_suggestions:
        return s.UpgradeList(enabled=False, items=[])
    found = await upgrade_matches(session, me.user_id, now=utcnow())
    cards = {o.id: o for o in await arrival_outs(session, ctx, [r for _, r in found], lang)}
    return s.UpgradeList(
        enabled=True,
        items=[
            s.UpgradeOut(device_id=d.id, device_name=d.name, arrival=cards[r.id])
            for d, r in found
            if r.id in cards
        ],
    )


@router.post("/arrivals/{arrival_id}/reports", status_code=204, tags=["arrivals"])
async def report(
    arrival_id: UUID, body: s.ArrivalReportIn, me: CurrentPrincipal, session: DbSession
) -> Response:
    await arrivals.report(session, arrival_id=arrival_id, user_id=me.user_id, reason=body.reason)
    return Response(status_code=204)


# --- the shop's side --------------------------------------------------------------------------


def _rounded(value: int) -> int:
    return max(value, SMALL_AUDIENCE) if value else 0


async def _shop_outs(
    session: AsyncSession,
    ctx: businesses.BusinessContext,
    rows: list[arrivals.Arrival],
    lang: str,
) -> list[s.ShopArrivalOut]:
    cards = {o.id: o for o in await arrival_outs(session, ctx, rows, lang, own_shop=True)}
    counts = await arrivals.watch_counts(session, [r.id for r in rows])
    return [
        s.ShopArrivalOut(
            arrival=cards[r.id],
            status=r.status,
            hidden_reason=r.hidden_reason,
            saved=_rounded(counts.get((r.id, "saved"), 0)),
            reminders=_rounded(counts.get((r.id, "reminder"), 0)),
        )
        for r in rows
    ]


@router.get(
    "/businesses/{business_id}/arrivals", response_model=s.ShopArrivalPage, tags=["arrivals"]
)
async def shop_arrivals(
    business_id: UUID,
    who: Members,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
    cursor: str | None = None,
    limit: LimitQ = 12,
) -> s.ShopArrivalPage:
    shop = await businesses.get_business(session, business_id)
    rows = await arrivals.of_shop(session, business_id, before=_cursor(cursor), limit=limit + 1)
    return s.ShopArrivalPage(
        items=await _shop_outs(session, ctx, rows[:limit], lang),
        next_cursor=_next(rows, limit),
        can_post=who.role != "technician" and _may_post(shop.status, shop.verification_tier),
    )


async def _check_goods(
    session: AsyncSession, category_id: UUID, model_id: UUID | None, sizes: list[str]
) -> None:
    await catalog.require_active(session, [category_id])
    category = (await catalog.get_categories(session, [category_id]))[0]
    if category.kind not in arrivals.CATEGORY_KINDS:
        raise AppError("arrivals.wrong_category", status=422, title="Pick a product category")
    if sizes and category.kind != "product":
        raise AppError("arrivals.sizes_not_used", status=422, title="Sizes are for wearables")
    if model_id:
        models = await devices.models_by_ids(session, [model_id])
        if not models or models[0].category_id != category_id:
            raise AppError("arrivals.unknown_model", status=422, title="Unknown device model")


async def _require_photos(session: AsyncSession, photo_ids: list[UUID], user_id: UUID) -> None:
    await media.ready_owned_assets(
        session, ids=photo_ids, user_id=user_id, purposes={arrivals.PHOTO_PURPOSE}
    )


@router.post(
    "/businesses/{business_id}/arrivals",
    response_model=s.ShopArrivalOut,
    status_code=201,
    tags=["arrivals"],
    summary="Post a new arrival or an upcoming drop (verified shops)",
)
async def create_arrival(
    business_id: UUID,
    body: s.ArrivalIn,
    who: Managers,
    session: DbSession,
    ctx: BusinessCtx,
    settings: SettingsDep,
    response: Response,
    key: IdemKey,
    lang: LangQ = "rw",
) -> object:
    handle = await begin_idempotent(
        session,
        key=key,
        principal=f"u:{who.user_id}",
        fingerprint=f"arrival:{business_id}:{body.model_dump_json()}",
    )
    if handle.replay:
        response.status_code = handle.replay.status_code
        return handle.replay.body
    shop = await businesses.get_business(session, business_id)
    if not _may_post(shop.status, shop.verification_tier):
        raise Conflict("arrivals.verification_required")
    await _check_goods(session, body.category_id, body.device_model_id, body.sizes)
    await _require_photos(session, body.photo_ids, who.user_id)
    row = await arrivals.create(
        session,
        business_id=business_id,
        author_user_id=who.user_id,
        fields=body.model_dump(exclude={"drops_at"}),
        drops_at=body.drops_at,
        daily_limit=settings.arrivals_daily_limit,
        now=utcnow(),
    )
    await audit.record(
        session,
        action="arrival.published",
        entity_type="arrival",
        entity_id=row.id,
        actor_user_id=who.user_id,
        meta={"business_id": str(business_id)},
    )
    out = (await _shop_outs(session, ctx, [row], lang))[0]
    await handle.complete(201, out.model_dump(mode="json"))
    return out


@router.patch(
    "/businesses/{business_id}/arrivals/{arrival_id}",
    response_model=s.ShopArrivalOut,
    tags=["arrivals"],
)
async def update_arrival(
    business_id: UUID,
    arrival_id: UUID,
    body: s.ArrivalPatchIn,
    who: Managers,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> s.ShopArrivalOut:
    shop = await businesses.get_business(session, business_id)
    if not _may_post(shop.status, shop.verification_tier):
        raise Conflict("arrivals.verification_required")
    changes: dict[str, Any] = {
        k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None
    }
    current = await arrivals.find(session, arrival_id)
    if current is None or current.business_id != business_id:
        raise NotFound("arrivals.not_found")
    if "sizes" in changes:
        await _check_goods(session, current.category_id, None, changes["sizes"])
    if "photo_ids" in changes:
        new = [p for p in changes["photo_ids"] if p not in current.photo_ids]
        await _require_photos(session, new, who.user_id)
    row = await arrivals.update(
        session, business_id=business_id, arrival_id=arrival_id, changes=changes, now=utcnow()
    )
    await audit.record(
        session,
        action="arrival.updated",
        entity_type="arrival",
        entity_id=row.id,
        actor_user_id=who.user_id,
        meta={"business_id": str(business_id)},
    )
    return (await _shop_outs(session, ctx, [row], lang))[0]


@router.delete(
    "/businesses/{business_id}/arrivals/{arrival_id}", status_code=204, tags=["arrivals"]
)
async def delete_arrival(
    business_id: UUID, arrival_id: UUID, who: Managers, session: DbSession
) -> Response:
    await arrivals.remove(session, business_id=business_id, arrival_id=arrival_id, now=utcnow())
    await audit.record(
        session,
        action="arrival.removed",
        entity_type="arrival",
        entity_id=arrival_id,
        actor_user_id=who.user_id,
        meta={"business_id": str(business_id)},
    )
    return Response(status_code=204)


# --- staff ------------------------------------------------------------------------------------


@router.get("/admin/arrivals", response_model=list[s.ModerationArrivalOut], tags=["admin"])
async def moderation_queue(
    who: Staff, session: DbSession, ctx: BusinessCtx, lang: LangQ = "en"
) -> list[s.ModerationArrivalOut]:
    queue = await arrivals.moderation_queue(session)
    cards = {
        o.id: o
        for o in await arrival_outs(session, ctx, [r for r, _ in queue], lang, own_shop=True)
    }
    return [
        s.ModerationArrivalOut(
            arrival=cards[r.id], status=r.status, reasons=why, hidden_reason=r.hidden_reason
        )
        for r, why in queue
        if r.id in cards
    ]


@router.post("/admin/arrivals/{arrival_id}", status_code=204, tags=["admin"])
async def moderate(
    arrival_id: UUID, body: s.ArrivalModerationIn, who: Staff, session: DbSession
) -> Response:
    await arrivals.moderate(
        session, arrival_id=arrival_id, action=body.action, reason=body.reason, now=utcnow()
    )
    await audit.record(
        session,
        action=f"arrival.{body.action}",
        entity_type="arrival",
        entity_id=arrival_id,
        actor_user_id=who.user_id,
        actor_type="admin",
    )
    return Response(status_code=204)
