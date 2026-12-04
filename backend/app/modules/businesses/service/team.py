"""Team: memberships, roles and invite-by-phone (E1). Invariants enforced here:
* a business always keeps at least one owner;
* only owners change roles; managers can only add/remove technicians and cashiers;
* seats are an entitlement (`staff.members_max`) counted over members + pending invitations."""

from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, Forbidden, NotFound
from app.core.phone import mask_phone, normalise_phone
from app.db.rls import set_rls_context
from app.modules.audit import service as audit
from app.modules.billing import service as billing
from app.modules.businesses import repo
from app.modules.businesses.models import Invitation, Membership
from app.modules.businesses.service.context import BusinessContext
from app.modules.identity import service as identity

INVITE_TTL = timedelta(days=14)
MANAGER_MANAGES = {"technician", "cashier"}


async def list_members(
    session: AsyncSession, *, business_id: UUID, me: UUID
) -> list[dict[str, Any]]:
    members = await repo.members(session, business_id)
    labels = await identity.labels_for(session, [m.user_id for m in members])
    out = []
    for m in members:
        label = labels.get(m.user_id)
        out.append(
            {
                "user_id": m.user_id,
                "role": m.role,
                "display_name": label.display_name if label else None,
                "phone_masked": label.phone_masked if label else None,
                "is_me": m.user_id == me,
                "since": m.created_at,
            }
        )
    return out


async def _target(session: AsyncSession, business_id: UUID, user_id: UUID) -> Membership:
    m = await repo.membership(session, user_id=user_id, business_id=business_id)
    if m is None:
        raise NotFound("member.not_found")
    return m


async def change_role(
    session: AsyncSession,
    *,
    actor_id: UUID,
    actor_role: str,
    business_id: UUID,
    target_user_id: UUID,
    new_role: str,
    ip_hash: str | None,
) -> None:
    if actor_role != "owner":
        raise Forbidden("business.role_required")
    target = await _target(session, business_id, target_user_id)
    if (
        target.role == "owner"
        and new_role != "owner"
        and await repo.count_owners(session, business_id) <= 1
    ):
        raise AppError("business.last_owner", status=409, title="A shop needs at least one owner")
    old = target.role
    target.role = new_role
    await audit.record(
        session,
        action="member.role_changed",
        entity_type="business",
        entity_id=business_id,
        actor_user_id=actor_id,
        ip_hash=ip_hash,
        meta={"user": str(target_user_id), "from": old, "to": new_role},
    )


async def remove_member(
    session: AsyncSession,
    *,
    actor_id: UUID,
    actor_role: str,
    business_id: UUID,
    target_user_id: UUID,
    ip_hash: str | None,
) -> None:
    target = await _target(session, business_id, target_user_id)
    leaving = target_user_id == actor_id
    if not leaving and not (
        actor_role == "owner" or (actor_role == "manager" and target.role in MANAGER_MANAGES)
    ):
        raise Forbidden("business.role_required")
    if target.role == "owner" and await repo.count_owners(session, business_id) <= 1:
        raise AppError("business.last_owner", status=409, title="A shop needs at least one owner")
    await session.delete(target)
    await session.flush()
    await audit.record(
        session,
        action="member.left" if leaving else "member.removed",
        entity_type="business",
        entity_id=business_id,
        actor_user_id=actor_id,
        ip_hash=ip_hash,
        meta={"user": str(target_user_id)},
    )


async def _seats_used(session: AsyncSession, business_id: UUID, now: datetime) -> int:
    return len(await repo.members(session, business_id)) + len(
        await repo.pending_invitations(session, business_id, now=now)
    )


async def create_invitation(
    session: AsyncSession,
    ctx: BusinessContext,
    *,
    business_id: UUID,
    actor_id: UUID,
    actor_role: str,
    phone: str,
    role: str,
    now: datetime,
    ip_hash: str | None,
) -> Invitation:
    if actor_role == "manager" and role not in MANAGER_MANAGES:
        raise Forbidden("business.role_required")
    e164 = normalise_phone(phone, ctx.settings.default_country_code)
    if e164 is None:
        raise AppError(
            "validation.failed",
            status=422,
            title="Validation failed",
            extra={"errors": [{"field": "phone", "code": "phone.invalid"}]},
        )
    if (uid := await identity.user_id_by_phone(session, e164)) and await repo.membership(
        session, user_id=uid, business_id=business_id
    ):
        raise AppError("business.already_member", status=409, title="Already on the team")
    if await repo.pending_for_phone(session, business_id, e164, now=now):
        raise AppError("business.invitation_exists", status=409, title="Already invited")
    biz = await repo.get_business(session, business_id)
    if biz is None:
        raise NotFound("business.not_found")
    await billing.require_below(
        session,
        plan_id=biz.plan_id,
        capability="staff.members_max",
        current=await _seats_used(session, business_id, now),
    )
    inv = Invitation(
        business_id=business_id,
        phone_e164=e164,
        role=role,
        invited_by_user_id=actor_id,
        expires_at=now + INVITE_TTL,
        created_at=now,
    )
    session.add(inv)
    await session.flush()
    await audit.record(
        session,
        action="invitation.created",
        entity_type="business",
        entity_id=business_id,
        actor_user_id=actor_id,
        ip_hash=ip_hash,
        meta={"role": role, "invitation": str(inv.id)},
    )
    return inv


