"""Technician Passport rules (S8-02)."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, Conflict, NotFound
from app.core.public_code import new_public_code, normalise_public_code
from app.db.rls import system_context
from app.modules.audit import service as audit
from app.modules.technicians import repo
from app.modules.technicians.models import (
    TechnicianCredential,
    TechnicianEndorsement,
    TechnicianProfile,
)

MIN_RATINGS_SHOWN = 3  # an average of one or two reviews says nothing, so it is not shown
MIN_TIMED_JOBS = 5


@dataclass(frozen=True)
class PassportFacts:
    profile: TechnicianProfile
    credentials: list[TechnicianCredential]
    endorsements: list[TechnicianEndorsement]
    jobs: dict[str, Any]


async def mine(session: AsyncSession, user_id: UUID) -> TechnicianProfile | None:
    return await repo.profile_of_user(session, user_id)


async def save_profile(
    session: AsyncSession,
    *,
    user_id: UUID,
    data: dict[str, Any],
    now: datetime,
) -> TechnicianProfile:
    """Create or change the caller's own profile. A new profile starts hidden: the person decides
    when the world may see it."""
    found = await repo.profile_of_user(session, user_id)
    if found is None:
        found = TechnicianProfile(
            user_id=user_id,
            public_code=new_public_code(),
            display_name=data["display_name"],
            visibility="hidden",
        )
        session.add(found)
    for key in (
        "display_name",
        "headline",
        "bio",
        "skill_category_ids",
        "languages",
        "started_year",
        "visibility",
        "show_shops",
    ):
        if key in data:
            setattr(found, key, data[key])
    found.updated_at = now
    try:
        await session.flush()
    except IntegrityError as exc:  # pragma: no cover - 60-bit code collision
        raise Conflict("technician.try_again") from exc
    return found


async def credentials_of(session: AsyncSession, profile_id: UUID) -> list[TechnicianCredential]:
    return await repo.credentials(session, profile_id)


async def add_credential(
    session: AsyncSession, *, profile: TechnicianProfile, data: dict[str, Any]
) -> TechnicianCredential:
    if len(await repo.credentials(session, profile.id)) >= 20:
        raise AppError("technician.too_many_credentials", status=422, title="Too many entries")
    row = TechnicianCredential(profile_id=profile.id, status="reported", **data)
    session.add(row)
    await session.flush()
    return row


async def remove_credential(
    session: AsyncSession, *, profile: TechnicianProfile, credential_id: UUID
) -> None:
    row = await repo.credential(session, credential_id)
    if row is None or row.profile_id != profile.id:
        raise NotFound("technician.credential_not_found")
    await session.delete(row)
    await session.flush()


async def review_credential(
    session: AsyncSession,
    *,
    credential_id: UUID,
    reviewer_id: UUID,
    verdict: str,
    note: str | None,
    now: datetime,
) -> TechnicianCredential:
    row = await repo.credential(session, credential_id)
    if row is None:
        raise NotFound("technician.credential_not_found")
    if row.status != "reported":
        raise Conflict("technician.credential_reviewed")
    row.status = "verified" if verdict == "verify" else "rejected"
    row.review_note = note
    row.reviewed_by_user_id = reviewer_id
    row.reviewed_at = now
    await session.flush()
    await audit.record(
        session,
        action=f"technician.credential_{row.status}",
        entity_type="technician_credential",
        entity_id=row.id,
        actor_user_id=reviewer_id,
        meta={"kind": row.kind},
    )
    return row


async def queue(
    session: AsyncSession, *, status: str, limit: int
) -> list[tuple[TechnicianCredential, TechnicianProfile]]:
    return await repo.credential_queue(session, status, limit)


async def endorse(
    session: AsyncSession,
    *,
    business_id: UUID,
    code: str,
    member_user_ids: list[UUID],
    by_user_id: UUID,
) -> tuple[TechnicianEndorsement, TechnicianProfile]:
    """A shop vouches for someone who is on its team. `member_user_ids` comes from the shop's
    memberships (the caller's composition layer), so a shop cannot endorse a stranger."""
    normal = normalise_public_code(code)
    async with system_context(session):
        profile = await repo.profile_by_code(session, normal) if normal else None
        if profile is None:
            raise NotFound("technician.not_found")
        if profile.user_id not in member_user_ids:
            raise AppError(
                "technician.not_on_team",
                status=422,
                title="This person is not on your team",
            )
        existing = await repo.endorsement(session, profile.id, business_id)
        if existing is not None:
            return existing, profile
    row = TechnicianEndorsement(
        profile_id=profile.id, business_id=business_id, endorsed_by_user_id=by_user_id
    )
    session.add(row)
    await session.flush()
    return row, profile


async def withdraw_endorsement(
    session: AsyncSession, *, business_id: UUID, endorsement_id: UUID, now: datetime
) -> None:
    async with system_context(session):  # profiles belong to people; this reads one shop's rows
        rows = await repo.business_endorsements(session, business_id)
    for row, _profile in rows:
        if row.id == endorsement_id:
            row.withdrawn_at = now
            await session.flush()
            return
    raise NotFound("technician.endorsement_not_found")


async def team_endorsements(
    session: AsyncSession, business_id: UUID
) -> list[tuple[TechnicianEndorsement, TechnicianProfile]]:
    async with system_context(session):  # profiles belong to people; this reads one shop's rows
        return await repo.business_endorsements(session, business_id)


async def passport_facts(session: AsyncSession, profile: TechnicianProfile) -> PassportFacts:
    """Everything a Passport page shows, read once. Runs as the system role because it reads
    tickets and reviews of many shops; it returns counts, never rows of other people's data."""
    async with system_context(session):
        jobs = await repo.job_stats(session, profile.user_id)
        credentials = await repo.credentials(session, profile.id)
        endorsements = await repo.live_endorsements(session, profile.id)
    return PassportFacts(profile, credentials, endorsements, jobs)


async def public_facts(session: AsyncSession, code: str) -> PassportFacts:
    normal = normalise_public_code(code)
    async with system_context(session):
        profile = await repo.profile_by_code(session, normal) if normal else None
    if profile is None or profile.visibility != "public":
        raise NotFound("technician.not_found")
    return await passport_facts(session, profile)
