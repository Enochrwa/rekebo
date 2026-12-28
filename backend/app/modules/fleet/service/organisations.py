"""Organisations, their members (invited by phone) and departments."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, Conflict, Forbidden, NotFound
from app.core.phone import mask_phone, normalise_phone
from app.db.rls import system_context
from app.modules.audit import service as audit
from app.modules.devices import service as devices
from app.modules.fleet import repo
from app.modules.fleet.models import (
    Department,
    FleetDevice,
    FleetRequest,
    Organization,
    OrganizationInvitation,
    OrganizationMember,
)
from app.modules.fleet.service import pure
from app.modules.identity import service as identity


async def require(
    session: AsyncSession,
    organisation_id: UUID,
    user_id: UUID,
    *roles: str,
    writing: bool = False,
    lock: bool = False,
) -> tuple[Organization, str]:
    """The organisation and the person's role in it. No roles given means any member."""
    async with system_context(session):
        member = await repo.member(session, organisation_id, user_id)
        org = await repo.organisation(session, organisation_id, lock=lock) if member else None
    if member is None or org is None:
        raise NotFound("fleet.not_found")
    if roles and member.role not in roles:
        raise Forbidden("fleet.role_required")
    if (writing or lock) and org.status != "active":
        raise Conflict("fleet.closed")
    return org, member.role


def _phone(raw: str, default_country: str, field: str) -> str:
    e164 = normalise_phone(raw, default_country)
    if e164 is None:
        raise AppError(
            "validation.failed",
            status=422,
            title="Validation failed",
            extra={"errors": [{"field": field, "code": "phone.invalid"}]},
        )
    return e164


async def create(
    session: AsyncSession,
    *,
    user_id: UUID,
    name: str,
    kind: str,
    district_id: UUID,
    contact_phone: str,
    default_country: str,
    now: datetime,
) -> Organization:
    phone = _phone(contact_phone, default_country, "contact_phone")
    async with system_context(session):
        # One at a time per person, so two quick taps cannot both slip under the limit.
        await session.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"org:{user_id}"))))
        if await repo.created_count(session, user_id) >= pure.ORGANISATIONS_PER_PERSON:
            raise AppError("fleet.too_many", status=422, title="Too many organisations")
        org = Organization(
            name=name,
            kind=kind,
            country_code=default_country,
            district_id=district_id,
            contact_phone=phone,
            status="active",
            device_limit=pure.DEVICE_LIMIT_UNVERIFIED,
            created_by_user_id=user_id,
            created_at=now,
        )
        session.add(org)
        await session.flush()
        session.add(OrganizationMember(organization_id=org.id, user_id=user_id, role="admin"))
        await session.flush()
        await audit.record(
            session,
            action="organisation.created",
            entity_type="organisation",
            entity_id=org.id,
            actor_user_id=user_id,
            meta={"kind": kind},
        )
    return org


async def update(
    session: AsyncSession,
    *,
    organisation_id: UUID,
    user_id: UUID,
    changes: dict[str, Any],
    default_country: str,
) -> Organization:
    org, _ = await require(session, organisation_id, user_id, "admin", lock=True)
    async with system_context(session):
        renamed = "name" in changes and changes["name"] != org.name
        if "contact_phone" in changes:
            changes["contact_phone"] = _phone(
                changes["contact_phone"], default_country, "contact_phone"
            )
        # Shops see the kind, so it is as much a claim as the name.
        renamed = renamed or ("kind" in changes and changes["kind"] != org.kind)
        for field, value in changes.items():
            setattr(org, field, value)
        # A new name is a new claim: staff look at it again.
        if renamed:
            org.verified_at, org.verified_by_user_id = None, None
            org.device_limit = min(org.device_limit, pure.DEVICE_LIMIT_UNVERIFIED)
        await session.flush()
    return org


async def close(session: AsyncSession, *, organisation_id: UUID, user_id: UUID) -> None:
    """Nothing is deleted: the devices keep their history. Running requests must end first."""
    org, _ = await require(session, organisation_id, user_id, "admin", lock=True)
    async with system_context(session):
        if await repo.live_request_count(session, org.id):
            raise Conflict("fleet.requests_open")
        # A closed organisation can no longer release or dispose, so it may not close while it
        # holds devices: their serials and IMEIs would be locked for good.
        if any(d.status == "active" for d, _ in await devices.register_of(session, f"o:{org.id}")):
            raise Conflict("fleet.devices_held")
        org.status = "closed"
        for invite_row in await repo.pending_invitations(
            session, now=datetime.min.replace(tzinfo=org.created_at.tzinfo), organisation_id=org.id
        ):
            invite_row.status = "revoked"
        await session.flush()
        await audit.record(
            session,
            action="organisation.closed",
            entity_type="organisation",
            entity_id=org.id,
            actor_user_id=user_id,
        )


