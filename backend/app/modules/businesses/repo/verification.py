"""Queries for verification, field onboarding and QR kits (S3-05/S3-06)."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.businesses.models.verification import AgentOnboarding


async def onboarding_for(
    session: AsyncSession, *, business_id: UUID, agent_id: UUID
) -> AgentOnboarding | None:
    return (
        await session.execute(
            select(AgentOnboarding).where(
                AgentOnboarding.business_id == business_id,
                AgentOnboarding.agent_user_id == agent_id,
            )
        )
    ).scalar_one_or_none()


from datetime import datetime  # noqa: E402

from sqlalchemy import func, tuple_  # noqa: E402

from app.modules.businesses.models import Business  # noqa: E402
from app.modules.businesses.models.verification import (  # noqa: E402
    OPEN_STATUSES,
    PremisesCheck,
    QrKit,
    VerificationEvent,
    VerificationRequest,
)


async def open_request(session: AsyncSession, business_id: UUID) -> VerificationRequest | None:
    return (
        await session.execute(
            select(VerificationRequest).where(
                VerificationRequest.business_id == business_id,
                VerificationRequest.status.in_(OPEN_STATUSES),
            )
        )
    ).scalar_one_or_none()


async def get_request(
    session: AsyncSession, request_id: UUID, *, lock: bool = False
) -> VerificationRequest | None:
    stmt = select(VerificationRequest).where(VerificationRequest.id == request_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def requests_for(session: AsyncSession, business_id: UUID) -> list[VerificationRequest]:
    return list(
        (
            await session.execute(
                select(VerificationRequest)
                .where(VerificationRequest.business_id == business_id)
                .order_by(VerificationRequest.created_at.desc())
                .limit(20)
            )
        ).scalars()
    )


async def events_for(session: AsyncSession, business_id: UUID) -> list[VerificationEvent]:
    return list(
        (
            await session.execute(
                select(VerificationEvent)
                .where(VerificationEvent.business_id == business_id)
                .order_by(VerificationEvent.at.desc(), VerificationEvent.id.desc())
                .limit(50)
            )
        ).scalars()
    )


async def tier_since(session: AsyncSession, business_id: UUID, tier: str) -> datetime | None:
    """When the shop most recently *reached* `tier` (latest event with to_tier = tier)."""
    return (
        await session.execute(
            select(func.max(VerificationEvent.at)).where(
                VerificationEvent.business_id == business_id, VerificationEvent.to_tier == tier
            )
        )
    ).scalar_one_or_none()


async def queue(
    session: AsyncSession,
    *,
    statuses: list[str],
    qa_pending: bool,
    business_id: UUID | None,
    before: tuple[datetime, UUID] | None,
    limit: int,
) -> list[tuple[VerificationRequest, Business]]:
    stmt = select(VerificationRequest, Business).join(
        Business, Business.id == VerificationRequest.business_id
    )
    if business_id:
        stmt = stmt.where(VerificationRequest.business_id == business_id)
    if qa_pending:
        stmt = stmt.where(VerificationRequest.qa_state == "pending")
    else:
        stmt = stmt.where(VerificationRequest.status.in_(statuses))
    if before:
        stmt = stmt.where(
            tuple_(VerificationRequest.created_at, VerificationRequest.id) > tuple_(*before)
        )  # oldest first
    stmt = stmt.order_by(VerificationRequest.created_at, VerificationRequest.id).limit(limit + 1)
    return [(r, b) for r, b in (await session.execute(stmt)).all()]


async def add_event(session: AsyncSession, **kw: object) -> VerificationEvent:
    ev = VerificationEvent(**kw)
    session.add(ev)
    await session.flush()
    return ev


async def get_check(session: AsyncSession, check_id: UUID) -> PremisesCheck | None:
    return (
        await session.execute(select(PremisesCheck).where(PremisesCheck.id == check_id))
    ).scalar_one_or_none()


async def kit_by_code(session: AsyncSession, code: str, *, lock: bool = False) -> QrKit | None:
    stmt = select(QrKit).where(QrKit.code == code)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def onboardings_of_agent(
    session: AsyncSession, agent_id: UUID
) -> list[tuple[AgentOnboarding, Business]]:
    stmt = (
        select(AgentOnboarding, Business)
        .join(Business, Business.id == AgentOnboarding.business_id)
        .where(AgentOnboarding.agent_user_id == agent_id)
        .order_by(AgentOnboarding.created_at.desc())
        .limit(200)
    )
    return [(o, b) for o, b in (await session.execute(stmt)).all()]


async def count_onboardings_since(session: AsyncSession, agent_id: UUID, since: datetime) -> int:
    return (
        await session.execute(
            select(func.count())
            .select_from(AgentOnboarding)
            .where(AgentOnboarding.agent_user_id == agent_id, AgentOnboarding.created_at >= since)
        )
    ).scalar_one()


async def get_onboarding(
    session: AsyncSession, onboarding_id: UUID, *, lock: bool = False
) -> AgentOnboarding | None:
    stmt = select(AgentOnboarding).where(AgentOnboarding.id == onboarding_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def claimable_onboardings(
    session: AsyncSession, now: datetime
) -> list[tuple[AgentOnboarding, Business]]:
    """RLS (claimant policy) already narrows this to rows addressed to the caller's phone."""
    stmt = (
        select(AgentOnboarding, Business)
        .join(Business, Business.id == AgentOnboarding.business_id)
        .where(AgentOnboarding.status == "pending_claim", AgentOnboarding.claim_expires_at > now)
        .order_by(AgentOnboarding.created_at.desc())
    )
    return [(o, b) for o, b in (await session.execute(stmt)).all()]


