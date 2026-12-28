"""Fleet queries. Callers hold the system context and have checked membership."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.fleet.models import (
    Department,
    FleetDevice,
    FleetLine,
    FleetQuote,
    FleetQuoteLine,
    FleetRequest,
    Organization,
    OrganizationInvitation,
    OrganizationMember,
)

LIVE_REQUEST = ("open", "awarded")


async def organisation(
    session: AsyncSession, organisation_id: UUID, *, lock: bool = False
) -> Organization | None:
    stmt = select(Organization).where(Organization.id == organisation_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def organisations_by_id(session: AsyncSession, ids: list[UUID]) -> dict[UUID, Organization]:
    rows = await session.execute(select(Organization).where(Organization.id.in_(ids)))
    return {o.id: o for o in rows.scalars()}


async def memberships_of(session: AsyncSession, user_id: UUID) -> list[tuple[Organization, str]]:
    rows = await session.execute(
        select(Organization, OrganizationMember.role)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .where(OrganizationMember.user_id == user_id)
        .order_by(Organization.id)
    )
    return [(o, r) for o, r in rows.all()]


async def created_count(session: AsyncSession, user_id: UUID) -> int:
    stmt = (
        select(func.count())
        .select_from(Organization)
        .where(Organization.created_by_user_id == user_id, Organization.status == "active")
    )
    return int((await session.execute(stmt)).scalar_one())


async def member(
    session: AsyncSession, organisation_id: UUID, user_id: UUID
) -> OrganizationMember | None:
    return (
        await session.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == organisation_id,
                OrganizationMember.user_id == user_id,
            )
        )
    ).scalar_one_or_none()


async def members(session: AsyncSession, organisation_id: UUID) -> list[OrganizationMember]:
    rows = await session.execute(
        select(OrganizationMember)
        .where(OrganizationMember.organization_id == organisation_id)
        .order_by(OrganizationMember.id)
    )
    return list(rows.scalars())


async def invitation(
    session: AsyncSession, invitation_id: UUID, *, lock: bool = False
) -> OrganizationInvitation | None:
    stmt = select(OrganizationInvitation).where(OrganizationInvitation.id == invitation_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def pending_invitations(
    session: AsyncSession,
    *,
    now: datetime,
    organisation_id: UUID | None = None,
    phone: str | None = None,
) -> list[OrganizationInvitation]:
    stmt = select(OrganizationInvitation).where(
        OrganizationInvitation.status == "pending", OrganizationInvitation.expires_at > now
    )
    if organisation_id:
        stmt = stmt.where(OrganizationInvitation.organization_id == organisation_id)
    if phone:
        stmt = stmt.where(OrganizationInvitation.phone_e164 == phone)
    return list((await session.execute(stmt.order_by(OrganizationInvitation.id))).scalars())


async def departments(session: AsyncSession, organisation_id: UUID) -> list[Department]:
    rows = await session.execute(
        select(Department)
        .where(Department.organization_id == organisation_id)
        .order_by(func.lower(Department.name))
    )
    return list(rows.scalars())


async def fleet_devices(session: AsyncSession, organisation_id: UUID) -> dict[UUID, FleetDevice]:
    rows = await session.execute(
        select(FleetDevice).where(FleetDevice.organization_id == organisation_id)
    )
    return {d.device_id: d for d in rows.scalars()}


async def fleet_device(
    session: AsyncSession, organisation_id: UUID, device_id: UUID
) -> FleetDevice | None:
    return (
        await session.execute(
            select(FleetDevice).where(
                FleetDevice.organization_id == organisation_id,
                FleetDevice.device_id == device_id,
            )
        )
    ).scalar_one_or_none()


async def devices_in_live_requests(session: AsyncSession, device_ids: list[UUID]) -> set[UUID]:
    """Devices with work still going on under a group request."""
    if not device_ids:
        return set()
    rows = await session.execute(
        select(FleetLine.device_id)
        .join(FleetRequest, FleetRequest.id == FleetLine.request_id)
        .where(
            FleetLine.device_id.in_(device_ids),
            FleetRequest.status.in_(LIVE_REQUEST),
            FleetLine.status.in_(("pending", "done")),
        )
    )
    return set(rows.scalars())


async def request(
    session: AsyncSession, request_id: UUID, *, lock: bool = False
) -> FleetRequest | None:
    stmt = select(FleetRequest).where(FleetRequest.id == request_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def requests_of(
    session: AsyncSession, organisation_id: UUID, *, before: UUID | None, limit: int
) -> list[FleetRequest]:
    stmt = select(FleetRequest).where(FleetRequest.organization_id == organisation_id)
    if before:
        stmt = stmt.where(FleetRequest.id < before)
    rows = await session.execute(stmt.order_by(FleetRequest.id.desc()).limit(limit))
    return list(rows.scalars())


async def live_request_count(session: AsyncSession, organisation_id: UUID) -> int:
    return int(
        (
            await session.execute(
                select(func.count())
                .select_from(FleetRequest)
                .where(
                    FleetRequest.organization_id == organisation_id,
                    FleetRequest.status.in_(LIVE_REQUEST),
                )
            )
        ).scalar_one()
    )


async def lines_of(session: AsyncSession, request_ids: list[UUID]) -> list[FleetLine]:
    if not request_ids:
        return []
    rows = await session.execute(
        select(FleetLine).where(FleetLine.request_id.in_(request_ids)).order_by(FleetLine.id)
    )
    return list(rows.scalars())


async def quotes_of(session: AsyncSession, request_ids: list[UUID]) -> list[FleetQuote]:
    if not request_ids:
        return []
    rows = await session.execute(
        select(FleetQuote)
        .where(FleetQuote.request_id.in_(request_ids))
        .order_by(FleetQuote.total, FleetQuote.id)
    )
    return list(rows.scalars())


async def quote_of_shop(
    session: AsyncSession, request_id: UUID, business_id: UUID
) -> FleetQuote | None:
    return (
        await session.execute(
            select(FleetQuote).where(
                FleetQuote.request_id == request_id, FleetQuote.business_id == business_id
            )
        )
    ).scalar_one_or_none()


async def quote_lines(session: AsyncSession, quote_ids: list[UUID]) -> list[FleetQuoteLine]:
    if not quote_ids:
        return []
    rows = await session.execute(
        select(FleetQuoteLine).where(FleetQuoteLine.quote_id.in_(quote_ids))
    )
    return list(rows.scalars())
