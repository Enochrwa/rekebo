"""Category tree + validation helpers."""

from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.catalog import repo
from app.modules.catalog.models import Category


def category_name(cat: Category, lang: str) -> str:
    names = cat.names or {}
    return names.get(lang) or names.get("en") or names.get("fr") or cat.slug


@dataclass
class CategoryNode:
    id: UUID
    slug: str
    kind: str
    name: str
    children: list["CategoryNode"] = field(default_factory=list)


async def tree(session: AsyncSession, *, lang: str) -> list[CategoryNode]:
    nodes = {
        c.id: CategoryNode(c.id, c.slug, c.kind, category_name(c, lang))
        for c in await repo.all_active(session)
    }
    roots: list[CategoryNode] = []
    for c in await repo.all_active(session):
        node = nodes[c.id]
        if c.parent_id and c.parent_id in nodes:
            nodes[c.parent_id].children.append(node)
        else:
            roots.append(node)
    return roots


async def require_active(session: AsyncSession, ids: list[UUID]) -> list[Category]:
    cats = await repo.get_many(session, ids)
    by_id = {c.id: c for c in cats}
    for cid in ids:
        c = by_id.get(cid)
        if c is None or not c.is_active:
            raise AppError(
                "category.invalid",
                status=422,
                title="Unknown category",
                extra={"category_id": str(cid)},
            )
    return cats


async def with_ancestors(session: AsyncSession, ids: list[UUID]) -> list[UUID]:
    """`ids` plus every parent up the tree, so filtering by a group finds its children."""
    by_id = {c.id: c for c in await repo.all_active(session)}
    out: dict[UUID, None] = {}
    for cid in ids:
        cur = by_id.get(cid)
        while cur is not None and cur.id not in out:
            out[cur.id] = None
            cur = by_id.get(cur.parent_id) if cur.parent_id else None
    return list(out)


async def with_descendants(session: AsyncSession, category_id: UUID) -> list[UUID]:
    cats = await repo.all_active(session)
    out = {category_id}
    grew = True
    while grew:
        grew = False
        for c in cats:
            if c.parent_id in out and c.id not in out:
                out.add(c.id)
                grew = True
    return list(out)


async def device_categories(session: AsyncSession) -> list[Category]:
    """Every active kind of device, for matching what a spreadsheet calls them."""
    return [c for c in await repo.all_active(session) if c.kind == "device"]


async def get_categories(session: AsyncSession, ids: list[UUID]) -> list[Category]:
    return await repo.get_many(session, ids)


__all__ = [
    "CategoryNode",
    "category_name",
    "get_categories",
    "require_active",
    "tree",
    "with_ancestors",
    "with_descendants",
]
