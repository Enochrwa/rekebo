"""Geo facade: admin-area lookups. Names fall back requested lang → en → fr."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.geo import repo
from app.modules.geo.models import AdminArea

LANGS = ("rw", "en", "fr")


def area_name(area: AdminArea, lang: str) -> str:
    return {"rw": area.name_rw, "en": area.name_en, "fr": area.name_fr}.get(lang) or area.name_en


async def list_areas(
    session: AsyncSession,
    *,
    country_code: str = "RW",
    level: str | None = None,
    parent_id: UUID | None = None,
) -> list[AdminArea]:
    return await repo.list_areas(
        session, country_code=country_code, level=level, parent_id=parent_id
    )


async def get_area(session: AsyncSession, area_id: UUID) -> AdminArea | None:
    return await repo.get(session, area_id)


async def locate_sector(session: AsyncSession, *, lat: float, lng: float) -> AdminArea | None:
    return await repo.locate(session, lat=lat, lng=lng, level="sector")


async def district_id_of(session: AsyncSession, area_id: UUID) -> UUID | None:
    """The district an area belongs to (itself if it is one); search filters by district."""
    area = await repo.get(session, area_id)
    if area is None:
        return None
    if area.level == "district":
        return area.id
    cur = area
    while cur.parent_id and cur.level != "district":
        parent = await repo.get(session, cur.parent_id)
        if parent is None:
            return None
        cur = parent
    return cur.id if cur.level == "district" else None


async def area_point(session: AsyncSession, area_id: UUID) -> tuple[float, float] | None:
    """(lat, lng) of an area's centroid when one is loaded (NISR import), else None."""
    return await repo.centroid(session, area_id)


async def area_ids_within(session: AsyncSession, area_id: UUID) -> list[UUID]:
    """The area and everything below it (district → sectors → cells → villages)."""
    out = [area_id]
    frontier = [area_id]
    while frontier:
        next_level: list[UUID] = []
        for parent_id in frontier:
            next_level.extend(
                a.id
                for a in await repo.list_areas(
                    session, country_code="RW", level=None, parent_id=parent_id
                )
            )
        out.extend(next_level)
        frontier = next_level
    return out


from app.modules.geo.service.importer import EXPECTED, Report, import_level  # noqa: E402

__all__ = [
    "EXPECTED",
    "Report",
    "area_ids_within",
    "area_name",
    "area_point",
    "district_id_of",
    "get_area",
    "import_level",
    "list_areas",
    "locate_sector",
]
