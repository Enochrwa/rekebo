from typing import Annotated

from fastapi import APIRouter, Query

from app.db.session import DbSession
from app.modules.catalog import service
from app.modules.catalog.schemas import CategoryOut

router = APIRouter(prefix="/categories", tags=["catalog"])


def _out(n: service.CategoryNode) -> CategoryOut:
    return CategoryOut(
        id=n.id, slug=n.slug, kind=n.kind, name=n.name, children=[_out(c) for c in n.children]
    )


@router.get("", response_model=list[CategoryOut], summary="Category tree (public)")
async def category_tree(
    session: DbSession, lang: Annotated[str, Query(pattern="^(rw|en|fr)$")] = "rw"
) -> list[CategoryOut]:
    return [_out(n) for n in await service.tree(session, lang=lang)]


def routers() -> list[APIRouter]:
    """Every router of this module, in registration order (items import lazily: they need
    the businesses facade, which itself imports catalog)."""
    from app.modules.catalog.api import items

    return [router, items.templates_router, items.router, items.public_router, items.agent_router]
