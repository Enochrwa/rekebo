from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.models import CatalogItem, CatalogItemPhoto, ListingTemplate


async def get_item(
    session: AsyncSession, item_id: UUID, *, lock: bool = False
) -> CatalogItem | None:
    stmt = select(CatalogItem).where(CatalogItem.id == item_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def list_items(
    session: AsyncSession,
    *,
    business_id: UUID,
    statuses: list[str],
    item_type: str | None,
    category_id: UUID | None,
    q: str | None,
    before_id: UUID | None,
    limit: int,
) -> list[CatalogItem]:
    stmt = select(CatalogItem).where(
        CatalogItem.business_id == business_id, CatalogItem.status.in_(statuses)
    )
    if item_type:
        stmt = stmt.where(CatalogItem.type == item_type)
    if category_id:
        stmt = stmt.where(CatalogItem.category_id == category_id)
    if q:
        stmt = stmt.where(CatalogItem.title.ilike(f"%{q.replace('%', '').replace('_', '')}%"))
    if before_id:
        stmt = stmt.where(CatalogItem.id < before_id)
    return list(
        (await session.execute(stmt.order_by(CatalogItem.id.desc()).limit(limit + 1))).scalars()
    )


async def count_live(session: AsyncSession, business_id: UUID) -> int:
    """Items that count against the plan: everything not archived."""
    stmt = (
        select(func.count())
        .select_from(CatalogItem)
        .where(CatalogItem.business_id == business_id, CatalogItem.status != "archived")
    )
    return int((await session.execute(stmt)).scalar_one())


async def all_for_business(session: AsyncSession, business_id: UUID) -> list[CatalogItem]:
    rows = await session.execute(select(CatalogItem).where(CatalogItem.business_id == business_id))
    return list(rows.scalars())


async def photos_of(session: AsyncSession, item_ids: list[UUID]) -> dict[UUID, list[UUID]]:
    if not item_ids:
        return {}
    rows = await session.execute(
        select(CatalogItemPhoto.item_id, CatalogItemPhoto.media_id)
        .where(CatalogItemPhoto.item_id.in_(item_ids))
        .order_by(CatalogItemPhoto.item_id, CatalogItemPhoto.position)
    )
    out: dict[UUID, list[UUID]] = {}
    for item_id, media_id in rows.all():
        out.setdefault(item_id, []).append(media_id)
    return out


async def replace_photos(
    session: AsyncSession, *, business_id: UUID, item_id: UUID, media_ids: list[UUID]
) -> None:
    await session.execute(delete(CatalogItemPhoto).where(CatalogItemPhoto.item_id == item_id))
    session.add_all(
        [
            CatalogItemPhoto(business_id=business_id, item_id=item_id, media_id=m, position=i)
            for i, m in enumerate(dict.fromkeys(media_ids))
        ]
    )
    await session.flush()


async def confirm_all(session: AsyncSession, business_id: UUID, now: datetime) -> int:
    done = await session.execute(
        update(CatalogItem)
        .where(CatalogItem.business_id == business_id, CatalogItem.status == "active")
        .values(last_confirmed_at=now)
    )
    return int(done.rowcount or 0)  # type: ignore[attr-defined]


async def templates(
    session: AsyncSession, *, category_ids: list[UUID] | None
) -> list[ListingTemplate]:
    stmt = select(ListingTemplate).where(ListingTemplate.is_active.is_(True))
    if category_ids:
        stmt = stmt.where(ListingTemplate.category_id.in_(category_ids))
    return list(
        (
            await session.execute(stmt.order_by(ListingTemplate.sort_order, ListingTemplate.slug))
        ).scalars()
    )


async def get_template(session: AsyncSession, template_id: UUID) -> ListingTemplate | None:
    return await session.get(ListingTemplate, template_id)
