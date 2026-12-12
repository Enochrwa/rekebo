"""SQL for the search index. Raw SQL on purpose: the ranking maths (trigram similarity, geography
distance, keyset pagination) reads better and is easier to EXPLAIN than ORM expressions."""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.uuid7 import uuid7
from app.modules.search.models import SearchDocument, SearchSynonym


@dataclass(frozen=True)
class ShopRow:
    business_id: UUID
    title: str
    search_text: str
    category_ids: list[UUID]
    district_id: UUID | None
    lat: float | None
    lng: float | None
    location_is_pin: bool
    tier_rank: int
    boosted: bool


@dataclass(frozen=True)
class ItemRow:
    business_id: UUID
    item_id: UUID
    title: str
    search_text: str
    category_ids: list[UUID]
    item_type: str
    price_min: int | None
    price_max: int | None
    confirmed_at: datetime


async def upsert_shop(session: AsyncSession, row: ShopRow) -> None:
    point = (
        func.ST_SetSRID(func.ST_MakePoint(row.lng, row.lat), 4326).cast(
            SearchDocument.location.type
        )
        if row.lat is not None and row.lng is not None
        else None
    )
    values: dict[str, Any] = {
        "id": uuid7(),
        "doc_type": "shop",
        "business_id": row.business_id,
        "item_id": None,
        "title": row.title[:120],
        "search_text": func.rk_unaccent(row.search_text),
        "category_ids": row.category_ids,
        "district_id": row.district_id,
        "location": point,
        "location_is_pin": row.location_is_pin,
        "tier_rank": row.tier_rank,
        "boosted": row.boosted,
        "updated_at": func.now(),
    }
    stmt = insert(SearchDocument).values(**values)
    update = {k: stmt.excluded[k] for k in values if k not in ("id", "business_id", "doc_type")}
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=[SearchDocument.business_id],
            index_where=text("doc_type = 'shop'"),
            set_=update,
        )
    )


async def upsert_item(session: AsyncSession, row: ItemRow) -> None:
    values: dict[str, Any] = {
        "id": uuid7(),
        "doc_type": "item",
        "business_id": row.business_id,
        "item_id": row.item_id,
        "title": row.title[:120],
        "search_text": func.rk_unaccent(row.search_text),
        "category_ids": row.category_ids,
        "item_type": row.item_type,
        "price_min": row.price_min,
        "price_max": row.price_max,
        "confirmed_at": row.confirmed_at,
        "updated_at": func.now(),
    }
    stmt = insert(SearchDocument).values(**values)
    update = {k: stmt.excluded[k] for k in values if k not in ("id", "item_id", "doc_type")}
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=[SearchDocument.item_id],
            index_where=text("doc_type = 'item'"),
            set_=update,
        )
    )


async def delete_shop_docs(session: AsyncSession, business_id: UUID) -> None:
    await session.execute(
        delete(SearchDocument).where(
            SearchDocument.business_id == business_id, SearchDocument.doc_type == "shop"
        )
    )


async def delete_item_doc(session: AsyncSession, item_id: UUID) -> None:
    await session.execute(delete(SearchDocument).where(SearchDocument.item_id == item_id))


async def delete_business(session: AsyncSession, business_id: UUID) -> None:
    await session.execute(delete(SearchDocument).where(SearchDocument.business_id == business_id))


async def synonym_groups(session: AsyncSession, tokens: list[str]) -> list[list[str]]:
    """Every active group containing any of `tokens` (GIN `&&` lookup)."""
    if not tokens:
        return []
    rows = await session.execute(
        select(SearchSynonym.terms).where(
            SearchSynonym.is_active.is_(True), SearchSynonym.terms.overlap(tokens)
        )
    )
    return [list(r) for r in rows.scalars()]


@dataclass
class Params:
    """Everything the SQL needs. `groups` is one list of (variant, weight) per query word."""

    groups: list[list[tuple[str, float]]] = field(default_factory=list)
    lat: float | None = None
    lng: float | None = None
    radius_m: int | None = None
    district_id: UUID | None = None
    category_ids: list[UUID] | None = None
    min_tier_rank: int = 0
    item_type: str | None = None
    sort: str = "relevance"  # relevance | distance
    limit: int = 20
    cursor_key: Decimal | None = None
    cursor_id: UUID | None = None