async def mine(session: AsyncSession, user_id: UUID) -> list[tuple[Organization, str]]:
    async with system_context(session):
        return await repo.memberships_of(session, user_id)


async def organisations_by_id(session: AsyncSession, ids: list[UUID]) -> dict[UUID, Organization]:
    async with system_context(session):
        return await repo.organisations_by_id(session, ids)


# --- people ---------------------------------------------------------------------------------


async def list_members(
    session: AsyncSession, *, organisation_id: UUID, user_id: UUID
) -> list[dict[str, Any]]:
    await require(session, organisation_id, user_id)
    async with system_context(session):
        rows = await repo.members(session, organisation_id)
        labels = await identity.labels_for(session, [m.user_id for m in rows])
    return [
        {
            "user_id": m.user_id,
            "role": m.role,
            "display_name": labels[m.user_id].display_name if m.user_id in labels else None,
            "phone_masked": labels[m.user_id].phone_masked if m.user_id in labels else None,
            "is_me": m.user_id == user_id,
        }
        for m in rows
    ]


async def _another_admin(session: AsyncSession, organisation_id: UUID, target: UUID) -> None:
    others = [
        m
        for m in await repo.members(session, organisation_id)
        if m.role == "admin" and m.user_id != target
    ]
    if not others:
        raise Conflict("fleet.last_admin")


async def change_role(
    session: AsyncSession, *, organisation_id: UUID, user_id: UUID, target: UUID, role: str
) -> None:
    await require(session, organisation_id, user_id, "admin", lock=True)
    async with system_context(session):
        member = await repo.member(session, organisation_id, target)
        if member is None:
            raise NotFound("member.not_found")
        if member.role == "admin" and role != "admin":
            await _another_admin(session, organisation_id, target)
        member.role = role
        await audit.record(
            session,
            action="organisation.role_changed",
            entity_type="organisation",
            entity_id=organisation_id,
            actor_user_id=user_id,
            meta={"user": str(target), "to": role},
        )


async def remove_member(
    session: AsyncSession, *, organisation_id: UUID, user_id: UUID, target: UUID
) -> None:
    """An admin removes anyone; anyone may leave. The last admin stays."""
    _, role = await require(session, organisation_id, user_id)
    if target != user_id and role != "admin":
        raise Forbidden("fleet.role_required")
    async with system_context(session):
        await repo.organisation(session, organisation_id, lock=True)
        member = await repo.member(session, organisation_id, target)
        if member is None:
            raise NotFound("member.not_found")
        if member.role == "admin":
            await _another_admin(session, organisation_id, target)
        await session.delete(member)
        await session.flush()
        await audit.record(
            session,
            action="organisation.member_removed",
            entity_type="organisation",
            entity_id=organisation_id,
            actor_user_id=user_id,
            meta={"user": str(target)},
        )


async def invite(
    session: AsyncSession,
    *,
    organisation_id: UUID,
    user_id: UUID,
    phone: str,
    role: str,
    default_country: str,
    now: datetime,
) -> tuple[OrganizationInvitation, UUID | None]:
    """Returns the invitation and, if that number already has an account, whose it is."""
    await require(session, organisation_id, user_id, "admin", lock=True)
    e164 = _phone(phone, default_country, "phone")
    async with system_context(session):
        invitee = await identity.user_id_by_phone(session, e164)
        if invitee and await repo.member(session, organisation_id, invitee):
            raise Conflict("fleet.already_member")
        pending = await repo.pending_invitations(session, now=now, organisation_id=organisation_id)
        if any(i.phone_e164 == e164 for i in pending):
            raise Conflict("fleet.invitation_exists")
        if len(await repo.members(session, organisation_id)) + len(pending) >= pure.MEMBERS_MAX:
            raise AppError("fleet.members_full", status=422, title="Too many members")
        # An expired invitation to the same number is still 'pending' in the unique index.
        for stale in (
            await session.execute(
                select(OrganizationInvitation).where(
                    OrganizationInvitation.organization_id == organisation_id,
                    OrganizationInvitation.phone_e164 == e164,
                    OrganizationInvitation.status == "pending",
                )
            )
        ).scalars():
            stale.status, stale.resolved_at = "revoked", now
        await session.flush()
        row = OrganizationInvitation(
            organization_id=organisation_id,
            phone_e164=e164,
            role=role,
            status="pending",
            invited_by_user_id=user_id,
            expires_at=now + pure.INVITE_TTL,
            created_at=now,
        )
        session.add(row)
        await session.flush()
        await audit.record(
            session,
            action="organisation.invited",
            entity_type="organisation",
            entity_id=organisation_id,
            actor_user_id=user_id,
            meta={"role": role},
        )
    return row, invitee


