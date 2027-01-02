"""Follow, posts, reports and promotions (Sprint 29, ADR-0046).

The caller has proven who is asking (a signed-in person, a member of the shop, or staff). Reads and
writes across shops happen here inside the system context. Ranking is newest first and nothing
else: no score, no paid position."""

from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, Conflict, NotFound
from app.db.rls import system_context
from app.db.uuid7 import uuid7
from app.modules.social import repo
from app.modules.social.models import (
    FOLLOW_KINDS,
    POST_KINDS,
    REPORT_REASONS,
    Follow,
    PostPromotion,
    PostReport,
    ShopPost,
)

MAX_PHOTOS = 4
PHOTO_PURPOSE = "post_photo"
POSTING_TIERS = repo.POSTING_TIERS
Cursor = tuple[datetime, UUID]


# --- following ------------------------------------------------------------------------------


async def follow(
    session: AsyncSession, *, user_id: UUID, kind: str, target_id: UUID, limit: int
) -> Follow:
    """Idempotent. The caller has checked that the target exists."""
    async with system_context(session):
        row = await repo.follow(session, user_id, kind, target_id)
        if row is not None:
            return row
        if await repo.follow_count(session, user_id) >= limit:
            raise Conflict("social.follow_limit")
        row = Follow(
            id=uuid7(),
            user_id=user_id,
            target_kind=kind,
            target_id=target_id,
            promos_muted=False,
        )
        session.add(row)
        await session.flush()
        await session.refresh(row)
        return row


async def unfollow(session: AsyncSession, *, user_id: UUID, kind: str, target_id: UUID) -> None:
    async with system_context(session):
        row = await repo.follow(session, user_id, kind, target_id)
        if row is not None:
            await session.delete(row)


async def mute(
    session: AsyncSession, *, user_id: UUID, kind: str, target_id: UUID, muted: bool
) -> Follow:
    async with system_context(session):
        row = await repo.follow(session, user_id, kind, target_id)
        if row is None:
            raise NotFound("social.follow_not_found")
        row.promos_muted = muted
        await session.flush()
        await session.refresh(row)
        return row


async def follows_of(session: AsyncSession, user_id: UUID) -> list[Follow]:
    async with system_context(session):
        return await repo.follows(session, user_id)


async def alert_audience(
    session: AsyncSession,
    *,
    shop_id: UUID,
    category_ids: list[UUID],
    model_id: UUID | None,
    after: UUID | None,
    limit: int,
) -> list[tuple[UUID, bool]]:
    """People following this shop, category or model, and whether they muted the shop."""
    async with system_context(session):
        return await repo.alert_audience(
            session,
            shop_id=shop_id,
            category_ids=category_ids,
            model_id=model_id,
            after=after,
            limit=limit,
        )


async def follower_count(session: AsyncSession, shop_id: UUID) -> int:
    async with system_context(session):
        return await repo.followers_of(session, shop_id)


async def follower_page(
    session: AsyncSession, shop_id: UUID, *, after: UUID | None, limit: int
) -> list[UUID]:
    async with system_context(session):
        return await repo.follower_page(session, shop_id, after=after, limit=limit)


async def still_wants_offers(session: AsyncSession, *, user_id: UUID, shop_id: UUID) -> bool:
    async with system_context(session):
        row = await repo.follow(session, user_id, "shop", shop_id)
    return row is not None and not row.promos_muted


# --- posts ------------------------------------------------------------------------------------