# Ranking constants (documented in docs/architecture/search.md). Weights sum to 1 per mode.
W_TEXT_GEO, W_PROX_GEO, W_TIER_GEO = 0.50, 0.35, 0.15
W_TEXT, W_TIER = 0.85, 0.15
W_PROX_ONLY, W_TIER_ONLY = 0.75, 0.25
PROX_SCALE_M = 4000.0
BOOST_BONUS = 0.03  # capped so a paid boost can never outrank a clearly better match
TEXT_FLOOR = 0.30  # below this average word score a document is noise, not a match
TIER_VALUE = "(s.tier_rank::float / 3.0)"


def _text_exprs(p: Params, binds: dict[str, Any]) -> tuple[str, str]:
    """(match predicate, score expression) over the document column `d.search_text`."""
    if not p.groups:
        return "TRUE", "0.0"
    any_variant: list[str] = []
    group_scores: list[str] = []
    for gi, group in enumerate(p.groups):
        parts = []
        for vi, (variant, weight) in enumerate(group):
            key = f"v{gi}_{vi}"
            binds[key] = variant
            any_variant.append(f":{key} <% d.search_text")
            parts.append(f"{weight} * word_similarity(:{key}, d.search_text)")
        group_scores.append(f"greatest({', '.join(parts)})")
    score = f"(({' + '.join(group_scores)}) / {len(p.groups)}.0)"
    return "(" + " OR ".join(any_variant) + ")", score


def build_sql(p: Params) -> tuple[str, dict[str, Any]]:
    binds: dict[str, Any] = {"limit": p.limit + 1}
    match, text_score = _text_exprs(p, binds)
    has_geo = p.lat is not None and p.lng is not None
    if has_geo:
        binds.update(lat=p.lat, lng=p.lng)
        dist = "ST_Distance(s.location, ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography)"
        prox = f"CASE WHEN s.location IS NULL THEN 0.0 ELSE exp(-({dist}) / {PROX_SCALE_M}) END"
    else:
        dist, prox = "NULL::float", "0.0"

    if p.groups and has_geo:
        rank = f"({W_TEXT_GEO} * h.ts + {W_PROX_GEO} * {prox} + {W_TIER_GEO} * {TIER_VALUE})"
    elif p.groups:
        rank = f"({W_TEXT} * h.ts + {W_TIER} * {TIER_VALUE})"
    elif has_geo:
        rank = f"({W_PROX_ONLY} * {prox} + {W_TIER_ONLY} * {TIER_VALUE})"
    else:
        rank = f"({TIER_VALUE})"
    rank += " + CASE WHEN s.boosted THEN " + str(BOOST_BONUS) + " ELSE 0 END"

    where = ["TRUE"]
    if p.district_id:
        binds["district"] = p.district_id
        where.append("s.district_id = :district")
    if p.min_tier_rank:
        binds["min_tier"] = p.min_tier_rank
        where.append("s.tier_rank >= :min_tier")
    if p.radius_m and has_geo:
        binds["radius"] = p.radius_m
        where.append(
            "s.location IS NOT NULL AND ST_DWithin(s.location, "
            "ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography, :radius)"
        )
    if p.category_ids:
        binds["cats"] = p.category_ids
        where.append(
            "(s.category_ids && :cats OR EXISTS (SELECT 1 FROM search_documents ci "
            "WHERE ci.doc_type = 'item' AND ci.business_id = s.business_id "
            "AND ci.category_ids && :cats))"
        )
    if p.item_type:
        binds["itype"] = p.item_type
        where.append(
            "EXISTS (SELECT 1 FROM search_documents ti WHERE ti.doc_type = 'item' "
            "AND ti.business_id = s.business_id AND ti.item_type = :itype)"
        )
    if p.sort == "distance" and has_geo:
        key = f"coalesce(round(({dist})::numeric), 99999999)"
        order, cmp = "key ASC, business_id ASC", ">"
    else:
        key = f"round(({rank})::numeric, 6)"
        order, cmp = "key DESC, business_id DESC", "<"

    outer = []
    if p.groups:
        outer.append(f"ts >= {TEXT_FLOOR}")
    if p.cursor_key is not None and p.cursor_id is not None:
        binds.update(ckey=p.cursor_key, cid=p.cursor_id)
        outer.append(f"(key, business_id) {cmp} (:ckey, :cid)")

    # Only generated identifiers and numeric constants are interpolated; every value is a bind.
    sql = f"""
    WITH hits AS (
        SELECT d.business_id, max({text_score}) AS ts
        FROM search_documents d
        WHERE {match}
        GROUP BY d.business_id
    ), ranked AS (
        SELECT s.business_id, h.ts,
               {key} AS key,
               {dist} AS dist,
               s.location_is_pin AS is_pin,
               s.tier_rank
        FROM hits h
        JOIN search_documents s ON s.business_id = h.business_id AND s.doc_type = 'shop'
        WHERE {" AND ".join(where)}
    )
    SELECT business_id, ts, key, dist, is_pin, tier_rank
    FROM ranked
    {"WHERE " + " AND ".join(outer) if outer else ""}
    ORDER BY {order}
    LIMIT :limit
    """  # noqa: S608
    return sql, binds