async def invitations(
    session: AsyncSession, *, organisation_id: UUID, user_id: UUID, now: datetime
) -> list[dict[str, Any]]:
    await require(session, organisation_id, user_id, "admin")
    async with system_context(session):
        rows = await repo.pending_invitations(session, now=now, organisation_id=organisation_id)
    return [
        {
            "id": r.id,
            "phone_masked": mask_phone(r.phone_e164),
            "role": r.role,
            "expires_at": r.expires_at,
        }
        for r in rows
    ]


async def revoke_invitation(
    session: AsyncSession,
    *,
    organisation_id: UUID,
    user_id: UUID,
    invitation_id: UUID,
    now: datetime,
) -> None:
    await require(session, organisation_id, user_id, "admin")
    async with system_context(session):
        row = await repo.invitation(session, invitation_id, lock=True)
        if row is None or row.organization_id != organisation_id or row.status != "pending":
            raise NotFound("invitation.not_found")
        row.status, row.resolved_at = "revoked", now


async def my_invitations(
    session: AsyncSession, *, user_id: UUID, now: datetime
) -> list[dict[str, Any]]:
    async with system_context(session):
        phone = await identity.phone_of(session, user_id)
        if not phone:
            return []
        rows = await repo.pending_invitations(session, now=now, phone=phone)
        orgs = await repo.organisations_by_id(session, [r.organization_id for r in rows])
    return [
        {
            "id": r.id,
            "organisation_id": r.organization_id,
            "organisation_name": orgs[r.organization_id].name,
            "role": r.role,
            "expires_at": r.expires_at,
        }
        for r in rows
        if orgs[r.organization_id].status == "active"
    ]


async def _mine_to_answer(
    session: AsyncSession, user_id: UUID, invitation_id: UUID, now: datetime
) -> OrganizationInvitation:
    phone = await identity.phone_of(session, user_id)
    row = await repo.invitation(session, invitation_id, lock=True)
    if row is None or row.status != "pending" or row.phone_e164 != phone:
        raise NotFound("invitation.not_found")
    if row.expires_at <= now:
        raise AppError("invitation.expired", status=410, title="Invitation expired")
    return row


async def accept_invitation(
    session: AsyncSession, *, user_id: UUID, invitation_id: UUID, now: datetime
) -> UUID:
    async with system_context(session):
        row = await _mine_to_answer(session, user_id, invitation_id, now)
        org = await repo.organisation(session, row.organization_id, lock=True)
        if org is None or org.status != "active":
            raise NotFound("invitation.not_found")
        if await repo.member(session, org.id, user_id):
            raise Conflict("fleet.already_member")
        session.add(OrganizationMember(organization_id=org.id, user_id=user_id, role=row.role))
        row.status, row.resolved_at = "accepted", now
        await session.flush()
    return row.organization_id


async def decline_invitation(
    session: AsyncSession, *, user_id: UUID, invitation_id: UUID, now: datetime
) -> None:
    async with system_context(session):
        row = await _mine_to_answer(session, user_id, invitation_id, now)
        row.status, row.resolved_at = "declined", now


async def is_member(session: AsyncSession, organisation_id: UUID, user_id: UUID) -> bool:
    """Server use only."""
    async with system_context(session):
        return await repo.member(session, organisation_id, user_id) is not None


async def writers_of(session: AsyncSession, organisation_id: UUID) -> list[UUID]:
    """Who to tell. Server use only."""
    async with system_context(session):
        rows = await repo.members(session, organisation_id)
    return [m.user_id for m in rows if m.role in pure.WRITERS]


# --- departments ----------------------------------------------------------------------------


async def departments(
    session: AsyncSession, *, organisation_id: UUID, user_id: UUID
) -> list[Department]:
    await require(session, organisation_id, user_id)
    async with system_context(session):
        return await repo.departments(session, organisation_id)


async def _name_free(
    session: AsyncSession, organisation_id: UUID, name: str, *, but: UUID | None = None
) -> list[Department]:
    rows = await repo.departments(session, organisation_id)
    if any(d.name.lower() == name.lower() and d.id != but for d in rows):
        raise Conflict("fleet.department_exists")
    return rows


async def add_department(
    session: AsyncSession, *, organisation_id: UUID, user_id: UUID, name: str
) -> Department:
    await require(session, organisation_id, user_id, *pure.WRITERS, lock=True)
    async with system_context(session):
        if len(await _name_free(session, organisation_id, name)) >= pure.DEPARTMENTS_MAX:
            raise AppError("fleet.departments_full", status=422, title="Too many departments")
        row = Department(organization_id=organisation_id, name=name)
        session.add(row)
        await session.flush()
    return row


