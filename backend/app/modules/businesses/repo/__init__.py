from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, select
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