@dataclass(frozen=True)
class HitRow:
    business_id: UUID
    text_score: float
    key: Decimal
    distance_m: float | None
    is_pin: bool
    tier_rank: int


async def search(session: AsyncSession, p: Params) -> list[HitRow]:
    sql, binds = build_sql(p)
    await session.execute(
        text("SELECT set_config('pg_trgm.word_similarity_threshold', '0.40', true)")
    )
    rows = (await session.execute(text(sql), binds)).all()
    return [
        HitRow(
            r.business_id,
            float(r.ts or 0),
            Decimal(r.key),
            r.dist,
            bool(r.is_pin),
            int(r.tier_rank),
        )
        for r in rows
    ]


@dataclass(frozen=True)
class ItemHit:
    business_id: UUID
    item_id: UUID
    title: str
    item_type: str
    price_min: int | None
    price_max: int | None
    confirmed_at: datetime
    score: float


async def matched_items(
    session: AsyncSession,
    business_ids: list[UUID],
    groups: list[list[tuple[str, float]]],
    *,
    per_shop: int = 3,
) -> list[ItemHit]:
    """Best items per shop for the result card: matching items when a query was typed, otherwise
    the most recently confirmed ones (so the card can show a price band)."""
    if not business_ids:
        return []
    binds: dict[str, Any] = {"ids": business_ids, "n": per_shop}
    p = Params(groups=groups)
    match, score = _text_exprs(p, binds)
    order = f"{score} DESC, d.confirmed_at DESC" if groups else "d.confirmed_at DESC"
    floor = f"AND {score} >= {TEXT_FLOOR}" if groups else ""
    # Same rule: interpolated parts are generated expressions, values are bound.
    sql = f"""
    SELECT * FROM (
        SELECT d.business_id, d.item_id, d.title, d.item_type, d.price_min, d.price_max,
               d.confirmed_at, {score} AS score,
               row_number() OVER (PARTITION BY d.business_id ORDER BY {order}) AS rn
        FROM search_documents d
        WHERE d.doc_type = 'item' AND d.business_id = ANY(:ids) AND {match} {floor}
    ) t WHERE rn <= :n ORDER BY business_id, rn
    """  # noqa: S608
    await session.execute(
        text("SELECT set_config('pg_trgm.word_similarity_threshold', '0.40', true)")
    )
    rows = (await session.execute(text(sql), binds)).all()
    return [
        ItemHit(
            r.business_id,
            r.item_id,
            r.title,
            r.item_type,
            r.price_min,
            r.price_max,
            r.confirmed_at,
            float(r.score or 0),
        )
        for r in rows
    ]


async def suggest_shops(
    session: AsyncSession, prefix: str, *, limit: int
) -> list[tuple[UUID, str]]:
    await session.execute(
        text("SELECT set_config('pg_trgm.word_similarity_threshold', '0.5', true)")
    )
    rows = await session.execute(
        text(
            "SELECT business_id, title FROM search_documents "
            "WHERE doc_type = 'shop' AND :p <% search_text "
            "ORDER BY word_similarity(:p, search_text) DESC, tier_rank DESC LIMIT :n"
        ),
        {"p": prefix, "n": limit},
    )
    return [(r.business_id, r.title) for r in rows]
