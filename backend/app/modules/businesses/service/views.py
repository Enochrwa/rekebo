"""Read models: assemble a business with its categories, hours, area and media URLs."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.modules.billing import service as billing
from app.modules.businesses import repo
from app.modules.businesses.models import Business
from app.modules.businesses.service.context import BusinessContext
from app.modules.businesses.service.manage import slug_change_allowed
from app.modules.catalog import service as catalog
from app.modules.geo import service as geo
from app.modules.media import service as media


def _media_ref(
    assets: dict[UUID, Any], ctx: BusinessContext, media_id: UUID | None
) -> dict[str, Any] | None:
    asset = assets.get(media_id) if media_id else None
    return {"id": asset.id, "variants": media.public_variants(ctx.media, asset)} if asset else None


async def build_view(
    session: AsyncSession,
    ctx: BusinessContext,
    biz: Business,
    *,
    lang: str,
    my_role: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    photos = await repo.photos_of(session, biz.id)
    media_ids = [
        m for m in (biz.logo_media_id, biz.cover_media_id, *[p.media_id for p in photos]) if m
    ]
    assets = await media.public_assets(session, media_ids)

    cats = await catalog.get_categories(session, await repo.category_ids_of(session, biz.id))
    area = await geo.get_area(session, biz.admin_area_id)
    parent = await geo.get_area(session, area.parent_id) if area and area.parent_id else None
    assert area is not None
    hours = await repo.hours_of(session, biz.id)
    return {
        # Indexing policy (S28-01): thin pages ask search engines to stay away.
        "indexable": biz.status == "active"
        and biz.verification_tier != "none"
        and biz.lat is not None
        and biz.lng is not None
        and bool(hours)
        and bool(photos or biz.cover_media_id),
        "id": biz.id,
        "slug": biz.slug,
        "public_code": biz.public_code,
        "name": biz.name,
        "description": biz.description,
        "lang": biz.lang,
        "area": {
            "id": area.id,
            "name": geo.area_name(area, lang),
            "level": area.level,
            "parent_name": geo.area_name(parent, lang) if parent else None,
        },
        "address_hint": biz.address_hint,
        "location": {"lat": biz.lat, "lng": biz.lng}
        if biz.lat is not None and biz.lng is not None
        else None,
        "timezone": biz.timezone,
        "contact_phone": biz.contact_phone,
        "whatsapp_phone": biz.whatsapp_phone,
        "verification_tier": biz.verification_tier,
        "status": biz.status,
        "premium_subdomain": await billing.can(
            session, plan_id=biz.plan_id, capability="shop.subdomain"
        ),
        "categories": [
            {"id": c.id, "slug": c.slug, "name": catalog.category_name(c, lang)}
            for c in sorted(cats, key=lambda c: c.slug)
        ],
        "hours": [
            {
                "weekday": h.weekday,
                "opens": h.opens.strftime("%H:%M"),
                "closes": h.closes.strftime("%H:%M"),
            }
            for h in hours
        ],
        "logo": _media_ref(assets, ctx, biz.logo_media_id),
        "cover": _media_ref(assets, ctx, biz.cover_media_id),
        "photos": [r for p in photos if (r := _media_ref(assets, ctx, p.media_id))],
        "my_role": my_role,
        "slug_change_allowed": bool(
            my_role == "owner" and slug_change_allowed(biz, now or utcnow())
        ),
    }


async def public_summaries(
    session: AsyncSession, ctx: BusinessContext, ids: list[UUID], *, lang: str
) -> dict[UUID, dict[str, Any]]:
    """Compact cards for search results: only ACTIVE shops, in a stable shape."""
    rows = {b.id: b for b in await repo.get_many(session, ids) if b.status == "active"}
    assets = await media.public_assets(
        session, [b.logo_media_id for b in rows.values() if b.logo_media_id]
    )
    out: dict[UUID, dict[str, Any]] = {}
    for bid, biz in rows.items():
        cats = await catalog.get_categories(session, (await repo.category_ids_of(session, bid))[:3])
        area = await geo.get_area(session, biz.admin_area_id)
        out[bid] = {
            "id": biz.id,
            "slug": biz.slug,
            "name": biz.name,
            "verification_tier": biz.verification_tier,
            "area_name": geo.area_name(area, lang) if area else None,
            "address_hint": biz.address_hint,
            "categories": [catalog.category_name(c, lang) for c in cats],
            "logo": _media_ref(assets, ctx, biz.logo_media_id),
            "location": {"lat": biz.lat, "lng": biz.lng}
            if biz.lat is not None and biz.lng is not None
            else None,
            "contact_phone": biz.contact_phone,
            "whatsapp_phone": biz.whatsapp_phone,
        }
    return out