async def create_post(
    session: AsyncSession,
    *,
    business_id: UUID,
    author_user_id: UUID,
    kind: str,
    body: str,
    lang: str,
    category_id: UUID | None,
    device_model_id: UUID | None,
    photo_ids: list[UUID],
    daily_limit: int,
    now: datetime,
) -> ShopPost:
    """The caller has checked the shop may post, and that the references exist."""
    if len(photo_ids) != len(set(photo_ids)) or len(photo_ids) > MAX_PHOTOS:
        raise AppError("social.too_many_photos", status=422, title="Too many photos")
    async with system_context(session):
        if await repo.posts_since(session, business_id, now - timedelta(days=1)) >= daily_limit:
            raise AppError("social.post_limit", status=429, title="Too many posts today")
        row = ShopPost(
            id=uuid7(),
            business_id=business_id,
            author_user_id=author_user_id,
            kind=kind,
            body=body,
            lang=lang,
            category_id=category_id,
            device_model_id=device_model_id,
            photo_ids=photo_ids,
            status="published",
            published_at=now,
        )
        session.add(row)
        await session.flush()
        await session.refresh(row)
        return row


async def shop_posts(
    session: AsyncSession,
    business_id: UUID,
    *,
    before: Cursor | None = None,
    limit: int,
    published_only: bool = False,
) -> list[ShopPost]:
    async with system_context(session):
        return await repo.posts_of_shop(
            session, business_id, before=before, limit=limit, published_only=published_only
        )


async def one_of_shop(session: AsyncSession, business_id: UUID, post_id: UUID) -> ShopPost:
    async with system_context(session):
        row = await repo.post(session, post_id)
    if row is None or row.business_id != business_id or row.status == "removed":
        raise NotFound("social.post_not_found")
    return row


async def find_post(session: AsyncSession, post_id: UUID) -> ShopPost | None:
    async with system_context(session):
        return await repo.post(session, post_id)


async def remove_post(
    session: AsyncSession, *, business_id: UUID, post_id: UUID, now: datetime
) -> None:
    async with system_context(session):
        row = await repo.post(session, post_id, lock=True)
        if row is None or row.business_id != business_id:
            raise NotFound("social.post_not_found")
        if row.status != "removed":
            row.status, row.ended_at = "removed", now


async def feed(
    session: AsyncSession,
    *,
    shop_ids: list[UUID],
    category_ids: list[UUID],
    model_ids: list[UUID],
    before: Cursor | None,
    limit: int,
) -> list[ShopPost]:
    async with system_context(session):
        return await repo.feed(
            session,
            shop_ids=shop_ids,
            category_ids=category_ids,
            model_ids=model_ids,
            before=before,
            limit=limit,
        )


# --- reports and moderation --------------------------------------------------------------------


async def report(session: AsyncSession, *, user_id: UUID, post_id: UUID, reason: str) -> None:
    async with system_context(session):
        row = await repo.post(session, post_id)
        if row is None or row.status != "published":
            raise NotFound("social.post_not_found")
        existing = await repo.report_by(session, post_id, user_id)
        if existing is None:
            session.add(
                PostReport(id=uuid7(), post_id=post_id, reporter_user_id=user_id, reason=reason)
            )
        elif existing.resolved_at is not None:
            existing.reason, existing.resolved_at = reason, None


async def moderation_queue(
    session: AsyncSession, *, limit: int = 200
) -> list[tuple[ShopPost, list[str]]]:
    """Posts with open reports, oldest report first, and posts staff have hidden."""
    async with system_context(session):
        reasons: dict[UUID, list[str]] = {}
        for post_id, reason in await repo.open_reports(session, limit=limit):
            reasons.setdefault(post_id, []).append(reason)
        rows = {r.id: r for r in await repo.posts_by_ids(session, list(reasons))}
        hidden = await repo.hidden_posts(session, limit=limit)
    reported = [(rows[i], why) for i, why in reasons.items() if i in rows]
    # Hiding closes the reports, so hidden posts are listed on their own or they could
    # never be restored.
    return reported + [(r, []) for r in hidden if r.id not in rows]


