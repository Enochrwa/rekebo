"""Queries for the technician module. Job numbers are read with plain SQL over the repair tickets
and reviews: this module owns no job table on purpose (nobody can type a job into a Passport)."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.technicians.models import (
    TechnicianCredential,
    TechnicianEndorsement,
    TechnicianProfile,
)


async def profile_of_user(session: AsyncSession, user_id: UUID) -> TechnicianProfile | None:
    return (
        await session.execute(select(TechnicianProfile).where(TechnicianProfile.user_id == user_id))
    ).scalar_one_or_none()


async def profile_by_code(session: AsyncSession, code: str) -> TechnicianProfile | None:
    return (
        await session.execute(
            select(TechnicianProfile).where(TechnicianProfile.public_code == code)
        )
    ).scalar_one_or_none()


async def profile(session: AsyncSession, profile_id: UUID) -> TechnicianProfile | None:
    return await session.get(TechnicianProfile, profile_id)


async def credentials(session: AsyncSession, profile_id: UUID) -> list[TechnicianCredential]:
    rows = await session.execute(
        select(TechnicianCredential)
        .where(TechnicianCredential.profile_id == profile_id)
        .order_by(TechnicianCredential.created_at)
    )
    return list(rows.scalars())


async def credential(session: AsyncSession, credential_id: UUID) -> TechnicianCredential | None:
    return await session.get(TechnicianCredential, credential_id)


async def credential_queue(
    session: AsyncSession, status: str, limit: int
) -> list[tuple[TechnicianCredential, TechnicianProfile]]:
    rows = await session.execute(
        select(TechnicianCredential, TechnicianProfile)
        .join(TechnicianProfile, TechnicianProfile.id == TechnicianCredential.profile_id)
        .where(TechnicianCredential.status == status)
        .order_by(TechnicianCredential.created_at)
        .limit(limit)
    )
    return [(c, p) for c, p in rows.all()]


async def live_endorsements(session: AsyncSession, profile_id: UUID) -> list[TechnicianEndorsement]:
    rows = await session.execute(
        select(TechnicianEndorsement)
        .where(
            TechnicianEndorsement.profile_id == profile_id,
            TechnicianEndorsement.withdrawn_at.is_(None),
        )
        .order_by(TechnicianEndorsement.created_at)
    )
    return list(rows.scalars())


async def endorsement(
    session: AsyncSession, profile_id: UUID, business_id: UUID
) -> TechnicianEndorsement | None:
    return (
        await session.execute(
            select(TechnicianEndorsement).where(
                TechnicianEndorsement.profile_id == profile_id,
                TechnicianEndorsement.business_id == business_id,
                TechnicianEndorsement.withdrawn_at.is_(None),
            )
        )
    ).scalar_one_or_none()


async def business_endorsements(
    session: AsyncSession, business_id: UUID
) -> list[tuple[TechnicianEndorsement, TechnicianProfile]]:
    rows = await session.execute(
        select(TechnicianEndorsement, TechnicianProfile)
        .join(TechnicianProfile, TechnicianProfile.id == TechnicianEndorsement.profile_id)
        .where(
            TechnicianEndorsement.business_id == business_id,
            TechnicianEndorsement.withdrawn_at.is_(None),
        )
    )
    return [(e, p) for e, p in rows.all()]


async def job_stats(session: AsyncSession, user_id: UUID) -> dict[str, Any]:
    """Collected repairs this person was assigned to, across every shop they worked for. Needs the
    system RLS context. No customer, amount or phone is selected."""
    totals = (
        await session.execute(
            text(
                "SELECT count(*) AS total, "
                "count(*) FILTER (WHERE collection_basis = 'customer') AS confirmed, "
                "min(collected_at) AS first_at, "
                "count(*) FILTER (WHERE ready_at IS NOT NULL AND ready_at <= promised_ready_at) "
                "  AS on_time, "
                "count(*) FILTER (WHERE ready_at IS NOT NULL) AS timed "
                "FROM tickets WHERE technician_user_id = :u AND status = 'collected'"
            ),
            {"u": user_id},
        )
    ).one()
    by_category = (
        await session.execute(
            text(
                "SELECT category_id, count(*) AS n FROM tickets "
                "WHERE technician_user_id = :u AND status = 'collected' "
                "GROUP BY category_id ORDER BY n DESC, category_id"
            ),
            {"u": user_id},
        )
    ).all()
    shops = (
        (
            await session.execute(
                text(
                    "SELECT DISTINCT business_id FROM tickets "
                    "WHERE technician_user_id = :u AND status = 'collected'"
                ),
                {"u": user_id},
            )
        )
        .scalars()
        .all()
    )
    rating = (
        await session.execute(
            text(
                "SELECT count(*) AS n, avg(r.rating)::float AS average FROM reviews r "
                "JOIN tickets t ON t.id = r.ticket_id "
                "WHERE t.technician_user_id = :u AND r.status = 'published'"
            ),
            {"u": user_id},
        )
    ).one()
    first_at: datetime | None = totals.first_at
    return {
        "total": int(totals.total),
        "confirmed": int(totals.confirmed),
        "first_at": first_at,
        "on_time": int(totals.on_time),
        "timed": int(totals.timed),
        "by_category": [(row.category_id, int(row.n)) for row in by_category],
        "business_ids": list(shops),
        "rating_count": int(rating.n),
        "rating_average": float(rating.average) if rating.average is not None else None,
    }
