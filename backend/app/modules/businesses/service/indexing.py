"""Keep the search index in step with a shop (S3-02). Every write path that changes a searchable
fact (name, categories, location, area, tier, status) calls `reindex` in its own transaction, so
search can never show a shop that the database no longer shows."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.billing import service as billing
from app.modules.businesses import repo
from app.modules.businesses.models import Business
from app.modules.catalog import service as catalog
from app.modules.geo import service as geo
from app.modules.search import service as search


async def _area_names(session: AsyncSession, area_id: UUID) -> list[str | None]:
    names: list[str | None] = []
    cur = await geo.get_area(session, area_id)
    while cur is not None:
        names += [cur.name_rw, cur.name_en, cur.name_fr]
        cur = await geo.get_area(session, cur.parent_id) if cur.parent_id else None
    return names


async def reindex(session: AsyncSession, biz: Business) -> None:
    if biz.status != "active":
        await search.remove_shop(session, biz.id)
        return
    cat_ids = await repo.category_ids_of(session, biz.id)
    cats = await catalog.get_categories(session, cat_ids)
    lat, lng, is_pin = biz.lat, biz.lng, True
    if lat is None or lng is None:
        point = await geo.area_point(session, biz.admin_area_id)
        lat, lng = point if point else (None, None)
        is_pin = False
    await search.upsert_shop(
        session,
        search.ShopDoc(
            business_id=biz.id,
            name=biz.name,
            text_parts=[
                biz.description,
                biz.address_hint,
                *[n for c in cats for n in c.names.values()],
                *await _area_names(session, biz.admin_area_id),
            ],
            category_ids=await catalog.with_ancestors(session, cat_ids),
            district_id=await geo.district_id_of(session, biz.admin_area_id),
            lat=lat,
            lng=lng,
            location_is_pin=is_pin,
            tier=biz.verification_tier,
            boosted=await billing.can(
                session, plan_id=biz.plan_id, capability="search.priority_boost"
            ),
        ),
    )


async def reindex_all(session: AsyncSession) -> int:
    """Rebuild the whole index (used by `scripts/reindex_search.py` after a ranking change)."""
    n = 0
    for biz in await repo.all_businesses(session):
        await reindex(session, biz)
        await catalog.reindex_business_items(session, business_id=biz.id, shop_name=biz.name)
        n += 1
    return n
