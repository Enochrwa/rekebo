from datetime import datetime
from typing import Any
from uuid import UUID

from geoalchemy2 import Geography
from sqlalchemy import ColumnElement, delete, exists, func, null, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.businesses.models import (
    Business,
    BusinessCategory,
    BusinessHour,
    BusinessPhoto,
    BusinessSlug,
    Invitation,
    Membership,
    ReservedSlugTerm,
)
from app.modules.businesses.reserved_slugs import Term


async def get_business(
    session: AsyncSession, business_id: UUID, *, lock: bool = False
) -> Business | None:
    stmt = select(Business).where(Business.id == business_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def get_many(session: AsyncSession, ids: list[UUID]) -> list[Business]:
    if not ids:
        return []
    return list((await session.execute(select(Business).where(Business.id.in_(ids)))).scalars())


async def all_businesses(session: AsyncSession) -> list[Business]:
    return list((await session.execute(select(Business).order_by(Business.id))).scalars())


async def get_by_slug(session: AsyncSession, slug: str) -> Business | None:
    return (
        await session.execute(select(Business).where(Business.slug == slug))
    ).scalar_one_or_none()


async def slug_taken(session: AsyncSession, slug: str) -> bool:
    """Checks the permanent registry, so suspended/closed shops still hold their address."""
    stmt = select(BusinessSlug.slug).where(BusinessSlug.slug == slug)
    return (await session.execute(stmt)).first() is not None


async def claim_slug(session: AsyncSession, *, slug: str, business_id: UUID) -> None:
    session.add(BusinessSlug(slug=slug, holder_id=business_id))
    await session.flush()


async def hours_of(session: AsyncSession, business_id: UUID) -> list[BusinessHour]:
    rows = await session.execute(
        select(BusinessHour)
        .where(BusinessHour.business_id == business_id)
        .order_by(BusinessHour.weekday, BusinessHour.opens)
    )
    return list(rows.scalars())


async def category_ids_of(session: AsyncSession, business_id: UUID) -> list[UUID]:
    rows = await session.execute(
        select(BusinessCategory.category_id).where(BusinessCategory.business_id == business_id)
    )
    return list(rows.scalars())


async def photos_of(session: AsyncSession, business_id: UUID) -> list[BusinessPhoto]:
    rows = await session.execute(
        select(BusinessPhoto)
        .where(BusinessPhoto.business_id == business_id)
        .order_by(BusinessPhoto.position)
    )
    return list(rows.scalars())


async def replace_hours(session: AsyncSession, business_id: UUID, rows: list[BusinessHour]) -> None:
    await session.execute(delete(BusinessHour).where(BusinessHour.business_id == business_id))
    session.add_all(rows)
    await session.flush()


async def replace_categories(
    session: AsyncSession, business_id: UUID, category_ids: list[UUID]
) -> None:
    await session.execute(
        delete(BusinessCategory).where(BusinessCategory.business_id == business_id)
    )
    session.add_all(
        [
            BusinessCategory(business_id=business_id, category_id=c)
            for c in dict.fromkeys(category_ids)
        ]
    )
    await session.flush()


async def replace_photos(session: AsyncSession, business_id: UUID, media_ids: list[UUID]) -> None:
    await session.execute(delete(BusinessPhoto).where(BusinessPhoto.business_id == business_id))
    session.add_all(
        [
            BusinessPhoto(business_id=business_id, media_id=m, position=i)
            for i, m in enumerate(dict.fromkeys(media_ids))
        ]
    )
    await session.flush()


# --- memberships ---------------------------------------------------------------------------
async def membership(
    session: AsyncSession, *, user_id: UUID, business_id: UUID
) -> Membership | None:
    stmt = select(Membership).where(
        Membership.user_id == user_id, Membership.business_id == business_id
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def memberships_of_user(session: AsyncSession, user_id: UUID) -> list[Membership]:
    rows = await session.execute(
        select(Membership).where(Membership.user_id == user_id).order_by(Membership.created_at)
    )
    return list(rows.scalars())


async def members(session: AsyncSession, business_id: UUID) -> list[Membership]:
    rows = await session.execute(
        select(Membership)
        .where(Membership.business_id == business_id)
        .order_by(Membership.created_at)
    )
    return list(rows.scalars())


async def count_owners(session: AsyncSession, business_id: UUID) -> int:
    stmt = (
        select(func.count())
        .select_from(Membership)
        .where(Membership.business_id == business_id, Membership.role == "owner")
    )
    return int((await session.execute(stmt)).scalar_one())


async def count_owned_by(session: AsyncSession, user_id: UUID) -> int:
    stmt = (
        select(func.count())
        .select_from(Membership)
        .where(Membership.user_id == user_id, Membership.role == "owner")
    )
    return int((await session.execute(stmt)).scalar_one())


# --- invitations ---------------------------------------------------------------------------
async def pending_invitations(
    session: AsyncSession, business_id: UUID, *, now: datetime
) -> list[Invitation]:
    rows = await session.execute(
        select(Invitation)
        .where(
            Invitation.business_id == business_id,
            Invitation.status == "pending",
            Invitation.expires_at > now,
        )
        .order_by(Invitation.created_at.desc())
    )
    return list(rows.scalars())


async def invitation(
    session: AsyncSession, invitation_id: UUID, *, lock: bool = False
) -> Invitation | None:
    stmt = select(Invitation).where(Invitation.id == invitation_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def invitations_for_invitee(session: AsyncSession, *, now: datetime) -> list[Invitation]:
    """Relies on the invitee-read RLS policy: only invitations to the caller's verified phone."""
    rows = await session.execute(
        select(Invitation)
        .where(Invitation.status == "pending", Invitation.expires_at > now)
        .order_by(Invitation.created_at.desc())
    )
    return list(rows.scalars())


async def pending_for_phone(
    session: AsyncSession, business_id: UUID, phone: str, *, now: datetime
) -> Invitation | None:
    stmt = select(Invitation).where(
        Invitation.business_id == business_id,
        Invitation.phone_e164 == phone,
        Invitation.status == "pending",
        Invitation.expires_at > now,
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def reserved_terms(session: AsyncSession) -> list["Term"]:
    rows = await session.execute(select(ReservedSlugTerm.term, ReservedSlugTerm.match))
    return [Term(t, m) for t, m in rows.all()]


async def get_by_any_slug(session: AsyncSession, slug: str) -> Business | None:
    """Resolve a slug that may be a RETIRED address: the permanent registry points at the owner."""
    stmt = (
        select(Business)
        .join(BusinessSlug, BusinessSlug.holder_id == Business.id)
        .where(BusinessSlug.slug == slug)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def is_agent_unclaimed(session: AsyncSession, business_id: UUID) -> bool:
    """True while a field-onboarded shop still waits for its owner (no basic tier before that)."""
    from app.modules.businesses.models.verification import AgentOnboarding

    return (
        await session.execute(
            select(AgentOnboarding.id).where(
                AgentOnboarding.business_id == business_id,
                AgentOnboarding.status == "pending_claim",
            )
        )
    ).first() is not None


async def request_candidates(
    session: AsyncSession,
    *,
    category_ids: list[UUID],
    area_ids: list[UUID],
    point: tuple[float, float] | None,
    radius_m: int,
    limit: int,
) -> list[tuple[Business, int | None]]:
    """Active shops doing this kind of work, inside `area_ids` or within `radius_m` of `point`
    (lat, lng). Returns (shop, distance in metres or None)."""
    matches_category = exists().where(
        BusinessCategory.business_id == Business.id,
        BusinessCategory.category_id.in_(category_ids),
    )
    where: ColumnElement[bool] = Business.admin_area_id.in_(area_ids)
    distance: ColumnElement[Any] = null()
    order: list[Any] = [Business.id]  # Postgres rejects ORDER BY a NULL constant
    if point is not None:
        here = func.ST_SetSRID(func.ST_MakePoint(point[1], point[0]), 4326).cast(
            Geography(srid=4326)
        )
        distance = func.ST_Distance(Business.location, here)
        where = or_(where, func.ST_DWithin(Business.location, here, radius_m))
        order.insert(0, distance.asc().nulls_last())
    rows = await session.execute(
        select(Business, distance.label("distance"))
        .where(Business.status == "active", matches_category, where)
        .order_by(*order)
        .limit(limit)
    )
    return [(row[0], None if row[1] is None else round(row[1])) for row in rows.all()]


async def indexable_shops(
    session: AsyncSession, *, after: str | None, limit: int
) -> list[tuple[str, datetime]]:
    """(slug, updated_at) of shops that pass the indexing policy, in slug order."""
    stmt = (
        select(Business.slug, Business.updated_at)
        .where(
            Business.status == "active",
            Business.verification_tier != "none",
            Business.lat.is_not(None),
            Business.lng.is_not(None),
            exists().where(BusinessHour.business_id == Business.id),
            or_(
                Business.cover_media_id.is_not(None),
                exists().where(BusinessPhoto.business_id == Business.id),
            ),
        )
        .order_by(Business.slug)
        .limit(limit)
    )
    if after:
        stmt = stmt.where(Business.slug > after)
    return [(row.slug, row.updated_at) for row in await session.execute(stmt)]
