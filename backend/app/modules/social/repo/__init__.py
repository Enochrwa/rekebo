"""Queries for follows, posts, reports and promotions. No rules live here."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Select, and_, column, func, or_, select, table, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.social.models import Follow, PostPromotion, PostReport, ShopPost

# A person checked these shops; `basic` is awarded automatically and is not enough (ADR-0046).
POSTING_TIERS = ("verified", "trusted")
# Only what a public read needs to know about a shop; the businesses module owns the table.
_shops = table("businesses", column("id"), column("status"), column("verification_tier"))


def _showable_shops() -> Select[tuple[Any]]:
    return select(_shops.c.id).where(
        _shops.c.status == "active", _shops.c.verification_tier.in_(POSTING_TIERS)
    )


async def follow(session: AsyncSession, user_id: UUID, kind: str, target_id: UUID) -> Follow | None:
    return (
        await session.execute(
            select(Follow).where(
                Follow.user_id == user_id,
                Follow.target_kind == kind,
                Follow.target_id == target_id,
            )
        )
    ).scalar_one_or_none()


async def follows(session: AsyncSession, user_id: UUID) -> list[Follow]:
    rows = await session.execute(
        select(Follow).where(Follow.user_id == user_id).order_by(Follow.id.desc())
    )
    return list(rows.scalars())


async def follow_count(session: AsyncSession, user_id: UUID) -> int:
    query = select(func.count()).select_from(Follow).where(Follow.user_id == user_id)
    return int((await session.execute(query)).scalar_one())


async def followers_of(session: AsyncSession, shop_id: UUID) -> int:
    query = (
        select(func.count())
        .select_from(Follow)
        .where(Follow.target_kind == "shop", Follow.target_id == shop_id)
    )
    return int((await session.execute(query)).scalar_one())


async def follower_page(
    session: AsyncSession, shop_id: UUID, *, after: UUID | None, limit: int
) -> list[UUID]:
    """Followers who have not muted this shop's offers, in a stable order for batching."""
    query = select(Follow.user_id).where(
        Follow.target_kind == "shop", Follow.target_id == shop_id, Follow.promos_muted.is_(False)
    )
    if after is not None:
        query = query.where(Follow.user_id > after)
    rows = await session.execute(query.order_by(Follow.user_id).limit(limit))
    return list(rows.scalars())


async def alert_audience(
    session: AsyncSession,
    *,
    shop_id: UUID,
    category_ids: list[UUID],
    model_id: UUID | None,
    after: UUID | None,
    limit: int,
) -> list[tuple[UUID, bool]]:
    matches = [
        and_(Follow.target_kind == "shop", Follow.target_id == shop_id),
        and_(Follow.target_kind == "category", Follow.target_id.in_(category_ids)),
    ]
    if model_id:
        matches.append(and_(Follow.target_kind == "device_model", Follow.target_id == model_id))
    # Muting a shop silences it even when a category or model also matches.
    muted = select(Follow.user_id).where(
        Follow.target_kind == "shop", Follow.target_id == shop_id, Follow.promos_muted
    )
    query = select(Follow.user_id, Follow.user_id.in_(muted)).where(or_(*matches)).distinct()
    if after:
        query = query.where(Follow.user_id > after)
    rows = await session.execute(query.order_by(Follow.user_id).limit(limit))
    return [(r[0], bool(r[1])) for r in rows]


async def post(session: AsyncSession, post_id: UUID, *, lock: bool = False) -> ShopPost | None:
    query = select(ShopPost).where(ShopPost.id == post_id)
    if lock:
        query = query.with_for_update()
    return (await session.execute(query)).scalar_one_or_none()


async def posts_of_shop(
    session: AsyncSession,
    business_id: UUID,
    *,
    before: tuple[datetime, UUID] | None,
    limit: int,
    published_only: bool = False,
) -> list[ShopPost]:
    query = select(ShopPost).where(ShopPost.business_id == business_id)
    if published_only:
        query = query.where(
            ShopPost.status == "published", ShopPost.business_id.in_(_showable_shops())
        )
    else:
        query = query.where(ShopPost.status != "removed")
    if before:
        query = query.where(tuple_(ShopPost.published_at, ShopPost.id) < before)
    rows = await session.execute(
        query.order_by(ShopPost.published_at.desc(), ShopPost.id.desc()).limit(limit)
    )
    return list(rows.scalars())


