from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.core.phone import mask_phone
from app.modules.identity.models import User
from app.modules.identity.repo import users as repo
from app.modules.identity.service import consents as consent_service


@dataclass(frozen=True)
class IdentifierView:
    kind: str
    masked: str
    verified: bool
    primary: bool


@dataclass(frozen=True)
class Profile:
    user: User
    identifiers: list[IdentifierView]
    roles: frozenset[str]
    pending_consents: list[consent_service.ConsentStatus]


async def get_profile(session: AsyncSession, user_id: UUID, *, now: datetime) -> Profile:
    user = await repo.get_user(session, user_id)
    if user is None or user.status == "deleted":
        raise NotFound("user.not_found")
    identifiers = [
        IdentifierView(
            kind=i.kind,
            masked=mask_phone(i.value_normalised) if i.kind in ("phone", "whatsapp") else "•••",
            verified=i.verified_at is not None,
            primary=i.is_primary,
        )
        for i in await repo.identifiers_of(session, user_id)
    ]
    return Profile(
        user=user,
        identifiers=identifiers,
        roles=await repo.platform_roles_of(session, user_id),
        pending_consents=await consent_service.pending_required(session, user_id, now=now),
    )


async def update_profile(
    session: AsyncSession,
    user_id: UUID,
    *,
    display_name: str | None,
    lang: str | None,
    clear_display_name: bool = False,
    now: datetime,
) -> Profile:
    user = await repo.get_user(session, user_id)
    if user is None:
        raise NotFound("user.not_found")
    if clear_display_name:
        user.display_name = None
    elif display_name is not None:
        user.display_name = display_name.strip() or None
    if lang is not None:
        user.lang = lang
    return await get_profile(session, user_id, now=now)


@dataclass(frozen=True)
class UserLabel:
    display_name: str | None
    phone_masked: str | None


async def labels_for(session: AsyncSession, user_ids: list[UUID]) -> dict[UUID, UserLabel]:
    """Safe-to-show labels for other users (name + masked phone), e.g. in a team list."""
    raw = await repo.labels_for(session, user_ids)
    return {
        uid: UserLabel(name, mask_phone(phone) if phone else None)
        for uid, (name, phone) in raw.items()
    }


async def user_id_by_phone(session: AsyncSession, e164: str) -> UUID | None:
    return await repo.user_id_by_phone(session, e164)


async def phone_of(session: AsyncSession, user_id: UUID) -> str | None:
    """The user's verified phone in E.164. For server-side delivery only: never return it in an
    API response."""
    found = (await repo.labels_for(session, [user_id])).get(user_id)
    return found[1] if found else None


async def lang_of(session: AsyncSession, user_id: UUID) -> str:
    """The person's chosen language, for server-side messages."""
    user = await repo.get_user(session, user_id)
    return user.lang if user else "rw"
