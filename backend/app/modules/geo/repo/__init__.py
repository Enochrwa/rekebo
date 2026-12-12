from uuid import UUID

from geoalchemy2 import Geometry
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.geo.models import AdminArea


async def list_areas(
    session: AsyncSession, *, country_code: str, level: str | None, parent_id: UUID | None
) -> list[AdminArea]:
    stmt = select(AdminArea).where(AdminArea.country_code == country_code)
    if level:
        stmt = stmt.where(AdminArea.level == level)
    if parent_id:
        stmt = stmt.where(AdminArea.parent_id == parent_id)
    return list((await session.execute(stmt.order_by(AdminArea.name_en))).scalars())


async def get(session: AsyncSession, area_id: UUID) -> AdminArea | None:
    return await session.get(AdminArea, area_id)


async def locate(session: AsyncSession, *, lat: float, lng: float, level: str) -> AdminArea | None:
    """The area of `level` whose boundary polygon contains the point (None if no polygons are
    loaded or the point is outside every polygon)."""
    point = func.ST_SetSRID(func.ST_MakePoint(lng, lat), 4326)
    stmt = (
        select(AdminArea)
        .where(
            AdminArea.level == level,
            AdminArea.geom.is_not(None),
            func.ST_Contains(AdminArea.geom, point),
        )
        .limit(1)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def centroid(session: AsyncSession, area_id: UUID) -> tuple[float, float] | None:
    row = (
        await session.execute(
            select(
                func.ST_Y(func.cast(AdminArea.centroid, Geometry())),
                func.ST_X(func.cast(AdminArea.centroid, Geometry())),
            ).where(AdminArea.id == area_id, AdminArea.centroid.is_not(None))
        )
    ).first()
    return (float(row[0]), float(row[1])) if row else None
