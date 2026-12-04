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


__all__ = ["area_name", "get_area", "list_areas"]
