"""Catalogue items (S3-01): create / edit / confirm / archive, plan limits, search indexing.

Callers pass a `ShopRef` (plain data) instead of a Business, so this module never imports
`businesses` — the dependency between the two modules points one way (businesses → catalog)."""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, cast
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFound
from app.db.uuid7 import uuid7
from app.modules.billing import service as billing
from app.modules.catalog import repo as category_repo
from app.modules.catalog.models import CatalogItem
from app.modules.catalog.repo import items as repo
from app.modules.catalog.schemas import (
    FromTemplateIn,
    ItemIn,
    ItemPatch,
)
from app.modules.catalog.service import categories
from app.modules.media import service as media
from app.modules.search import service as search

MAX_ITEM_PHOTOS = 5
FRESH_AFTER = timedelta(days=7)
STALE_AFTER = timedelta(days=30)
_PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")


@dataclass(frozen=True)
class ShopRef:
    business_id: UUID
    name: str
    lang: str
    plan_id: UUID


def freshness(confirmed_at: datetime, now: datetime) -> str:
    age = now - confirmed_at
    return "fresh" if age <= FRESH_AFTER else "ok" if age <= STALE_AFTER else "stale"


def _problems(*pairs: tuple[str, str]) -> AppError:
    return AppError(
        "validation.failed",
        status=422,
        title="Validation failed",
        extra={"errors": [{"field": f, "code": c} for f, c in pairs]},
    )


def _check_price(price_min: int | None, price_max: int | None) -> None:
    if price_max is not None and price_min is None:
        raise _problems(("price_min", "price.min_required"))
    if price_min is not None and price_max is not None and price_max < price_min:
        raise _problems(("price_max", "price.max_below_min"))


def _check_type_rules(item_type: str, grade: str | None, stock: int | None) -> None:
    """A service has no condition grade and no stock count; goods may have both."""
    if item_type == "service":
        if grade is not None:
            raise _problems(("grade", "item.grade_not_for_service"))
        if stock is not None:
            raise _problems(("stock", "item.stock_not_for_service"))


