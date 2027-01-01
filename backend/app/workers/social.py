"""Offers to followers (S29-04): fan-out in batches, a last check before each message leaves, and
retention. Kept in the worker layer because it joins social, notifications, identity and shops."""

from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.outbox import enqueue
from app.modules.businesses import service as businesses
from app.modules.identity import service as identity
from app.modules.media import service as media
from app.modules.notifications import service as notifications
from app.modules.social import service as social

BATCH = 100


async def _shop_may_send(session: AsyncSession, business_id: UUID) -> bool:
    shop = await businesses.get_business(session, business_id)
    return shop.status == "active" and shop.verification_tier in social.POSTING_TIERS


async def fan_out(
    session: AsyncSession,
    ctx: notifications.NotificationContext,
    *,
    promotion_id: UUID,
    after: UUID | None,
    now: datetime,
) -> None:
    loaded = await social.load_promotion(session, promotion_id)
    if loaded is None:
        return
    promotion, post = loaded
    if post.status != "published" or not await _shop_may_send(session, post.business_id):
        await social.record_batch(session, promotion.id, queued=0, skipped=0, done=True, now=now)
        return
    shop = await businesses.get_business(session, post.business_id)
    link = f"{ctx.settings.web_public_url.rstrip('/')}/{shop.slug}#news"
    followers = await social.follower_page(session, post.business_id, after=after, limit=BATCH)
    queued = skipped = 0
    for user_id in followers:
        phone = await identity.phone_of(session, user_id)
        status = "suppressed"
        if phone:
            status = await notifications.queue_offer(
                session,
                ctx,
                recipient=notifications.Recipient(phone, post.lang, user_id),
                variables={"shop": shop.name, "link": link},
                post_id=post.id,
                now=now,
            )
        if status in ("queued", "held"):
            queued += 1
        else:
            skipped += 1
    done = len(followers) < BATCH
    await social.record_batch(
        session, promotion.id, queued=queued, skipped=skipped, done=done, now=now
    )
    if not done:
        await enqueue(
            session,
            social.PROMOTE,
            {"promotion_id": str(promotion.id), "after": str(followers[-1])},
        )


async def still_worth_sending(session: AsyncSession, *, post_id: UUID, user_id: UUID) -> bool:
    """A held offer is dropped if the post went away, or the person stopped following the shop."""
    post = await social.find_post(session, post_id)
    if post is None or post.status != "published":
        return False
    if not await _shop_may_send(session, post.business_id):
        return False
    return await social.still_wants_offers(session, user_id=user_id, shop_id=post.business_id)


async def sweep(
    session: AsyncSession, media_ctx: media.MediaContext, settings: Settings, *, now: datetime
) -> int:
    removed, photos = await social.sweep(
        session,
        published_days=settings.post_retention_days,
        removed_days=settings.post_removed_retention_days,
        now=now,
    )
    await media.delete_assets(session, media_ctx, photos)
    return removed
