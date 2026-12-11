"""Platform-role administration (admin RBAC, S3-07).

Roles are embedded in access tokens, so a grant or revocation takes effect when the person's next
access token is issued (at most one access-token lifetime). Revoking also kills the person's
sessions' ability to refresh into the role because refresh re-reads the table."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFound
from app.modules.identity.models.user import PLATFORM_ROLES
from app.modules.identity.repo import users as repo


def check_role(role: str) -> str:
    if role not in PLATFORM_ROLES:
        raise AppError(
            "role.unknown",
            status=422,
            title="Unknown role",
            extra={"allowed": list(PLATFORM_ROLES)},
        )
    return role


async def grant_role(session: AsyncSession, *, phone_e164: str, role: str) -> tuple[UUID, bool]:
    """Grant `role` to the user who signed in with this verified phone. (user_id, changed)."""
    check_role(role)
    user_id = await repo.user_id_by_phone(session, phone_e164)
    if user_id is None:
        raise NotFound("user.not_found", detail="That person has not signed in to Rekebo yet")
    return user_id, await repo.grant_role(session, user_id=user_id, role=role)


async def revoke_role(session: AsyncSession, *, user_id: UUID, role: str) -> bool:
    check_role(role)
    return await repo.revoke_role(session, user_id=user_id, role=role)


async def role_holders(session: AsyncSession, *, role: str | None = None) -> list[tuple[UUID, str]]:
    if role:
        check_role(role)
    return await repo.role_holders(session, role=role)


async def roles_of(session: AsyncSession, user_id: UUID) -> frozenset[str]:
    return await repo.platform_roles_of(session, user_id)
