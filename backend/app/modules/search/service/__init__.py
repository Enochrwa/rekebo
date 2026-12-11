"""Search public facade (SearchBackend, data-model §6).

Callers hand over PLAIN data (`ShopDoc`, `ItemDoc`); this module never imports businesses or
catalog, so the dependency points one way and a Meilisearch/Typesense backend can replace
`PgSearchBackend` at Stage 5 without touching a caller."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.search import repo
from app.modules.search.service.text import build_search_text, normalize, tokenize

TIER_RANK = {"none": 0, "basic": 1, "verified": 2, "trusted": 3}
SYNONYM_WEIGHT = 0.92  # a synonym hit is almost as good as the literal word, never better
MAX_VARIANTS = 8


@dataclass(frozen=True)
class ShopDoc:
    business_id: UUID
    name: str
    text_parts: list[str | None]
    category_ids: list[UUID]
    district_id: UUID | None
    lat: float | None
    lng: float | None
    location_is_pin: bool
    tier: str
    boosted: bool


@dataclass(frozen=True)
class ItemDoc:
    business_id: UUID
    item_id: UUID
    title: str
    text_parts: list[str | None]
    category_ids: list[UUID]
    item_type: str
    price_min: int | None
    price_max: int | None
    confirmed_at: datetime


@dataclass(frozen=True)
class SearchRequest:
    q: str | None = None
    lat: float | None = None
    lng: float | None = None
    radius_m: int | None = None
    district_id: UUID | None = None
    category_ids: list[UUID] | None = None
    min_tier: str = "none"
    item_type: str | None = None
    sort: str = "relevance"
    limit: int = 20
    cursor_key: Decimal | None = None
    cursor_id: UUID | None = None


@dataclass(frozen=True)
class ShopHit:
    business_id: UUID
    score: float
    distance_m: int | None
    distance_is_pin: bool
    tier_rank: int
    key: Decimal
    items: list[repo.ItemHit]


@dataclass(frozen=True)
class SearchResult:
    hits: list[ShopHit]
    has_more: bool
    terms: list[str]


class SearchBackend(Protocol):
    async def upsert_shop(self, session: AsyncSession, doc: ShopDoc) -> None: ...
    async def upsert_item(self, session: AsyncSession, doc: ItemDoc) -> None: ...
    async def remove_shop(self, session: AsyncSession, business_id: UUID) -> None: ...
    async def remove_item(self, session: AsyncSession, item_id: UUID) -> None: ...
    async def search(self, session: AsyncSession, req: SearchRequest) -> SearchResult: ...


async def expand(session: AsyncSession, tokens: list[str]) -> list[list[tuple[str, float]]]:
    """One group per query word: the word itself (weight 1.0) plus every synonym (0.92)."""
    known = await repo.synonym_groups(session, tokens)
    groups: list[list[tuple[str, float]]] = []
    for tok in tokens:
        variants: dict[str, float] = {tok: 1.0}
        for terms in known:
            if tok in terms:
                for t in terms:
                    variants.setdefault(t, SYNONYM_WEIGHT)
        groups.append(list(variants.items())[:MAX_VARIANTS])
    return groups


class PgSearchBackend:
    async def upsert_shop(self, session: AsyncSession, doc: ShopDoc) -> None:
        await repo.upsert_shop(
            session,
            repo.ShopRow(
                business_id=doc.business_id,
                title=doc.name,
                search_text=build_search_text(doc.name, *doc.text_parts),
                category_ids=doc.category_ids,
                district_id=doc.district_id,
                lat=doc.lat,
                lng=doc.lng,
                location_is_pin=doc.location_is_pin,
                tier_rank=TIER_RANK.get(doc.tier, 0),
                boosted=doc.boosted,
            ),
        )

    async def upsert_item(self, session: AsyncSession, doc: ItemDoc) -> None:
        await repo.upsert_item(
            session,
            repo.ItemRow(
                business_id=doc.business_id,
                item_id=doc.item_id,
                title=doc.title,
                search_text=build_search_text(doc.title, *doc.text_parts),
                category_ids=doc.category_ids,
                item_type=doc.item_type,
                price_min=doc.price_min,
                price_max=doc.price_max,
                confirmed_at=doc.confirmed_at,
            ),
        )

    async def remove_shop(self, session: AsyncSession, business_id: UUID) -> None:
        await repo.delete_shop_docs(session, business_id)

    async def remove_item(self, session: AsyncSession, item_id: UUID) -> None:
        await repo.delete_item_doc(session, item_id)

    async def search(self, session: AsyncSession, req: SearchRequest) -> SearchResult:
        tokens = tokenize(req.q or "")
        groups = await expand(session, tokens)
        params = repo.Params(
            groups=groups,
            lat=req.lat,
            lng=req.lng,
            radius_m=req.radius_m,
            district_id=req.district_id,
            category_ids=req.category_ids,
            min_tier_rank=TIER_RANK[req.min_tier],
            item_type=req.item_type,
            sort=req.sort,
            limit=req.limit,
            cursor_key=req.cursor_key,
            cursor_id=req.cursor_id,
        )
        rows = await repo.search(session, params)
        more = len(rows) > req.limit
        rows = rows[: req.limit]
        items = await repo.matched_items(session, [r.business_id for r in rows], groups)
        by_shop: dict[UUID, list[repo.ItemHit]] = {}
        for it in items:
            by_shop.setdefault(it.business_id, []).append(it)
        hits = [
            ShopHit(
                business_id=r.business_id,
                score=r.text_score,
                distance_m=round(r.distance_m) if r.distance_m is not None else None,
                distance_is_pin=r.is_pin,
                tier_rank=r.tier_rank,
                key=r.key,
                items=by_shop.get(r.business_id, []),
            )
            for r in rows
        ]
        return SearchResult(hits=hits, has_more=more, terms=tokens)


backend: SearchBackend = PgSearchBackend()


async def upsert_shop(session: AsyncSession, doc: ShopDoc) -> None:
    await backend.upsert_shop(session, doc)


async def upsert_item(session: AsyncSession, doc: ItemDoc) -> None:
    await backend.upsert_item(session, doc)


async def remove_shop(session: AsyncSession, business_id: UUID) -> None:
    await backend.remove_shop(session, business_id)


async def remove_item(session: AsyncSession, item_id: UUID) -> None:
    await backend.remove_item(session, item_id)


async def search(session: AsyncSession, req: SearchRequest) -> SearchResult:
    return await backend.search(session, req)


async def suggest_shops(
    session: AsyncSession, prefix: str, *, limit: int = 5
) -> list[tuple[UUID, str]]:
    toks = tokenize(prefix, limit=2)
    if not toks:
        return []
    return await repo.suggest_shops(session, " ".join(toks), limit=limit)


__all__ = [
    "ItemDoc",
    "SearchBackend",
    "SearchRequest",
    "SearchResult",
    "ShopDoc",
    "ShopHit",
    "build_search_text",
    "normalize",
    "remove_item",
    "remove_shop",
    "search",
    "suggest_shops",
    "tokenize",
    "upsert_item",
    "upsert_shop",
]