async def posts_since(session: AsyncSession, business_id: UUID, since: datetime) -> int:
    query = (
        select(func.count())
        .select_from(ShopPost)
        .where(ShopPost.business_id == business_id, ShopPost.published_at > since)
    )
    return int((await session.execute(query)).scalar_one())


async def feed(
    session: AsyncSession,
    *,
    shop_ids: list[UUID],
    category_ids: list[UUID],
    model_ids: list[UUID],
    before: tuple[datetime, UUID] | None,
    limit: int,
) -> list[ShopPost]:
    matches = []
    if shop_ids:
        matches.append(ShopPost.business_id.in_(shop_ids))
    if category_ids:
        matches.append(ShopPost.category_id.in_(category_ids))
    if model_ids:
        matches.append(ShopPost.device_model_id.in_(model_ids))
    if not matches:
        return []
    query = select(ShopPost).where(
        ShopPost.status == "published",
        ShopPost.business_id.in_(_showable_shops()),
        or_(*matches),
    )
    if before:
        query = query.where(tuple_(ShopPost.published_at, ShopPost.id) < before)
    rows = await session.execute(
        query.order_by(ShopPost.published_at.desc(), ShopPost.id.desc()).limit(limit)
    )
    return list(rows.scalars())


async def report_by(session: AsyncSession, post_id: UUID, user_id: UUID) -> PostReport | None:
    return (
        await session.execute(
            select(PostReport).where(
                PostReport.post_id == post_id, PostReport.reporter_user_id == user_id
            )
        )
    ).scalar_one_or_none()


async def open_reports(session: AsyncSession, *, limit: int) -> list[tuple[UUID, str]]:
    rows = await session.execute(
        select(PostReport.post_id, PostReport.reason)
        .where(PostReport.resolved_at.is_(None))
        .order_by(PostReport.created_at)
        .limit(limit)
    )
    return [(r.post_id, r.reason) for r in rows]


async def hidden_posts(session: AsyncSession, *, limit: int) -> list[ShopPost]:
    rows = await session.execute(
        select(ShopPost)
        .where(ShopPost.status == "hidden")
        .order_by(ShopPost.ended_at.desc(), ShopPost.id)
        .limit(limit)
    )
    return list(rows.scalars())


async def reports_of(session: AsyncSession, post_id: UUID) -> list[PostReport]:
    rows = await session.execute(
        select(PostReport).where(PostReport.post_id == post_id, PostReport.resolved_at.is_(None))
    )
    return list(rows.scalars())


async def posts_by_ids(session: AsyncSession, ids: list[UUID]) -> list[ShopPost]:
    if not ids:
        return []
    rows = await session.execute(select(ShopPost).where(ShopPost.id.in_(ids)))
    return list(rows.scalars())


async def promotion(session: AsyncSession, promotion_id: UUID) -> PostPromotion | None:
    return await session.get(PostPromotion, promotion_id, with_for_update=True)


async def promotions_of_posts(session: AsyncSession, ids: list[UUID]) -> list[PostPromotion]:
    if not ids:
        return []
    rows = await session.execute(select(PostPromotion).where(PostPromotion.post_id.in_(ids)))
    return list(rows.scalars())


async def last_promotion_at(session: AsyncSession, business_id: UUID) -> datetime | None:
    query = select(func.max(PostPromotion.created_at)).where(
        PostPromotion.business_id == business_id
    )
    return (await session.execute(query)).scalar_one_or_none()


async def stale_posts(
    session: AsyncSession, *, published_before: datetime, ended_before: datetime, limit: int
) -> list[ShopPost]:
    rows = await session.execute(
        select(ShopPost)
        .where(
            or_(
                ShopPost.published_at < published_before,
                ShopPost.ended_at < ended_before,
            )
        )
        .limit(limit)
    )
    return list(rows.scalars())


async def photos_in_use(session: AsyncSession, photo_ids: list[UUID]) -> set[UUID]:
    if not photo_ids:
        return set()
    rows = await session.execute(
        select(ShopPost.photo_ids).where(ShopPost.photo_ids.overlap(photo_ids))
    )
    return {p for ids in rows.scalars() for p in ids}