def _check_attributes(attrs: dict[str, str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in attrs.items():
        if not re.fullmatch(r"[a-z_]{1,30}", k) or len(v) > 60:
            raise _problems(("attributes", "item.attributes_invalid"))
        out[k] = " ".join(v.split())
    return out


async def _validate_photos(
    session: AsyncSession, *, user_id: UUID, media_ids: list[UUID], keep: set[UUID] | None = None
) -> None:
    fresh = [m for m in media_ids if not keep or m not in keep]
    if fresh:
        await media.ready_owned_assets(session, ids=fresh, user_id=user_id, purposes={"item_photo"})


async def _require_room(session: AsyncSession, shop: ShopRef) -> None:
    await billing.require_below(
        session,
        plan_id=shop.plan_id,
        capability="catalog.items_max",
        current=await repo.count_live(session, shop.business_id),
    )


async def _doc_text(session: AsyncSession, item: CatalogItem, shop_name: str) -> list[str | None]:
    cats = await categories.get_categories(session, [item.category_id])
    names = [n for c in cats for n in c.names.values()]
    attrs = list(item.attributes.values())
    return [item.description, shop_name, *names, *attrs, item.grade, item.type]


async def index_item(session: AsyncSession, item: CatalogItem, shop_name: str) -> None:
    """Keep the search index in step with the item, in the caller's transaction."""
    if item.status != "active":
        await search.remove_item(session, item.id)
        return
    await search.upsert_item(
        session,
        search.ItemDoc(
            business_id=item.business_id,
            item_id=item.id,
            title=item.title,
            text_parts=await _doc_text(session, item, shop_name),
            category_ids=await categories.with_ancestors(session, [item.category_id]),
            item_type=item.type,
            price_min=item.price_min,
            price_max=item.price_max,
            confirmed_at=item.last_confirmed_at,
        ),
    )


async def reindex_business_items(
    session: AsyncSession, *, business_id: UUID, shop_name: str
) -> int:
    items = await repo.all_for_business(session, business_id)
    for it in items:
        await index_item(session, it, shop_name)
    return len(items)


async def create_item(
    session: AsyncSession, *, shop: ShopRef, user_id: UUID, data: ItemIn, now: datetime
) -> CatalogItem:
    await categories.require_active(session, [data.category_id])
    _check_price(data.price_min, data.price_max)
    _check_type_rules(data.type, data.grade, data.stock)
    await _require_room(session, shop)
    await _validate_photos(session, user_id=user_id, media_ids=data.photo_media_ids)
    item = CatalogItem(
        id=uuid7(),
        business_id=shop.business_id,
        type=data.type,
        category_id=data.category_id,
        title=data.title,
        description=data.description or None,
        lang=data.lang or shop.lang,
        price_min=data.price_min,
        price_max=data.price_max,
        grade=data.grade,
        stock=data.stock,
        status=data.status,
        last_confirmed_at=now,
        attributes=_check_attributes(data.attributes),
        created_by_user_id=user_id,
    )
    session.add(item)
    await session.flush()
    await repo.replace_photos(
        session, business_id=shop.business_id, item_id=item.id, media_ids=data.photo_media_ids
    )
    await index_item(session, item, shop.name)
    return item


def _render(pattern: str, answers: dict[str, str]) -> str:
    """Fill `{key}` placeholders; unanswered optional ones vanish and spaces are tidied."""
    text = _PLACEHOLDER.sub(lambda m: answers.get(m.group(1), "").strip(), pattern)
    text = re.sub(r"\(\s*[^)\w]*\)", "", text)  # "()" / "( inch)" left behind by a blank answer
    return " ".join(text.split()).strip(" -—")


def template_text(mapping: dict[str, str], lang: str) -> str:
    return (
        mapping.get(lang)
        or mapping.get("en")
        or mapping.get("fr")
        or next(iter(mapping.values()), "")
    )


async def create_from_template(
    session: AsyncSession, *, shop: ShopRef, user_id: UUID, data: FromTemplateIn, now: datetime
) -> CatalogItem:
    """'Photo to listing' without AI: the template supplies category, type, title and description;
    the shop supplies two or three answers, a photo and a price."""
    tpl = await repo.get_template(session, data.template_id)
    if tpl is None or not tpl.is_active:
        raise NotFound("template.not_found")
    lang = data.lang or shop.lang
    answers: dict[str, str] = {}
    problems: list[tuple[str, str]] = []
    for f in tpl.fields:
        key = str(f["key"])
        value = " ".join(data.answers.get(key, "").split())
        if not value:
            if f.get("required"):
                problems.append((f"answers.{key}", "field.required"))
            continue
        options = f.get("options")
        if f.get("kind") == "select" and isinstance(options, list) and value not in options:
            problems.append((f"answers.{key}", "field.invalid_option"))
            continue
        if len(value) > 60:
            problems.append((f"answers.{key}", "field.too_long"))
            continue
        answers[key] = value
    unknown = set(data.answers) - {str(f["key"]) for f in tpl.fields}
    problems.extend((f"answers.{k}", "field.unknown") for k in sorted(unknown))
    if problems:
        raise _problems(*problems)

    grade = answers.pop("grade", None) or tpl.grade
    title = _render(template_text(tpl.titles, lang), answers)[:120]
    if len(title) < 3:
        raise _problems(("answers", "template.title_too_short"))
    body = ItemIn(
        type=tpl.type,
        category_id=tpl.category_id,
        title=title,
        description=template_text(tpl.descriptions, lang) or None,
        lang=lang,
        price_min=data.price_min,
        price_max=data.price_max,
        grade=grade,
        stock=data.stock,
        status=data.status,
        photo_media_ids=data.photo_media_ids,
        attributes=answers,
    )
    item = await create_item(session, shop=shop, user_id=user_id, data=body, now=now)
    item.template_id = tpl.id
    await session.flush()
    return item


async def get_item(session: AsyncSession, *, business_id: UUID, item_id: UUID) -> CatalogItem:
    item = await repo.get_item(session, item_id)
    if item is None or item.business_id != business_id:
        raise NotFound("item.not_found")
    return item


async def get_item_public(session: AsyncSession, item_id: UUID) -> CatalogItem | None:
    """RLS limits anonymous readers to items of active shops; we also require status=active."""
    item = await repo.get_item(session, item_id)
    return item if item is not None and item.status == "active" else None


async def update_item(
    session: AsyncSession,
    *,
    shop: ShopRef,
    user_id: UUID,
    item_id: UUID,
    data: ItemPatch,
    now: datetime,
) -> CatalogItem:
    item = await get_item(session, business_id=shop.business_id, item_id=item_id)
    sent = data.model_fields_set
    if item.status == "archived":
        raise AppError("item.archived", status=409, title="Archived items cannot be edited")
    if "category_id" in sent and data.category_id is not None:
        await categories.require_active(session, [data.category_id])
        item.category_id = data.category_id
    if "title" in sent and data.title:
        item.title = data.title
    if "description" in sent:
        item.description = (data.description or "").strip() or None
    if "lang" in sent and data.lang:
        item.lang = data.lang
    price_changed = "price_min" in sent or "price_max" in sent
    if price_changed:
        new_min = data.price_min if "price_min" in sent else item.price_min
        new_max = data.price_max if "price_max" in sent else item.price_max
        _check_price(new_min, new_max)
        item.price_min, item.price_max = new_min, new_max
    if "grade" in sent:
        item.grade = data.grade
    if "stock" in sent:
        item.stock = data.stock
    if "attributes" in sent and data.attributes is not None:
        item.attributes = _check_attributes(data.attributes)
    _check_type_rules(item.type, item.grade, item.stock)
    if "status" in sent and data.status:
        if item.status != "active" and data.status == "active":
            await _require_room(session, shop)  # drafts count too, so this is a no-op swap
        item.status = data.status
    if price_changed:  # a price you just typed is a price you just confirmed
        item.last_confirmed_at = now
    await session.flush()
    await index_item(session, item, shop.name)
    return item


async def set_photos(
    session: AsyncSession, *, shop: ShopRef, user_id: UUID, item_id: UUID, media_ids: list[UUID]
) -> CatalogItem:
    item = await get_item(session, business_id=shop.business_id, item_id=item_id)
    existing = set((await repo.photos_of(session, [item.id])).get(item.id, []))
    await _validate_photos(session, user_id=user_id, media_ids=media_ids, keep=existing)
    await repo.replace_photos(
        session, business_id=shop.business_id, item_id=item.id, media_ids=media_ids
    )
    return item


async def confirm_item(
    session: AsyncSession, *, shop: ShopRef, item_id: UUID, now: datetime
) -> CatalogItem:
    """'Still correct' — one tap that refreshes the freshness label without retyping anything."""
    item = await get_item(session, business_id=shop.business_id, item_id=item_id)
    if item.status == "archived":
        raise AppError("item.archived", status=409, title="Archived items cannot be edited")
    item.last_confirmed_at = now
    await session.flush()
    await index_item(session, item, shop.name)
    return item


async def confirm_all(session: AsyncSession, *, shop: ShopRef, now: datetime) -> int:
    n = await repo.confirm_all(session, shop.business_id, now)
    await reindex_business_items(session, business_id=shop.business_id, shop_name=shop.name)
    return n


async def set_stock(
    session: AsyncSession, *, shop: ShopRef, item_id: UUID, stock: int | None
) -> CatalogItem:
    item = await get_item(session, business_id=shop.business_id, item_id=item_id)
    if item.type == "service":
        raise _problems(("stock", "item.stock_not_for_service"))
    item.stock = stock
    await session.flush()
    return item


async def archive_item(session: AsyncSession, *, shop: ShopRef, item_id: UUID) -> None:
    """Items are archived, never deleted: later quotes and tickets may point at them."""
    item = await get_item(session, business_id=shop.business_id, item_id=item_id)
    item.status = "archived"
    await session.flush()
    await search.remove_item(session, item.id)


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
) -> tuple[list[CatalogItem], bool]:
    rows = await repo.list_items(
        session,
        business_id=business_id,
        statuses=statuses,
        item_type=item_type,
        category_id=category_id,
        q=q,
        before_id=before_id,
        limit=limit,
    )
    return rows[:limit], len(rows) > limit


async def photos_by_item(session: AsyncSession, item_ids: list[UUID]) -> dict[UUID, list[UUID]]:
    return await repo.photos_of(session, item_ids)


async def build_views(
    session: AsyncSession,
    media_ctx: Any,
    items: list[CatalogItem],
    *,
    lang: str,
    now: datetime,
    public: bool = False,
) -> list[dict[str, Any]]:
    """Read models. `public=True` hides the exact stock count and the member-only fields."""
    photo_ids = await repo.photos_of(session, [i.id for i in items])
    assets = await media.public_assets(session, [m for ms in photo_ids.values() for m in ms])
    cats = {
        c.id: c
        for c in await categories.get_categories(session, list({i.category_id for i in items}))
    }
    out: list[dict[str, Any]] = []
    for i in items:
        cat = cats[i.category_id]
        photos = [
            {"id": a.id, "variants": media.public_variants(media_ctx, a)}
            for m in photo_ids.get(i.id, [])
            if (a := assets.get(m))
        ]
        view: dict[str, Any] = {
            "id": i.id,
            "type": i.type,
            "category": {
                "id": cat.id,
                "slug": cat.slug,
                "name": categories.category_name(cat, lang),
            },
            "title": i.title,
            "description": i.description,
            "lang": i.lang,
            "price_min": i.price_min,
            "price_max": i.price_max,
            "currency": i.currency,
            "grade": i.grade,
            "last_confirmed_at": i.last_confirmed_at,
            "freshness": freshness(i.last_confirmed_at, now),
            "photos": photos,
        }
        if public:
            view["in_stock"] = None if i.stock is None else i.stock > 0
        else:
            view.update(
                business_id=i.business_id,
                stock=i.stock,
                status=i.status,
                attributes=i.attributes,
                template_id=i.template_id,
                created_at=i.created_at,
                updated_at=i.updated_at,
            )
        out.append(view)
    return out


async def template_views(
    session: AsyncSession, *, category_id: UUID | None, lang: str
) -> list[dict[str, Any]]:
    ids = None
    if category_id:
        ids = await categories.with_descendants(session, category_id)
    rows = await repo.templates(session, category_ids=ids)
    cats = {
        c.id: c
        for c in await categories.get_categories(session, list({t.category_id for t in rows}))
    }
    out = []
    for t in rows:
        c = cats[t.category_id]
        out.append(
            {
                "id": t.id,
                "slug": t.slug,
                "category": {"id": c.id, "slug": c.slug, "name": categories.category_name(c, lang)},
                "type": t.type,
                "grade": t.grade,
                "title_pattern": template_text(t.titles, lang),
                "fields": [
                    {
                        "key": f["key"],
                        "kind": f["kind"],
                        "required": bool(f.get("required")),
                        "label": template_text(cast("dict[str, str]", f.get("label", {})), lang)
                        or str(f["key"]),
                        "options": f.get("options", []),
                    }
                    for f in t.fields
                ],
            }
        )
    return out


_ = category_repo  # imported for the models layer boundary check
