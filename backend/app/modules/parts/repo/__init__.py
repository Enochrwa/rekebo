"""Parts queries. Callers decide the RLS context (see the service)."""

from collections.abc import Sequence
from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Select, and_, delete, exists, func, or_, select, text, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.uuid7 import uuid7
from app.modules.parts.models import (
    PartReport,
    PartSearch,
    SupplierPart,
    SupplierPartModel,
    SupplierProfile,
)


async def profile(
    session: AsyncSession, business_id: UUID, *, lock: bool = False
) -> SupplierProfile | None:
    stmt = select(SupplierProfile).where(SupplierProfile.business_id == business_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def profile_by_id(session: AsyncSession, profile_id: UUID) -> SupplierProfile | None:
    stmt = select(SupplierProfile).where(SupplierProfile.id == profile_id).with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def profiles_by_business(
    session: AsyncSession, ids: Sequence[UUID]
) -> dict[UUID, SupplierProfile]:
    rows = await session.execute(
        select(SupplierProfile).where(SupplierProfile.business_id.in_(ids))
    )
    return {p.business_id: p for p in rows.scalars()}


async def profiles(
    session: AsyncSession, *, status: str, after: tuple[datetime, UUID] | None, limit: int
) -> list[SupplierProfile]:
    """Oldest application first: the queue is worked in order."""
    stmt = select(SupplierProfile).where(SupplierProfile.status == status)
    if after:
        stmt = stmt.where(tuple_(SupplierProfile.applied_at, SupplierProfile.id) > after)
    stmt = stmt.order_by(SupplierProfile.applied_at, SupplierProfile.id).limit(limit)
    return list((await session.execute(stmt)).scalars())


async def part(session: AsyncSession, part_id: UUID, *, lock: bool = False) -> SupplierPart | None:
    stmt = select(SupplierPart).where(SupplierPart.id == part_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def active_count(session: AsyncSession, business_id: UUID) -> int:
    stmt = select(func.count()).select_from(SupplierPart)
    stmt = stmt.where(SupplierPart.business_id == business_id, SupplierPart.status == "active")
    return int((await session.execute(stmt)).scalar_one())


async def by_sku(session: AsyncSession, business_id: UUID, sku: str) -> SupplierPart | None:
    stmt = select(SupplierPart).where(
        SupplierPart.business_id == business_id,
        SupplierPart.status == "active",
        func.lower(SupplierPart.sku) == sku.lower(),
    )
    return (await session.execute(stmt.with_for_update())).scalar_one_or_none()


async def active_of(session: AsyncSession, business_id: UUID) -> list[SupplierPart]:
    stmt = select(SupplierPart).where(
        SupplierPart.business_id == business_id, SupplierPart.status == "active"
    )
    return list((await session.execute(stmt.with_for_update())).scalars())


def _like(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _text_match(q: str, model_ids: Sequence[UUID]) -> ColumnElement[bool]:
    """`model_ids` are the device models whose name matches `q` (found by the caller)."""
    like = _like(q)
    clauses: list[ColumnElement[bool]] = [
        SupplierPart.title.ilike(like),
        SupplierPart.brand.ilike(like),
        SupplierPart.sku.ilike(like),
    ]
    if model_ids:
        clauses.append(_fits(model_ids))
    return or_(*clauses)


def _fits(model_ids: Sequence[UUID]) -> ColumnElement[bool]:
    return exists().where(
        and_(
            SupplierPartModel.part_id == SupplierPart.id,
            SupplierPartModel.device_model_id.in_(model_ids),
        )
    )


async def own_parts(
    session: AsyncSession,
    business_id: UUID,
    *,
    q: str | None,
    stale_before: datetime | None,
    after: tuple[datetime, UUID] | None,
    limit: int,
) -> list[SupplierPart]:
    """Longest unconfirmed first: what needs attention is on top."""
    stmt = select(SupplierPart).where(
        SupplierPart.business_id == business_id, SupplierPart.status == "active"
    )
    if q:
        stmt = stmt.where(_text_match(q, ()))
    if stale_before:
        stmt = stmt.where(SupplierPart.last_confirmed_at < stale_before)
    if after:
        stmt = stmt.where(tuple_(SupplierPart.last_confirmed_at, SupplierPart.id) > after)
    stmt = stmt.order_by(SupplierPart.last_confirmed_at, SupplierPart.id).limit(limit)
    return list((await session.execute(stmt)).scalars())


def search_query(
    *,
    exclude_business: UUID,
    confirmed_since: datetime,
    category_ids: Sequence[UUID],
    model_id: UUID | None,
    q: str | None,
    q_model_ids: Sequence[UUID],
    grades: Sequence[str],
    in_stock: bool,
) -> Select[SupplierPart]:
    stmt = (
        select(SupplierPart)
        .join(SupplierProfile, SupplierProfile.business_id == SupplierPart.business_id)
        .where(
            SupplierProfile.status == "approved",
            SupplierPart.status == "active",
            SupplierPart.business_id != exclude_business,
            SupplierPart.last_confirmed_at >= confirmed_since,
        )
    )
    if category_ids:
        stmt = stmt.where(SupplierPart.category_id.in_(category_ids))
    if model_id:
        stmt = stmt.where(_fits((model_id,)))
    if q:
        stmt = stmt.where(_text_match(q, q_model_ids))
    if grades:
        stmt = stmt.where(SupplierPart.part_grade.in_(grades))
    if in_stock:
        stmt = stmt.where(SupplierPart.stock_qty > 0)
    return stmt


async def search(
    session: AsyncSession,
    stmt: Select[SupplierPart],
    *,
    sort: str,
    after: tuple[Any, UUID] | None,
    limit: int,
) -> list[SupplierPart]:
    if sort == "price":
        if after:
            stmt = stmt.where(tuple_(SupplierPart.price, SupplierPart.id) > after)
        stmt = stmt.order_by(SupplierPart.price, SupplierPart.id)
    else:  # freshest first
        if after:
            stmt = stmt.where(tuple_(SupplierPart.last_confirmed_at, SupplierPart.id) < after)
        stmt = stmt.order_by(SupplierPart.last_confirmed_at.desc(), SupplierPart.id.desc())
    return list((await session.execute(stmt.limit(limit))).scalars())


async def model_links(session: AsyncSession, part_ids: Sequence[UUID]) -> list[SupplierPartModel]:
    stmt = select(SupplierPartModel).where(SupplierPartModel.part_id.in_(part_ids))
    return list((await session.execute(stmt.order_by(SupplierPartModel.id))).scalars())


async def set_models(
    session: AsyncSession, business_id: UUID, part_id: UUID, model_ids: Sequence[UUID]
) -> None:
    await session.execute(delete(SupplierPartModel).where(SupplierPartModel.part_id == part_id))
    session.add_all(
        SupplierPartModel(business_id=business_id, part_id=part_id, device_model_id=m)
        for m in dict.fromkeys(model_ids)
    )
    await session.flush()


async def open_reports(session: AsyncSession, part_ids: Sequence[UUID]) -> list[PartReport]:
    stmt = select(PartReport).where(
        PartReport.part_id.in_(part_ids), PartReport.resolved_at.is_(None)
    )
    return list((await session.execute(stmt)).scalars())


async def resolve_reports(session: AsyncSession, part_ids: Sequence[UUID], now: datetime) -> None:
    for report in await open_reports(session, part_ids):
        report.resolved_at = now
    await session.flush()


async def count_usage(session: AsyncSession, business_id: UUID, window: datetime) -> int:
    row = await session.execute(
        text(
            "INSERT INTO part_search_usage (id, business_id, window_start, searches) "
            "VALUES (:id, :b, :w, 1) ON CONFLICT (business_id, window_start) "
            "DO UPDATE SET searches = part_search_usage.searches + 1, updated_at = now() "
            "RETURNING searches"
        ),
        {"id": uuid7(), "b": business_id, "w": window},
    )
    return int(row.scalar_one())


async def record_search(
    session: AsyncSession,
    *,
    business_id: UUID,
    model_id: UUID,
    category_id: UUID | None,
    day: date,
    unmet: bool,
) -> None:
    await session.execute(
        text(
            "INSERT INTO part_searches (id, business_id, device_model_id, category_id, day, unmet) "
            "VALUES (:id, :b, :m, :c, :d, :u) ON CONFLICT (business_id, device_model_id, "
            "coalesce(category_id, '00000000-0000-0000-0000-000000000000'::uuid), day) "
            "DO UPDATE SET unmet = EXCLUDED.unmet, updated_at = now()"
        ),
        {"id": uuid7(), "b": business_id, "m": model_id, "c": category_id, "d": day, "u": unmet},
    )


async def demand(
    session: AsyncSession, *, since: date, exclude_business: UUID, limit: int
) -> list[tuple[UUID, UUID | None, int]]:
    """Unmet searches: how many different shops looked and found nothing."""
    shops = func.count(func.distinct(PartSearch.business_id))
    stmt = (
        select(PartSearch.device_model_id, PartSearch.category_id, shops)
        .where(
            PartSearch.day >= since,
            PartSearch.unmet.is_(True),
            PartSearch.business_id != exclude_business,
        )
        .group_by(PartSearch.device_model_id, PartSearch.category_id)
        .order_by(shops.desc(), PartSearch.device_model_id)
        .limit(limit)
    )
    return [(m, c, int(n)) for m, c, n in (await session.execute(stmt)).all()]


async def purge(session: AsyncSession, *, searches_before: date, usage_before: datetime) -> None:
    await session.execute(text("DELETE FROM part_searches WHERE day < :d"), {"d": searches_before})
    await session.execute(
        text("DELETE FROM part_search_usage WHERE window_start < :w"), {"w": usage_before}
    )


async def stale_counts(session: AsyncSession, *, before: datetime) -> list[tuple[UUID, int]]:
    """Approved suppliers with listings nobody has confirmed since `before`."""
    stmt = (
        select(SupplierPart.business_id, func.count())
        .join(SupplierProfile, SupplierProfile.business_id == SupplierPart.business_id)
        .where(
            SupplierProfile.status == "approved",
            SupplierPart.status == "active",
            SupplierPart.last_confirmed_at < before,
        )
        .group_by(SupplierPart.business_id)
    )
    return [(b, int(n)) for b, n in (await session.execute(stmt)).all()]