async def list_invitations(
    session: AsyncSession, *, business_id: UUID, now: datetime
) -> list[Invitation]:
    return await repo.pending_invitations(session, business_id, now=now)


async def revoke_invitation(
    session: AsyncSession,
    *,
    business_id: UUID,
    invitation_id: UUID,
    actor_id: UUID,
    now: datetime,
    ip_hash: str | None,
) -> None:
    inv = await repo.invitation(session, invitation_id, lock=True)
    if inv is None or inv.business_id != business_id or inv.status != "pending":
        raise NotFound("invitation.not_found")
    inv.status, inv.resolved_at = "revoked", now
    await audit.record(
        session,
        action="invitation.revoked",
        entity_type="business",
        entity_id=business_id,
        actor_user_id=actor_id,
        ip_hash=ip_hash,
        meta={"invitation": str(invitation_id)},
    )


async def my_invitations(session: AsyncSession, *, now: datetime) -> list[dict[str, Any]]:
    out = []
    for inv in await repo.invitations_for_invitee(session, now=now):
        biz = await repo.get_business(session, inv.business_id)
        out.append(
            {
                "id": inv.id,
                "business_id": inv.business_id,
                "business_name": biz.name if biz else None,
                "business_slug": biz.slug if biz else None,
                "phone_masked": mask_phone(inv.phone_e164),
                "role": inv.role,
                "expires_at": inv.expires_at,
                "created_at": inv.created_at,
            }
        )
    return out


async def _open_invitation_for_me(
    session: AsyncSession, *, user_id: UUID, invitation_id: UUID, now: datetime
) -> Invitation:
    probe = await repo.invitation(session, invitation_id)  # invitee-read policy: only mine
    if probe is None:
        raise NotFound("invitation.not_found")
    # Act inside the inviting business so the tenant policy allows the write (and the row lock).
    await set_rls_context(session, user_id=user_id, business_id=probe.business_id)
    inv = await repo.invitation(session, invitation_id, lock=True)
    if inv is None or inv.status != "pending":
        raise NotFound("invitation.not_found")
    if inv.expires_at <= now:
        raise AppError("invitation.expired", status=410, title="Invitation expired")
    return inv


async def accept_invitation(
    session: AsyncSession, *, user_id: UUID, invitation_id: UUID, now: datetime, ip_hash: str | None
) -> UUID:
    inv = await _open_invitation_for_me(
        session, user_id=user_id, invitation_id=invitation_id, now=now
    )
    biz = await repo.get_business(session, inv.business_id)
    if biz is None or biz.status != "active":
        raise NotFound("invitation.not_found")
    if await repo.membership(session, user_id=user_id, business_id=inv.business_id):
        raise AppError("business.already_member", status=409, title="Already on the team")
    # This invitation already holds a seat, so only the members count is compared to the limit.
    await billing.require_below(
        session,
        plan_id=biz.plan_id,
        capability="staff.members_max",
        current=len(await repo.members(session, inv.business_id)),
    )
    session.add(Membership(business_id=inv.business_id, user_id=user_id, role=inv.role))
    inv.status, inv.resolved_at = "accepted", now
    await session.flush()
    await audit.record(
        session,
        action="invitation.accepted",
        entity_type="business",
        entity_id=inv.business_id,
        actor_user_id=user_id,
        ip_hash=ip_hash,
        meta={"role": inv.role},
    )
    return inv.business_id


async def decline_invitation(
    session: AsyncSession, *, user_id: UUID, invitation_id: UUID, now: datetime, ip_hash: str | None
) -> None:
    inv = await _open_invitation_for_me(
        session, user_id=user_id, invitation_id=invitation_id, now=now
    )
    inv.status, inv.resolved_at = "declined", now
    await audit.record(
        session,
        action="invitation.declined",
        entity_type="business",
        entity_id=inv.business_id,
        actor_user_id=user_id,
        ip_hash=ip_hash,
    )
