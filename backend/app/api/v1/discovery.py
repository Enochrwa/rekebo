"""Public discovery: search, suggestions and QR resolve. A composition router: it joins the
search, businesses and catalog facades so none of those modules has to know about the others."""

from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.api.deps import BusinessCtx
from app.core.clock import utcnow
from app.core.errors import AppError
from app.core.pagination import decode_cursor, encode_cursor
from app.db.session import DbSession
from app.modules.businesses import service as businesses
from app.modules.businesses.schemas.verification import QrResolveOut
from app.modules.catalog import service as catalog
from app.modules.search import service as search

router = APIRouter(prefix="/public", tags=["public"])
LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$")]
TIERS = ("none", "basic", "verified", "trusted")


class MediaRefOut(BaseModel):
    id: UUID
    variants: dict[str, dict[str, object]]


class PointOut(BaseModel):
    lat: float
    lng: float


class MatchedItemOut(BaseModel):
    id: UUID
    title: str
    type: str
    price_min: int | None
    price_max: int | None
    freshness: Literal["fresh", "ok", "stale"]


class SearchShopOut(BaseModel):
    id: UUID
    slug: str
    name: str
    verification_tier: str
    area_name: str | None
    address_hint: str | None
    categories: list[str]
    logo: MediaRefOut | None
    location: PointOut | None
    contact_phone: str | None
    whatsapp_phone: str | None
    distance_m: int | None
    distance_is_approximate: bool
    score: float
    matched_items: list[MatchedItemOut]


class SearchPage(BaseModel):
    shops: list[SearchShopOut]
    next_cursor: str | None = None
    terms: list[str]


class SuggestionOut(BaseModel):
    id: UUID
    name: str


@router.get(
    "/search",
    response_model=SearchPage,
    summary="Find shops and what they sell (text, nearest, district, category)",
    description=(
        "Typo-tolerant, accent-insensitive and synonym-aware (rw/en/fr). Without `q` it lists "
        "shops near `lat,lng` (or in the `district`) ranked by distance and verification tier. "
        "`distance_is_approximate` is true when the shop has no pin and its area centre was used."
    ),
)
async def search_public(
    session: DbSession,
    ctx: BusinessCtx,
    q: Annotated[str | None, Query(max_length=80)] = None,
    lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    lng: Annotated[float | None, Query(ge=-180, le=180)] = None,
    radius_m: Annotated[int | None, Query(ge=100, le=100_000)] = None,
    district: UUID | None = None,
    category: Annotated[list[UUID] | None, Query()] = None,
    min_tier: Annotated[Literal["none", "basic", "verified", "trusted"], Query()] = "none",
    type: Annotated[str | None, Query(pattern="^(service|product|part|device)$")] = None,
    sort: Annotated[Literal["relevance", "distance"], Query()] = "relevance",
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    lang: LangQ = "rw",
) -> SearchPage:
    if (lat is None) != (lng is None):
        raise AppError("search.lat_lng_together", status=422, title="Send lat and lng together")
    if sort == "distance" and lat is None:
        raise AppError(
            "search.distance_needs_point", status=422, title="Sorting by distance needs lat+lng"
        )
    if radius_m is not None and lat is None:
        raise AppError("search.radius_needs_point", status=422, title="A radius needs lat+lng")
    cur = decode_cursor(cursor)
    try:
        cur_key = Decimal(cur["k"]) if cur else None
        cur_id = UUID(cur["id"]) if cur else None
    except (KeyError, ValueError, InvalidOperation) as exc:
        raise AppError("pagination.invalid_cursor", status=400, title="Invalid cursor") from exc

    result = await search.search(
        session,
        search.SearchRequest(
            q=q,
            lat=lat,
            lng=lng,
            radius_m=radius_m,
            district_id=district,
            category_ids=category,
            min_tier=min_tier,
            item_type=type,
            sort=sort,
            limit=limit,
            cursor_key=cur_key,
            cursor_id=cur_id,
        ),
    )
    cards = await businesses.public_summaries(
        session, ctx, [h.business_id for h in result.hits], lang=lang
    )
    now = utcnow()
    shops: list[SearchShopOut] = []
    for h in result.hits:
        card = cards.get(h.business_id)
        if card is None:  # closed between index and read
            continue
        shops.append(
            SearchShopOut(
                **card,
                distance_m=h.distance_m,
                distance_is_approximate=h.distance_m is not None and not h.distance_is_pin,
                score=round(h.score, 3),
                matched_items=[
                    MatchedItemOut(
                        id=i.item_id,
                        title=i.title,
                        type=i.item_type,
                        price_min=i.price_min,
                        price_max=i.price_max,
                        freshness=catalog.freshness(i.confirmed_at, now),
                    )
                    for i in h.items[:3]
                ],
            )
        )
    last = result.hits[-1] if result.hits else None
    return SearchPage(
        shops=shops,
        next_cursor=encode_cursor({"k": str(last.key), "id": str(last.business_id)})
        if result.has_more and last
        else None,
        terms=result.terms,
    )


@router.get("/search/suggest", response_model=list[SuggestionOut], summary="Shop name autocomplete")
async def suggest(
    session: DbSession, q: Annotated[str, Query(min_length=2, max_length=40)]
) -> list[SuggestionOut]:
    return [SuggestionOut(id=i, name=n) for i, n in await search.suggest_shops(session, q)]


@router.get("/qr/{code}", response_model=QrResolveOut, summary="Where does this QR sticker point?")
async def resolve_qr(code: str, session: DbSession) -> QrResolveOut:
    return QrResolveOut(slug=await businesses.field.resolve_kit(session, code=code))