async def moderate(
    session: AsyncSession, *, post_id: UUID, action: str, reason: str | None, now: datetime
) -> ShopPost:
    """`hide`, `restore` or `dismiss` the reports. All three close the open reports."""
    async with system_context(session):
        row = await repo.post(session, post_id, lock=True)
        if row is None or row.status == "removed":
            raise NotFound("social.post_not_found")
        if action == "hide":
            if not reason:
                raise AppError("social.reason_required", status=422, title="Say why")
            row.status, row.ended_at, row.hidden_reason = "hidden", now, reason
        elif action == "restore":
            row.status, row.ended_at, row.hidden_reason = "published", None, None
        for item in await repo.reports_of(session, post_id):
            item.resolved_at = now
        await session.flush()
        await session.refresh(row)
        return row


# --- promotions --------------------------------------------------------------------------------


async def promotions_by_post(
    session: AsyncSession, post_ids: list[UUID]
) -> dict[UUID, PostPromotion]:
    async with system_context(session):
        return {p.post_id: p for p in await repo.promotions_of_posts(session, post_ids)}


async def next_promotion_at(
    session: AsyncSession, business_id: UUID, *, interval_days: int, now: datetime
) -> datetime | None:
    """When the shop may promote again; None when it may now."""
    async with system_context(session):
        last = await repo.last_promotion_at(session, business_id)
    if last is None or last + timedelta(days=interval_days) <= now:
        return None
    return last + timedelta(days=interval_days)


async def start_promotion(
    session: AsyncSession,
    *,
    post: ShopPost,
    user_id: UUID,
    audience: int,
    interval_days: int,
    now: datetime,
) -> PostPromotion:
    if post.kind != "offer" or post.status != "published":
        raise Conflict("social.not_an_offer")
    async with system_context(session):
        # Serialises two taps on "send": the second sees the first one's row.
        await repo.post(session, post.id, lock=True)
        if await repo.promotions_of_posts(session, [post.id]):
            raise Conflict("social.already_promoted")
        if await next_promotion_at(session, post.business_id, interval_days=interval_days, now=now):
            raise Conflict("social.promotion_too_soon")
        row = PostPromotion(
            id=uuid7(),
            post_id=post.id,
            business_id=post.business_id,
            requested_by_user_id=user_id,
            audience=audience,
            queued=0,
            skipped=0,
            created_at=now,
        )
        session.add(row)
        await session.flush()
        await session.refresh(row)
        return row


async def record_batch(
    session: AsyncSession,
    promotion_id: UUID,
    *,
    queued: int,
    skipped: int,
    done: bool,
    now: datetime,
) -> None:
    async with system_context(session):
        row = await repo.promotion(session, promotion_id)
        if row is not None:
            row.queued += queued
            row.skipped += skipped
            if done:
                row.finished_at = now


async def load_promotion(
    session: AsyncSession, promotion_id: UUID
) -> tuple[PostPromotion, ShopPost] | None:
    async with system_context(session):
        row = await repo.promotion(session, promotion_id)
        if row is None:
            return None
        found = await repo.post(session, row.post_id)
    return (row, found) if found is not None else None


# --- retention ---------------------------------------------------------------------------------


async def sweep(
    session: AsyncSession,
    *,
    published_days: int,
    removed_days: int,
    now: datetime,
    limit: int = 200,
) -> tuple[int, list[UUID]]:
    """Delete old posts. Returns how many, and their photos for the caller to erase."""
    async with system_context(session):
        rows = await repo.stale_posts(
            session,
            published_before=now - timedelta(days=published_days),
            ended_before=now - timedelta(days=removed_days),
            limit=limit,
        )
        photos = [p for r in rows for p in r.photo_ids]
        for row in rows:
            await session.delete(row)
        await session.flush()
        # A photo another post still shows must stay.
        kept = await repo.photos_in_use(session, photos)
    return len(rows), sorted(set(photos) - kept)


__all__ = [
    "FOLLOW_KINDS",
    "MAX_PHOTOS",
    "PHOTO_PURPOSE",
    "POSTING_TIERS",
    "POST_KINDS",
    "PROMOTE",
    "REPORT_REASONS",
    "Follow",
    "PostPromotion",
    "ShopPost",
]
PROMOTE = "social.promote"
