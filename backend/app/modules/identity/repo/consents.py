from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models import Consent, PrivacyNoticeVersion


async def current_notices(session: AsyncSession, *, now: datetime) -> list[PrivacyNoticeVersion]:
    """Highest effective version per purpose."""
    latest = (
        select(
            PrivacyNoticeVersion.purpose, func.max(PrivacyNoticeVersion.version).label("version")
        )
        .where(PrivacyNoticeVersion.effective_from <= now)
        .group_by(PrivacyNoticeVersion.purpose)
        .subquery()
    )
    rows = await session.execute(
        select(PrivacyNoticeVersion)
        .join(
            latest,
            (PrivacyNoticeVersion.purpose == latest.c.purpose)
            & (PrivacyNoticeVersion.version == latest.c.version),
        )
        .order_by(PrivacyNoticeVersion.required.desc(), PrivacyNoticeVersion.purpose)
    )
    return list(rows.scalars())


async def active_consents(session: AsyncSession, user_id: UUID) -> dict[str, Consent]:
    rows = await session.execute(
        select(Consent).where(Consent.subject_user_id == user_id, Consent.revoked_at.is_(None))
    )
    return {c.purpose: c for c in rows.scalars()}


async def grant(
    session: AsyncSession,
    *,
    user_id: UUID,
    purpose: str,
    version: int,
    evidence: dict[str, object],
    now: datetime,
) -> Consent:
    row = Consent(
        subject_user_id=user_id,
        purpose=purpose,
        version=version,
        granted_at=now,
        created_at=now,
        evidence=evidence,
    )
    session.add(row)
    await session.flush()
    return row


async def revoke(session: AsyncSession, *, consent_id: UUID, now: datetime) -> None:
    await session.execute(update(Consent).where(Consent.id == consent_id).values(revoked_at=now))
