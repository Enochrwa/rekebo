from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.db.session import DbSession
from app.modules.geo import service
from app.modules.geo.schemas import AdminAreaOut

router = APIRouter(prefix="/admin-areas", tags=["geo"])


@router.get("", response_model=list[AdminAreaOut], summary="Administrative areas (public)")
async def list_admin_areas(
    session: DbSession,
    level: Annotated[str | None, Query(pattern="^(province|district|sector|cell|village)$")] = None,
    parent_id: UUID | None = None,
    lang: Annotated[str, Query(pattern="^(rw|en|fr)$")] = "rw",
) -> list[AdminAreaOut]:
    areas = await service.list_areas(session, level=level, parent_id=parent_id)
    return [
        AdminAreaOut(
            id=a.id,
            code=a.code,
            level=a.level,
            parent_id=a.parent_id,
            name=service.area_name(a, lang),
        )
        for a in areas
    ]
