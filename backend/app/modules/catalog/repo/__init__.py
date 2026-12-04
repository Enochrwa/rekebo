from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.models import Category


async def all_active(session: AsyncSession) -> list[Category]:
    rows = await session.execute(
        select(Category)
        .where(Category.is_active.is_(True))
        .order_by(Category.sort_order, Category.slug)
    )
    return list(rows.scalars())


async def get_many(session: AsyncSession, ids: list[UUID]) -> list[Category]:
    if not ids:
        return []
    return list((await session.execute(select(Category).where(Category.id.in_(ids)))).scalars())
