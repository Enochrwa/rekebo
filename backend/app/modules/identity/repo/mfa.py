from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models import AuthSession, MfaFactor, MfaRecoveryCode


async def factor_of(
    session: AsyncSession, user_id: UUID, *, lock: bool = False
) -> MfaFactor | None:
    stmt = select(MfaFactor).where(MfaFactor.user_id == user_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def add_factor(session: AsyncSession, row: MfaFactor) -> MfaFactor:
    session.add(row)
    await session.flush()
    return row


async def delete_factor(session: AsyncSession, user_id: UUID) -> None:
    await session.execute(delete(MfaFactor).where(MfaFactor.user_id == user_id))
    await session.execute(delete(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user_id))


async def replace_recovery_codes(session: AsyncSession, user_id: UUID, hashes: list[bytes]) -> None:
    await session.execute(delete(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user_id))
    for h in hashes:
        session.add(MfaRecoveryCode(user_id=user_id, code_hash=h))
    await session.flush()


async def use_recovery_code(
    session: AsyncSession, user_id: UUID, code_hash: bytes, *, now: datetime
) -> bool:
    """Atomically burns the code; False when it does not exist or was already used."""
    result = await session.execute(
        update(MfaRecoveryCode)
        .where(
            MfaRecoveryCode.user_id == user_id,
            MfaRecoveryCode.code_hash == code_hash,
            MfaRecoveryCode.used_at.is_(None),
        )
        .values(used_at=now)
    )
    return (result.rowcount or 0) == 1  # type: ignore[attr-defined]


async def recovery_codes_left(session: AsyncSession, user_id: UUID) -> int:
    return int(
        (
            await session.execute(
                select(func.count())
                .select_from(MfaRecoveryCode)
                .where(MfaRecoveryCode.user_id == user_id, MfaRecoveryCode.used_at.is_(None))
            )
        ).scalar_one()
    )


async def stamp_family(
    session: AsyncSession, *, user_id: UUID, family_id: UUID, now: datetime
) -> None:
    """The device proved its second factor: every row of the family carries the stamp."""
    await session.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.family_id == family_id)
        .values(mfa_verified_at=now)
    )


async def clear_stamps(session: AsyncSession, user_id: UUID) -> None:
    await session.execute(
        update(AuthSession).where(AuthSession.user_id == user_id).values(mfa_verified_at=None)
    )