async def _department(
    session: AsyncSession, organisation_id: UUID, department_id: UUID
) -> Department:
    row = await session.get(Department, department_id)
    if row is None or row.organization_id != organisation_id:
        raise NotFound("fleet.department_not_found")
    return row


async def rename_department(
    session: AsyncSession,
    *,
    organisation_id: UUID,
    user_id: UUID,
    department_id: UUID,
    name: str,
) -> Department:
    await require(session, organisation_id, user_id, *pure.WRITERS, lock=True)
    async with system_context(session):
        row = await _department(session, organisation_id, department_id)
        await _name_free(session, organisation_id, name, but=row.id)
        row.name = name
        await session.flush()
    return row


async def remove_department(
    session: AsyncSession, *, organisation_id: UUID, user_id: UUID, department_id: UUID
) -> None:
    """Its devices stay with the organisation, without a department."""
    await require(session, organisation_id, user_id, *pure.WRITERS, lock=True)
    async with system_context(session):
        await session.delete(await _department(session, organisation_id, department_id))


# --- staff ----------------------------------------------------------------------------------


async def search(
    session: AsyncSession, *, unverified_only: bool, before: UUID | None, limit: int
) -> list[tuple[Organization, int]]:
    """(organisation, devices held on file) newest first, for staff."""
    async with system_context(session):
        stmt = select(Organization)
        if unverified_only:
            stmt = stmt.where(Organization.verified_at.is_(None), Organization.status == "active")
        if before:
            stmt = stmt.where(Organization.id < before)
        rows = list(
            (await session.execute(stmt.order_by(Organization.id.desc()).limit(limit))).scalars()
        )
        counts: dict[UUID, int] = {
            org: n
            for org, n in (
                await session.execute(
                    select(FleetDevice.organization_id, func.count())
                    .where(FleetDevice.organization_id.in_([o.id for o in rows]))
                    .group_by(FleetDevice.organization_id)
                )
            ).all()
        }
    return [(o, counts.get(o.id, 0)) for o in rows]


async def _for_staff(session: AsyncSession, organisation_id: UUID) -> Organization:
    org = await repo.organisation(session, organisation_id, lock=True)
    if org is None:
        raise NotFound("fleet.not_found")
    return org


async def set_verified(
    session: AsyncSession,
    *,
    organisation_id: UUID,
    staff_id: UUID,
    verified: bool,
    now: datetime,
) -> Organization:
    async with system_context(session):
        org = await _for_staff(session, organisation_id)
        org.verified_at = now if verified else None
        org.verified_by_user_id = staff_id if verified else None
        if verified:
            org.device_limit = max(org.device_limit, pure.DEVICE_LIMIT_VERIFIED)
        else:
            org.device_limit = min(org.device_limit, pure.DEVICE_LIMIT_UNVERIFIED)
        await session.flush()
        await audit.record(
            session,
            action="organisation.verified" if verified else "organisation.unverified",
            entity_type="organisation",
            entity_id=org.id,
            actor_user_id=staff_id,
        )
    return org


async def set_device_limit(
    session: AsyncSession, *, organisation_id: UUID, staff_id: UUID, limit: int
) -> Organization:
    async with system_context(session):
        org = await _for_staff(session, organisation_id)
        org.device_limit = limit
        await session.flush()
        await audit.record(
            session,
            action="organisation.device_limit",
            entity_type="organisation",
            entity_id=org.id,
            actor_user_id=staff_id,
            meta={"limit": limit},
        )
    return org


async def numbers(session: AsyncSession) -> dict[str, int]:
    """The Stage 7 gate counts institutions that actually use Fleet (10 are needed)."""
    async with system_context(session):

        async def count(stmt: Any) -> int:
            return int((await session.execute(stmt)).scalar_one())

        total = select(func.count()).select_from(Organization)
        with_devices = select(FleetDevice.organization_id).distinct()
        with_work = (
            select(FleetRequest.organization_id)
            .where(FleetRequest.status == "completed")
            .distinct()
        )
        return {
            "organisations": await count(total.where(Organization.status == "active")),
            "verified": await count(
                total.where(Organization.status == "active", Organization.verified_at.is_not(None))
            ),
            "with_devices": await count(select(func.count()).select_from(with_devices.subquery())),
            "devices": await count(select(func.count()).select_from(FleetDevice)),
            "with_completed_work": await count(
                select(func.count()).select_from(with_work.subquery())
            ),
        }
