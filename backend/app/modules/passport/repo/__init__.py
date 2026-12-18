from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.passport.models import PassportEvent, PassportVerification


async def head(session: AsyncSession, subject_type: str, subject_id: UUID) -> PassportEvent | None:
    return (
        await session.execute(
            select(PassportEvent)
            .where(
                PassportEvent.subject_type == subject_type,
                PassportEvent.subject_id == subject_id,
            )
            .order_by(PassportEvent.seq.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def chain(session: AsyncSession, subject_type: str, subject_id: UUID) -> list[PassportEvent]:
    rows = await session.execute(
        select(PassportEvent)
        .where(PassportEvent.subject_type == subject_type, PassportEvent.subject_id == subject_id)
        .order_by(PassportEvent.seq)
    )
    return list(rows.scalars())


async def latest_verification(session: AsyncSession) -> PassportVerification | None:
    return (
        await session.execute(
            select(PassportVerification).order_by(PassportVerification.id.desc()).limit(1)
        )
    ).scalar_one_or_none()