async def checks_for(session: AsyncSession, business_id: UUID) -> list[PremisesCheck]:
    return list(
        (
            await session.execute(
                select(PremisesCheck)
                .where(PremisesCheck.business_id == business_id)
                .order_by(PremisesCheck.created_at.desc())
                .limit(10)
            )
        ).scalars()
    )


async def kits_of(session: AsyncSession, business_id: UUID) -> list[QrKit]:
    return list(
        (await session.execute(select(QrKit).where(QrKit.business_id == business_id))).scalars()
    )


async def list_kits(
    session: AsyncSession, *, status: str | None, after_id: UUID | None, limit: int
) -> list[QrKit]:
    stmt = select(QrKit)
    if status:
        stmt = stmt.where(QrKit.status == status)
    if after_id:
        stmt = stmt.where(QrKit.id > after_id)
    return list((await session.execute(stmt.order_by(QrKit.id).limit(limit + 1))).scalars())


async def _count(session: AsyncSession, sql: str) -> int:
    from sqlalchemy import text

    return int((await session.execute(text(sql))).scalar_one())


async def platform_stats(session: AsyncSession) -> dict[str, object]:
    from sqlalchemy import text

    rows = (
        await session.execute(text("SELECT verification_tier, count(*) FROM businesses GROUP BY 1"))
    ).all()
    tiers: dict[str, int] = {str(t): int(n) for t, n in rows}
    open_q = "SELECT count(*) FROM verification_requests WHERE status IN ('pending','needs_info')"
    return {
        "businesses_total": sum(tiers.values()),
        "businesses_by_tier": {
            t: tiers.get(t, 0) for t in ("none", "basic", "verified", "trusted")
        },
        "verification_queue": await _count(session, open_q),
        "qa_pending": await _count(
            session, "SELECT count(*) FROM verification_requests WHERE qa_state = 'pending'"
        ),
        "items_live": await _count(
            session, "SELECT count(*) FROM catalog_items WHERE status = 'active'"
        ),
        "kits_available": await _count(
            session, "SELECT count(*) FROM qr_kits WHERE status = 'available'"
        ),
        "kits_assigned": await _count(
            session, "SELECT count(*) FROM qr_kits WHERE status = 'assigned'"
        ),
    }
