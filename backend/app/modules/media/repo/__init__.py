from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.media.models import MediaAsset


async def add(session: AsyncSession, asset: MediaAsset) -> MediaAsset:
    session.add(asset)
    await session.flush()
    return asset


async def get(session: AsyncSession, asset_id: UUID, *, lock: bool = False) -> MediaAsset | None:
    stmt = select(MediaAsset).where(MediaAsset.id == asset_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def get_many(session: AsyncSession, ids: list[UUID]) -> list[MediaAsset]:
    if not ids:
        return []
    return list((await session.execute(select(MediaAsset).where(MediaAsset.id.in_(ids)))).scalars())


async def count_pending(
    session: AsyncSession, *, user_id: UUID | None, guest_ref: str | None, now: datetime
) -> int:
    stmt = (
        select(func.count())
        .select_from(MediaAsset)
        .where(
            MediaAsset.owner_user_id == user_id
            if user_id is not None
            else MediaAsset.guest_ref == guest_ref,
            MediaAsset.status == "pending",
            MediaAsset.expires_at > now,
        )
    )
    return int((await session.execute(stmt)).scalar_one())


async def expired(session: AsyncSession, *, cutoff: datetime, limit: int = 500) -> list[MediaAsset]:
    rows = await session.execute(
        select(MediaAsset)
        .where(MediaAsset.status.in_(("pending", "rejected")), MediaAsset.expires_at < cutoff)
        .limit(limit)
    )
    return list(rows.scalars())


async def delete_ids(session: AsyncSession, ids: list[UUID]) -> None:
    if ids:
        await session.execute(delete(MediaAsset).where(MediaAsset.id.in_(ids)))
