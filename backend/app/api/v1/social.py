"""Follow, feed, shop posts and offers consent (Sprint 29, ADR-0046). A composition router over
the social, businesses, catalog, devices, marketplace, media, notifications and identity facades.

Two different permissions live here and must never be merged: following something puts it in your
feed; agreeing to offers lets Rekebo send you messages about it."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    BusinessCtx,
    BusinessPrincipal,
    CurrentPrincipal,
    IpHash,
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
from app.db.outbox import enqueue
from app.db.session import DbSession
from app.modules.audit import service as audit
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.devices import service as devices
from app.modules.identity import service as identity
from app.modules.marketplace import service as marketplace
from app.modules.media import service as media
from app.modules.notifications import service as notifications
from app.modules.social import schemas as s
from app.modules.social import service as social

router = APIRouter()

SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$")]
IdemKey = Annotated[str, Header(alias="Idempotency-Key")]
Members = Annotated[
    BusinessPrincipal, Depends(require_membership("owner", "manager", "technician"))
]
Managers = Annotated[BusinessPrincipal, Depends(require_membership("owner", "manager"))]
Staff = Annotated[StaffPrincipal, Depends(require_permission("business.moderate"))]
# Below this many people a shop is told "a few", so a count cannot point at a person.
SMALL_AUDIENCE = 5


def _social_on(settings: SettingsDep) -> None:
    if not settings.social_on:
        raise NotFound("social.disabled")


Enabled = [Depends(_social_on)]


def _notify_ctx(request: Request) -> notifications.NotificationContext:
    ctx: notifications.NotificationContext = request.app.state.notifications
    return ctx


NotifyCtx = Annotated[notifications.NotificationContext, Depends(_notify_ctx)]


def _cursor(raw: str | None) -> tuple[datetime, UUID] | None:
    decoded = decode_cursor(raw)
    if decoded is None:
        return None
    try:
        return datetime.fromisoformat(decoded["at"]), UUID(decoded["id"])
    except (KeyError, TypeError, ValueError) as exc:
        raise AppError("pagination.invalid_cursor", status=400, title="Invalid cursor") from exc


def _encode(at: datetime, item_id: UUID) -> str:
    return encode_cursor({"at": at.isoformat(), "id": str(item_id)})


# --- shared mapping -------------------------------------------------------------------------------


def _shop_out(card: dict[str, object]) -> s.PostShopOut:
    return s.PostShopOut.model_validate(
        {k: card[k] for k in ("id", "name", "slug", "verification_tier")}
    )


async def _photos(
    session: AsyncSession, ctx: businesses.BusinessContext, ids: list[UUID]
) -> dict[UUID, s.PostPhotoOut]:
    assets = await media.public_assets(session, ids)
    return {
        i: s.PostPhotoOut(id=i, variants=media.public_variants(ctx.media, a))
        for i, a in assets.items()
    }


async def _post_outs(
    session: AsyncSession,
    ctx: businesses.BusinessContext,
    rows: list[social.ShopPost],
    lang: str,
) -> list[s.PostOut]:
    """Posts of shops that are no longer public are left out."""
    if not rows:
        return []
    shops = await businesses.public_summaries(
        session, ctx, list({r.business_id for r in rows}), lang=lang
    )
    category_ids = list({r.category_id for r in rows if r.category_id})
    names = {
        c.id: catalog.category_name(c, lang)
        for c in await catalog.get_categories(session, category_ids)
    }
    model_ids = list({r.device_model_id for r in rows if r.device_model_id})
    models = await devices.models_by_id(session, model_ids) if model_ids else {}
    photos = await _photos(session, ctx, [p for r in rows for p in r.photo_ids])
    out = []
    for r in rows:
        card = shops.get(r.business_id)
        if card is None:
            continue
        model = models.get(r.device_model_id) if r.device_model_id else None
        out.append(
            s.PostOut(
                id=r.id,
                kind=r.kind,
                body=r.body,
                lang=r.lang,
                category_id=r.category_id,
                category_name=names.get(r.category_id) if r.category_id else None,
                device_model_id=r.device_model_id,
                model_name=f"{model.brand} {model.name}" if model else None,
                photos=[photos[p] for p in r.photo_ids if p in photos],
                published_at=r.published_at,
                shop=_shop_out(card),
            )
        )
    return out


# --- following ---------------------------------------------------------------------------------


async def _follow_outs(
    session: AsyncSession,
    ctx: businesses.BusinessContext,
    rows: list[social.Follow],
    lang: str,
) -> list[s.FollowOut]:
    ids = {
        kind: [r.target_id for r in rows if r.target_kind == kind] for kind in social.FOLLOW_KINDS
    }
    shops = await businesses.public_summaries(session, ctx, ids["shop"], lang=lang)
    models = await devices.models_by_id(session, ids["device_model"]) if ids["device_model"] else {}
    cats = {c.id: c for c in await catalog.get_categories(session, ids["category"])}
    out = []
    for r in rows:
        name, slug = None, None
        if r.target_kind == "shop" and (card := shops.get(r.target_id)):
            name, slug = str(card["name"]), str(card["slug"])
        elif r.target_kind == "device_model" and (model := models.get(r.target_id)):
            name = f"{model.brand} {model.name}"
        elif r.target_kind == "category" and (cat := cats.get(r.target_id)):
            name = catalog.category_name(cat, lang)
        if name is None:  # the shop closed or the entry was retired: nothing to show
            continue
        out.append(
            s.FollowOut(
                kind=r.target_kind,
                target_id=r.target_id,
                name=name,
                slug=slug,
                promos_muted=r.promos_muted,
                created_at=r.created_at,
            )
        )
    return out


async def _require_target(
    session: AsyncSession, ctx: businesses.BusinessContext, kind: str, target_id: UUID
) -> None:
    if kind == "shop":
        found = bool(await businesses.public_summaries(session, ctx, [target_id], lang="en"))
    elif kind == "device_model":
        found = bool(await devices.models_by_ids(session, [target_id]))
    else:
        found = any(c.is_active for c in await catalog.get_categories(session, [target_id]))
    if not found:
        raise NotFound("social.target_not_found")


@router.get("/me/follows", response_model=s.FollowList, tags=["social"], dependencies=Enabled)
async def my_follows(
    session: DbSession,
    ctx: BusinessCtx,
    settings: SettingsDep,
    me: CurrentPrincipal,
    lang: LangQ = "rw",
) -> s.FollowList:
    rows = await social.follows_of(session, me.user_id)
    return s.FollowList(
        items=await _follow_outs(session, ctx, rows, lang), limit=settings.follow_limit
    )


@router.put(
    "/me/follows/{kind}/{target_id}",
    response_model=s.FollowOut,
    tags=["social"],
    dependencies=Enabled,
    summary="Follow a shop, a device model or a category (safe to repeat)",
)
async def follow(
    kind: s.FollowKind,
    target_id: UUID,
    session: DbSession,
    ctx: BusinessCtx,
    settings: SettingsDep,
    me: CurrentPrincipal,
    lang: LangQ = "rw",
) -> s.FollowOut:
    await _require_target(session, ctx, kind, target_id)
    row = await social.follow(
        session, user_id=me.user_id, kind=kind, target_id=target_id, limit=settings.follow_limit
    )
    (out,) = await _follow_outs(session, ctx, [row], lang)
    return out


@router.patch(
    "/me/follows/{kind}/{target_id}",
    response_model=s.FollowOut,
    tags=["social"],
    dependencies=Enabled,
    summary="Stop or allow offers from one followed shop",
)
async def mute(
    kind: s.FollowKind,
    target_id: UUID,
    body: s.MuteIn,
    session: DbSession,
    ctx: BusinessCtx,
    me: CurrentPrincipal,
    lang: LangQ = "rw",
) -> s.FollowOut:
    row = await social.mute(
        session, user_id=me.user_id, kind=kind, target_id=target_id, muted=body.promos_muted
    )
    found = await _follow_outs(session, ctx, [row], lang)
    if not found:
        raise NotFound("social.target_not_found")
    return found[0]


@router.delete("/me/follows/{kind}/{target_id}", status_code=204, tags=["social"])
async def unfollow(
    kind: s.FollowKind, target_id: UUID, session: DbSession, me: CurrentPrincipal
) -> Response:
    """Works even when the feature is off: leaving is always possible."""
    await social.unfollow(session, user_id=me.user_id, kind=kind, target_id=target_id)
    return Response(status_code=204)


# --- the feed ------------------------------------------------------------------------------------


@router.get("/me/feed", response_model=s.FeedPage, tags=["social"], dependencies=Enabled)
async def feed(
    session: DbSession,
    ctx: BusinessCtx,
    me: CurrentPrincipal,
    lang: LangQ = "rw",
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=30)] = 15,
) -> s.FeedPage:
    """Newest first, from followed things only. Following a group follows what is inside it."""
    before = _cursor(cursor)
    follows = await social.follows_of(session, me.user_id)
    shop_ids = [f.target_id for f in follows if f.target_kind == "shop"]
    model_ids = [f.target_id for f in follows if f.target_kind == "device_model"]
    category_ids: set[UUID] = set()
    for f in follows:
        if f.target_kind == "category":
            category_ids.update(await catalog.with_descendants(session, f.target_id))
    posts = await social.feed(
        session,
        shop_ids=shop_ids,
        category_ids=list(category_ids),
        model_ids=model_ids,
        before=before,
        limit=limit + 1,
    )
    listings = await marketplace.followed(
        session,
        shop_ids=shop_ids,
        category_ids=list(category_ids),
        model_ids=model_ids,
        before=before,
        limit=limit + 1,
        now=utcnow(),
    )
    merged: list[tuple[datetime, UUID, social.ShopPost | marketplace.DeviceListing]] = sorted(
        [(p.published_at, p.id, p) for p in posts]
        + [(item.published_at, item.id, item) for item in listings if item.published_at],
        key=lambda row: (row[0], row[1]),
        reverse=True,
    )
    page = merged[:limit]
    post_outs = {
        p.id: p
        for p in await _post_outs(
            session, ctx, [r for _, _, r in page if isinstance(r, social.ShopPost)], lang
        )
    }
    used = [r for _, _, r in page if isinstance(r, marketplace.DeviceListing)]
    cards = await businesses.public_summaries(
        session, ctx, list({r.business_id for r in used}), lang=lang
    )
    photos = await _photos(session, ctx, [p for r in used for p in r.photo_ids])
    items = []
    for at, item_id, row in page:
        if isinstance(row, social.ShopPost):
            if post := post_outs.get(item_id):
                items.append(
                    s.FeedItemOut(
                        type="post",
                        id=item_id,
                        published_at=at,
                        post=post,
                        shop=post.shop,
                        photos=post.photos,
                    )
                )
        elif card := cards.get(row.business_id):
            items.append(
                s.FeedItemOut(
                    type="listing",
                    id=item_id,
                    published_at=at,
                    title=row.title,
                    price=row.price,
                    currency=row.currency,
                    shop=_shop_out(card),
                    photos=[photos[p] for p in row.photo_ids if p in photos],
                )
            )
    more = len(merged) > limit
    return s.FeedPage(
        items=items,
        next_cursor=_encode(page[-1][0], page[-1][1]) if more else None,
        following=len(follows),
    )


@router.post("/posts/{post_id}/reports", status_code=204, tags=["social"], dependencies=Enabled)
async def report_post(
    post_id: UUID, body: s.PostReportIn, session: DbSession, me: CurrentPrincipal
) -> Response:
    await social.report(session, user_id=me.user_id, post_id=post_id, reason=body.reason)
    return Response(status_code=204)


@router.get(
    "/public/businesses/{slug}/posts",
    response_model=s.PublicPosts,
    tags=["social"],
    dependencies=Enabled,
)
async def public_posts(
    slug: str,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
) -> s.PublicPosts:
    shop = await businesses.resolve_public(session, slug)
    rows = await social.shop_posts(session, shop.id, limit=limit, published_only=True)
    return s.PublicPosts(
        shop_id=shop.id,
        followers=await social.follower_count(session, shop.id),
        items=await _post_outs(session, ctx, rows, lang),
    )


# --- the shop's side -------------------------------------------------------------------------


def _may_post(shop_status: str, tier: str) -> bool:
    return shop_status == "active" and tier in social.POSTING_TIERS


def _small(value: int, audience: int) -> int | None:
    return None if 0 < audience < SMALL_AUDIENCE else value


def _promotion_out(row: social.PostPromotion) -> s.PromotionOut:
    small = 0 < row.audience < SMALL_AUDIENCE
    return s.PromotionOut(
        audience=SMALL_AUDIENCE if small else row.audience,
        queued=0 if small else row.queued,
        skipped=0 if small else row.skipped,
        finished=row.finished_at is not None,
        created_at=row.created_at,
    )


async def _shop_post_outs(
    session: AsyncSession,
    ctx: businesses.BusinessContext,
    rows: list[social.ShopPost],
    lang: str,
) -> list[s.ShopPostOut]:
    posts = {p.id: p for p in await _post_outs(session, ctx, rows, lang)}
    promotions = await social.promotions_by_post(session, [r.id for r in rows])
    return [
        s.ShopPostOut(
            post=posts[r.id],
            status=r.status,
            hidden_reason=r.hidden_reason,
            promotion=_promotion_out(promotions[r.id]) if r.id in promotions else None,
        )
        for r in rows
        if r.id in posts
    ]


@router.get(
    "/businesses/{business_id}/posts",
    response_model=s.ShopPostList,
    tags=["social"],
    dependencies=Enabled,
)
async def shop_posts(
    business_id: UUID,
    who: Members,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=30)] = 10,
) -> s.ShopPostList:
    shop = await businesses.get_business(session, business_id)
    rows = await social.shop_posts(session, business_id, before=_cursor(cursor), limit=limit + 1)
    page = rows[:limit]
    return s.ShopPostList(
        items=await _shop_post_outs(session, ctx, page, lang),
        followers=await social.follower_count(session, business_id),
        can_post=who.role != "technician" and _may_post(shop.status, shop.verification_tier),
        next_cursor=_encode(page[-1].published_at, page[-1].id) if len(rows) > limit else None,
    )


@router.post(
    "/businesses/{business_id}/posts",
    response_model=s.ShopPostOut,
    status_code=201,
    tags=["social"],
    dependencies=Enabled,
    summary="Publish a post (verified shops)",
)
async def create_post(
    business_id: UUID,
    body: s.PostIn,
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
        fingerprint=f"post:{business_id}:{body.model_dump_json()}",
    )
    if handle.replay:
        response.status_code = handle.replay.status_code
        return handle.replay.body
    shop = await businesses.get_business(session, business_id)
    if not _may_post(shop.status, shop.verification_tier):
        raise Conflict("social.verification_required")
    if body.category_id:
        await catalog.require_active(session, [body.category_id])
    if body.device_model_id and not await devices.models_by_ids(session, [body.device_model_id]):
        raise AppError("social.unknown_model", status=422, title="Unknown device model")
    if body.photo_ids:
        await media.ready_owned_assets(
            session, ids=body.photo_ids, user_id=who.user_id, purposes={social.PHOTO_PURPOSE}
        )
    row = await social.create_post(
        session,
        business_id=business_id,
        author_user_id=who.user_id,
        daily_limit=settings.posts_daily_limit,
        now=utcnow(),
        **body.model_dump(),
    )
    await audit.record(
        session,
        action="post.published",
        entity_type="shop_post",
        entity_id=row.id,
        actor_user_id=who.user_id,
    )
    (out,) = await _shop_post_outs(session, ctx, [row], lang)
    await handle.complete(201, out.model_dump(mode="json"))
    return out


@router.delete("/businesses/{business_id}/posts/{post_id}", status_code=204, tags=["social"])
async def remove_post(
    business_id: UUID, post_id: UUID, who: Managers, session: DbSession
) -> Response:
    await social.remove_post(session, business_id=business_id, post_id=post_id, now=utcnow())
    await audit.record(
        session,
        action="post.removed",
        entity_type="shop_post",
        entity_id=post_id,
        actor_user_id=who.user_id,
    )
    return Response(status_code=204)


async def _audience(session: AsyncSession, shop_id: UUID) -> int:
    """Followers who have not muted the shop AND agreed to offers."""
    total, after = 0, None
    while page := await social.follower_page(session, shop_id, after=after, limit=500):
        total += len(await notifications.consenting_followers(session, page))
        after = page[-1]
    return total


async def _preview(
    session: AsyncSession, settings: Settings, post: social.ShopPost
) -> tuple[s.PromotionPreview, int]:
    now = utcnow()
    audience = await _audience(session, post.business_id)
    next_at = await social.next_promotion_at(
        session, post.business_id, interval_days=settings.marketing_shop_interval_days, now=now
    )
    done = await social.promotions_by_post(session, [post.id])
    blocker = (
        "not_an_offer"
        if post.kind != "offer" or post.status != "published"
        else "already_promoted"
        if done
        else "sends_disabled"
        if not settings.marketing_sends_enabled
        else "too_soon"
        if next_at
        else "no_audience"
        if not audience
        else None
    )
    shown = SMALL_AUDIENCE if 0 < audience < SMALL_AUDIENCE else audience
    return (
        s.PromotionPreview(
            audience=shown,
            followers=await social.follower_count(session, post.business_id),
            can_send=blocker is None,
            blocker=blocker,
            next_allowed_at=next_at,
        ),
        audience,
    )


@router.get(
    "/businesses/{business_id}/posts/{post_id}/promotion",
    response_model=s.PromotionPreview,
    tags=["social"],
    dependencies=Enabled,
    summary="Who an offer would reach, and whether it can be sent",
)
async def promotion_preview(
    business_id: UUID,
    post_id: UUID,
    who: Managers,
    session: DbSession,
    settings: SettingsDep,
) -> s.PromotionPreview:
    post = await social.one_of_shop(session, business_id, post_id)
    return (await _preview(session, settings, post))[0]


@router.post(
    "/businesses/{business_id}/posts/{post_id}/promotion",
    response_model=s.PromotionOut,
    status_code=202,
    tags=["social"],
    dependencies=Enabled,
    summary="Send an offer to followers who agreed to offers",
)
async def promote(
    business_id: UUID,
    post_id: UUID,
    who: Managers,
    session: DbSession,
    settings: SettingsDep,
    response: Response,
    key: IdemKey,
) -> object:
    handle = await begin_idempotent(
        session, key=key, principal=f"u:{who.user_id}", fingerprint=f"promote:{post_id}"
    )
    if handle.replay:
        response.status_code = handle.replay.status_code
        return handle.replay.body
    post = await social.one_of_shop(session, business_id, post_id)
    preview, audience = await _preview(session, settings, post)
    if preview.blocker:
        raise Conflict(f"social.{preview.blocker}")
    shop = await businesses.get_business(session, business_id)
    if not _may_post(shop.status, shop.verification_tier):
        raise Conflict("social.verification_required")
    row = await social.start_promotion(
        session,
        post=post,
        user_id=who.user_id,
        audience=audience,
        interval_days=settings.marketing_shop_interval_days,
        now=utcnow(),
    )
    await enqueue(session, social.PROMOTE, {"promotion_id": str(row.id)})
    await audit.record(
        session,
        action="post.promoted",
        entity_type="shop_post",
        entity_id=post_id,
        actor_user_id=who.user_id,
    )
    out = _promotion_out(row)
    await handle.complete(202, out.model_dump(mode="json"))
    return out


# --- staff -----------------------------------------------------------------------------------


@router.get("/admin/posts", response_model=list[s.ModerationPostOut], tags=["admin"])
async def moderation_queue(
    who: Staff, session: DbSession, ctx: BusinessCtx, lang: LangQ = "en"
) -> list[s.ModerationPostOut]:
    rows = await social.moderation_queue(session)
    posts = {p.id: p for p in await _post_outs(session, ctx, [r for r, _ in rows], lang)}
    return [
        s.ModerationPostOut(
            post=posts[r.id], status=r.status, reasons=why, hidden_reason=r.hidden_reason
        )
        for r, why in rows
        if r.id in posts
    ]


@router.post("/admin/posts/{post_id}", status_code=204, tags=["admin"])
async def moderate(
    post_id: UUID, body: s.PostModerationIn, who: Staff, session: DbSession
) -> Response:
    await social.moderate(
        session, post_id=post_id, action=body.action, reason=body.reason, now=utcnow()
    )
    await audit.record(
        session,
        action=f"post.{body.action}",
        entity_type="shop_post",
        entity_id=post_id,
        actor_user_id=who.user_id,
        actor_type="admin",
    )
    return Response(status_code=204)


# --- offers consent ----------------------------------------------------------------------------


async def _consent_out(
    session: AsyncSession, settings: Settings, user_id: UUID, lang: str
) -> s.MarketingConsentOut:
    rows = await notifications.offer_consents(session, user_id=user_id)
    active = {r.channel: r for r in rows if r.revoked_at is None}
    words = notifications.marketing.wording(lang)
    return s.MarketingConsentOut(
        version=words.version,
        lang=words.lang,
        text=words.text,
        night_text=words.night_text,
        channels=[
            s.ConsentChannelOut(
                channel=c,
                granted=c in active,
                night_allowed=active[c].night_allowed if c in active else False,
                granted_at=active[c].granted_at if c in active else None,
            )
            for c in ("whatsapp", "sms")
        ],
        history=[s.ConsentRecordOut.model_validate(r, from_attributes=True) for r in rows],
        phone_available=await identity.phone_of(session, user_id) is not None,
        offers_enabled=settings.marketing_sends_enabled,
    )


@router.get("/me/marketing-consent", response_model=s.MarketingConsentOut, tags=["social"])
async def get_marketing_consent(
    session: DbSession, settings: SettingsDep, me: CurrentPrincipal, lang: LangQ = "rw"
) -> s.MarketingConsentOut:
    return await _consent_out(session, settings, me.user_id, lang)


@router.put("/me/marketing-consent", response_model=s.MarketingConsentOut, tags=["social"])
async def put_marketing_consent(
    body: s.MarketingConsentIn,
    session: DbSession,
    ctx: NotifyCtx,
    settings: SettingsDep,
    me: CurrentPrincipal,
    ip_hash: IpHash,
    x_client: Annotated[str | None, Header(alias="X-Client")] = None,
) -> s.MarketingConsentOut:
    """Turning offers off always works, whatever the flags say."""
    if body.channels and not settings.social_on:
        raise NotFound("social.disabled")
    await notifications.marketing.grant(
        session,
        ctx.hasher,
        user_id=me.user_id,
        phone=await identity.phone_of(session, me.user_id),
        channels=list(body.channels),
        night_allowed=body.night_allowed,
        version=body.version,
        lang=body.lang,
        source="mobile_settings" if (x_client or "").startswith("mobile") else "web_settings",
        ip_hash=ip_hash,
        now=utcnow(),
    )
    return await _consent_out(session, settings, me.user_id, body.lang)
