from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models import PlatformRole, User, UserIdentifier


async def get_user(session: AsyncSession, user_id: UUID) -> User | None:
    return await session.get(User, user_id)


async def find_by_identifier(
    session: AsyncSession, *, kind: str, value: str
) -> tuple[User, UserIdentifier] | None:
    row = (
        await session.execute(
            select(User, UserIdentifier)
            .join(UserIdentifier, UserIdentifier.user_id == User.id)
            .where(UserIdentifier.kind == kind, UserIdentifier.value_normalised == value)
        )
    ).first()
    return (row[0], row[1]) if row else None


async def add_user(
    session: AsyncSession,
    *,
    lang: str,
    country_code: str,
    kind: str,
    value: str,
    verified_at: datetime,
) -> tuple[User, UserIdentifier]:
    user = User(lang=lang, country_code=country_code, status="active")
    session.add(user)
    await session.flush()
    identifier = UserIdentifier(
        user_id=user.id, kind=kind, value_normalised=value, verified_at=verified_at, is_primary=True
    )
    session.add(identifier)
    await session.flush()
    return user, identifier


async def identifiers_of(session: AsyncSession, user_id: UUID) -> list[UserIdentifier]:
    rows = await session.execute(
        select(UserIdentifier)
        .where(UserIdentifier.user_id == user_id)
        .order_by(UserIdentifier.is_primary.desc(), UserIdentifier.created_at)
    )
    return list(rows.scalars())


async def platform_roles_of(session: AsyncSession, user_id: UUID) -> frozenset[str]:
    rows = await session.execute(select(PlatformRole.role).where(PlatformRole.user_id == user_id))
    return frozenset(rows.scalars())


async def labels_for(
    session: AsyncSession, user_ids: list[UUID]
) -> dict[UUID, tuple[str | None, str | None]]:
    """user_id -> (display_name, primary phone E.164)."""
    if not user_ids:
        return {}
    rows = await session.execute(
        select(User.id, User.display_name, UserIdentifier.value_normalised)
        .outerjoin(
            UserIdentifier,
            (UserIdentifier.user_id == User.id) & (UserIdentifier.kind == "phone"),
        )
        .where(User.id.in_(user_ids))
    )
    return {uid: (name, phone) for uid, name, phone in rows.all()}


async def user_id_by_phone(session: AsyncSession, e164: str) -> UUID | None:
    found = await find_by_identifier(session, kind="phone", value=e164)
    return found[0].id if found else None


async def grant_role(session: AsyncSession, *, user_id: UUID, role: str) -> bool:
    """Returns False when the user already had the role."""
    exists = await session.execute(
        select(PlatformRole.id).where(PlatformRole.user_id == user_id, PlatformRole.role == role)
    )
    if exists.first():
        return False
    session.add(PlatformRole(user_id=user_id, role=role))
    await session.flush()
    return True


async def revoke_role(session: AsyncSession, *, user_id: UUID, role: str) -> bool:
    from sqlalchemy import delete

    done = await session.execute(
        delete(PlatformRole).where(PlatformRole.user_id == user_id, PlatformRole.role == role)
    )
    return bool(done.rowcount)  # type: ignore[attr-defined]


async def role_holders(session: AsyncSession, *, role: str | None) -> list[tuple[UUID, str]]:
    stmt = select(PlatformRole.user_id, PlatformRole.role).order_by(PlatformRole.created_at)
    if role:
        stmt = stmt.where(PlatformRole.role == role)
    return [(u, r) for u, r in (await session.execute(stmt)).all()]
