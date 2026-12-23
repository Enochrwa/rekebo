"""Parts Radar facade (Sprint 14, ADR-0033).

The caller has already proven membership (or a staff permission). Writes and cross-shop reads
happen here inside the system context; every function takes the acting shop explicitly and checks
that a part belongs to it.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, Conflict, NotFound, TooManyRequests
from app.db.rls import system_context
from app.db.uuid7 import uuid7
from app.modules.catalog import service as catalog
from app.modules.devices import service as devices
from app.modules.parts import repo
from app.modules.parts.models import (
    PART_STATUSES,
    REJECT_REASONS,
    REPORT_REASONS,
    PartReport,
    SupplierPart,
    SupplierProfile,
)

MAX_PARTS = 1000
MAX_IMPORT = 100
MAX_MODELS = 20
SEARCHES_PER_HOUR = 120
HIDE_AFTER = timedelta(days=90)  # unconfirmed this long: technicians no longer see it
REMIND_AFTER = timedelta(days=14)
STALE_AFTER = timedelta(days=30)  # the same line the shop catalogue draws
DEMAND_WINDOW = timedelta(days=30)

__all__ = [
    "MAX_IMPORT",
    "MAX_MODELS",
    "PART_STATUSES",
    "REJECT_REASONS",
    "REPORT_REASONS",
    "PartFields",
    "PartView",
    "SupplierPart",
    "SupplierProfile",
]


@dataclass(frozen=True)
class PartFields:
    category_id: UUID
    title: str
    part_grade: str
    price: int
    stock_qty: int
    warranty_days: int = 0
    brand: str | None = None
    sku: str | None = None
    model_ids: tuple[UUID, ...] = field(default=())


@dataclass(frozen=True)
class PartView:
    part: SupplierPart
    model_ids: list[UUID]
    report_reasons: list[str]


def freshness(confirmed_at: datetime, now: datetime) -> str:
    return catalog.freshness(confirmed_at, now)


# --- suppliers ------------------------------------------------------------------------------


async def profile(session: AsyncSession, business_id: UUID) -> SupplierProfile | None:
    async with system_context(session):
        return await repo.profile(session, business_id)


async def apply(
    session: AsyncSession,
    business_id: UUID,
    *,
    about: str,
    delivers: bool,
    delivery_note: str,
    now: datetime,
) -> tuple[SupplierProfile, bool]:
    """First application, a new attempt after a rejection, or an edit. True when it (re)enters
    the review queue. A suspended supplier cannot re-apply their way out."""
    async with system_context(session):
        row = await repo.profile(session, business_id, lock=True)
        entered = row is None or row.status == "rejected"
        if row is None:
            row = SupplierProfile(id=uuid7(), business_id=business_id, applied_at=now)
            row.status = "pending"
            session.add(row)
        elif row.status == "rejected":
            row.status, row.applied_at = "pending", now
            row.reason, row.decided_at, row.decided_by = None, None, None
        row.about, row.delivers, row.delivery_note = about, delivers, delivery_note
        await session.flush()
        await session.refresh(row)
        return row, entered


# Who may move where. Approving a suspended supplier lifts the suspension.
_MOVES = {
    "approve": (("pending", "suspended"), "approved"),
    "reject": (("pending",), "rejected"),
    "suspend": (("approved",), "suspended"),
}


async def decide(
    session: AsyncSession,
    profile_id: UUID,
    *,
    action: str,
    reason: str | None,
    staff_user_id: UUID,
    now: datetime,
) -> SupplierProfile:
    allowed, target = _MOVES[action]
    if action != "approve" and reason not in REJECT_REASONS:
        raise AppError("supplier.reason_required", status=422, title="Say why")
    async with system_context(session):
        row = await repo.profile_by_id(session, profile_id)
        if row is None:
            raise NotFound("supplier.not_found")
        if row.status not in allowed:
            raise Conflict("supplier.wrong_state")
        row.status = target
        row.reason = None if action == "approve" else reason
        row.decided_at, row.decided_by = now, staff_user_id
        await session.flush()
        await session.refresh(row)
        return row


async def queue(
    session: AsyncSession, *, status: str, after: tuple[datetime, UUID] | None, limit: int
) -> list[SupplierProfile]:
    async with system_context(session):
        return await repo.profiles(session, status=status, after=after, limit=limit)


async def profiles_for(
    session: AsyncSession, business_ids: Sequence[UUID]
) -> dict[UUID, SupplierProfile]:
    async with system_context(session):
        return await repo.profiles_by_business(session, business_ids)


async def _require_supplier(session: AsyncSession, business_id: UUID) -> SupplierProfile:
    """Listing parts is allowed while the application is pending (so a price list can be
    prepared); only approved suppliers are ever shown to others."""
    row = await repo.profile(session, business_id, lock=True)
    if row is None or row.status == "rejected":
        raise AppError("supplier.not_registered", status=403, title="Apply as a supplier first")
    return row


# --- parts ----------------------------------------------------------------------------------


async def _check(session: AsyncSession, data: PartFields) -> None:
    (category,) = await catalog.require_active(session, [data.category_id])
    if category.kind != "part":
        raise AppError("parts.category_invalid", status=422, title="Choose a part category")
    if len(set(data.model_ids)) > MAX_MODELS:
        raise AppError("parts.too_many_models", status=422, title="Too many models")
    if data.model_ids:
        found = await devices.models_by_ids(session, list(data.model_ids))
        if len(found) != len(set(data.model_ids)):
            raise AppError("device.model_invalid", status=422, title="Unknown device model")


def _assign(row: SupplierPart, data: PartFields, now: datetime) -> None:
    row.category_id, row.title, row.part_grade = data.category_id, data.title, data.part_grade
    row.price, row.stock_qty = data.price, data.stock_qty
    row.warranty_days, row.brand, row.sku = data.warranty_days, data.brand, data.sku
    row.last_confirmed_at = now  # saving a listing is saying "this is true today"


async def _insert(
    session: AsyncSession, business_id: UUID, user_id: UUID, data: PartFields, now: datetime
) -> SupplierPart:
    if await repo.active_count(session, business_id) >= MAX_PARTS:
        raise AppError("parts.limit_reached", status=403, title="Part limit reached")
    row = SupplierPart(id=uuid7(), business_id=business_id, created_by_user_id=user_id)
    row.status, row.currency = "active", "RWF"
    _assign(row, data, now)
    session.add(row)
    await _flush_unique_sku(session)
    await repo.set_models(session, business_id, row.id, data.model_ids)
    return row


async def _flush_unique_sku(session: AsyncSession) -> None:
    """Two saves of the same SKU can race past the check; the index is the real guard."""
    try:
        await session.flush()
    except IntegrityError as exc:
        if "uq_supplier_parts_sku" not in str(exc.orig):
            raise
        raise Conflict("parts.sku_taken") from exc


async def add_part(
    session: AsyncSession,
    business_id: UUID,
    *,
    user_id: UUID,
    data: PartFields,
    now: datetime,
) -> PartView:
    await _check(session, data)
    async with system_context(session):
        await _require_supplier(session, business_id)
        if data.sku and await repo.by_sku(session, business_id, data.sku):
            raise Conflict("parts.sku_taken")
        row = await _insert(session, business_id, user_id, data, now)
        await session.refresh(row)
        return PartView(row, list(dict.fromkeys(data.model_ids)), [])


async def _own(session: AsyncSession, business_id: UUID, part_id: UUID) -> SupplierPart:
    await _require_supplier(session, business_id)
    row = await repo.part(session, part_id, lock=True)
    if row is None or row.business_id != business_id or row.status != "active":
        raise NotFound("parts.not_found")
    return row


async def update_part(
    session: AsyncSession,
    business_id: UUID,
    part_id: UUID,
    *,
    data: PartFields,
    now: datetime,
) -> PartView:
    await _check(session, data)
    async with system_context(session):
        row = await _own(session, business_id, part_id)
        if data.sku:
            other = await repo.by_sku(session, business_id, data.sku)
            if other is not None and other.id != row.id:
                raise Conflict("parts.sku_taken")
        _assign(row, data, now)
        await _flush_unique_sku(session)
        await repo.set_models(session, business_id, row.id, data.model_ids)
        await repo.resolve_reports(session, [row.id], now)
        await session.refresh(row)
        return PartView(row, list(dict.fromkeys(data.model_ids)), [])


async def confirm_part(
    session: AsyncSession,
    business_id: UUID,
    part_id: UUID,
    *,
    stock_qty: int | None,
    now: datetime,
) -> PartView:
    async with system_context(session):
        row = await _own(session, business_id, part_id)
        if stock_qty is not None:
            row.stock_qty = stock_qty
        row.last_confirmed_at = now
        await repo.resolve_reports(session, [row.id], now)
        await session.flush()
        await session.refresh(row)
        return (await _views(session, [row]))[0]


async def confirm_all(session: AsyncSession, business_id: UUID, *, now: datetime) -> int:
    """'My list is still right.' Parts somebody reported are left out: each needs a look."""
    async with system_context(session):
        await _require_supplier(session, business_id)
        rows = await repo.active_of(session, business_id)
        reported = {r.part_id for r in await repo.open_reports(session, [p.id for p in rows])}
        done = [p for p in rows if p.id not in reported]
        for row in done:
            row.last_confirmed_at = now
        await session.flush()
        return len(done)


async def archive_part(
    session: AsyncSession, business_id: UUID, part_id: UUID, *, now: datetime
) -> None:
    async with system_context(session):
        row = await _own(session, business_id, part_id)
        row.status = "archived"
        await repo.resolve_reports(session, [row.id], now)
        await session.flush()


@dataclass(frozen=True)
class ImportResult:
    created: int
    updated: int


async def import_parts(
    session: AsyncSession,
    business_id: UUID,
    *,
    user_id: UUID,
    rows: Sequence[PartFields],
    now: datetime,
) -> ImportResult:
    """A whole price list, all or nothing. A row whose SKU is already listed updates it."""
    if len(rows) > MAX_IMPORT:
        raise AppError("parts.import_too_big", status=422, title="Too many rows")
    seen: set[str] = set()
    for index, data in enumerate(rows):
        try:
            await _check(session, data)
            key = (data.sku or "").lower()
            if key and key in seen:
                raise Conflict("parts.sku_taken")
            seen.add(key)
        except AppError as exc:
            exc.extra = {**exc.extra, "row": index}
            raise
    created = updated = 0
    async with system_context(session):
        await _require_supplier(session, business_id)
        for data in rows:
            row = await repo.by_sku(session, business_id, data.sku) if data.sku else None
            if row is None:
                await _insert(session, business_id, user_id, data, now)
                created += 1
            else:
                _assign(row, data, now)
                await session.flush()
                await repo.set_models(session, business_id, row.id, data.model_ids)
                await repo.resolve_reports(session, [row.id], now)
                updated += 1
    return ImportResult(created, updated)


async def _views(session: AsyncSession, rows: list[SupplierPart]) -> list[PartView]:
    ids = [r.id for r in rows]
    models: dict[UUID, list[UUID]] = {}
    for link in await repo.model_links(session, ids):
        models.setdefault(link.part_id, []).append(link.device_model_id)
    reasons: dict[UUID, list[str]] = {}
    for report in await repo.open_reports(session, ids):
        reasons.setdefault(report.part_id, []).append(report.reason)
    return [PartView(r, models.get(r.id, []), sorted(reasons.get(r.id, []))) for r in rows]


async def list_parts(
    session: AsyncSession,
    business_id: UUID,
    *,
    q: str | None,
    stale: bool,
    after: tuple[datetime, UUID] | None,
    limit: int,
    now: datetime,
) -> list[PartView]:
    async with system_context(session):
        rows = await repo.own_parts(
            session,
            business_id,
            q=q,
            stale_before=now - STALE_AFTER if stale else None,
            after=after,
            limit=limit,
        )
        return await _views(session, rows)


# --- the radar ------------------------------------------------------------------------------


@dataclass(frozen=True)
class SearchFilter:
    model_id: UUID | None = None
    category_id: UUID | None = None
    q: str | None = None
    grades: tuple[str, ...] = ()
    in_stock: bool = True
    sort: str = "fresh"


async def search(
    session: AsyncSession,
    business_id: UUID,
    *,
    where: SearchFilter,
    after: tuple[Any, UUID] | None,
    limit: int,
    now: datetime,
) -> list[PartView]:
    """What other approved suppliers list right now. The first page counts against the hourly
    limit and, for a chosen model, records whether anything was found (the demand signal)."""
    if not (where.model_id or where.q or where.category_id):
        raise AppError(
            "parts.search_needs_target", status=422, title="Say what you are looking for"
        )
    category_ids = (
        await catalog.with_descendants(session, where.category_id) if where.category_id else []
    )
    q_models = (
        [m.id for m in await devices.search_models(session, category_id=None, q=where.q)]
        if where.q
        else []
    )
    async with system_context(session):
        window = now.replace(minute=0, second=0, microsecond=0)
        if await repo.count_usage(session, business_id, window) > SEARCHES_PER_HOUR:
            raise TooManyRequests("parts.search_limit", retry_after=3600)
        stmt = repo.search_query(
            exclude_business=business_id,
            confirmed_since=now - HIDE_AFTER,
            category_ids=category_ids,
            model_id=where.model_id,
            q=where.q,
            q_model_ids=q_models,
            grades=where.grades,
            in_stock=where.in_stock,
        )
        rows = await repo.search(session, stmt, sort=where.sort, after=after, limit=limit)
        first_plain = after is None and not where.q and not where.grades
        if (
            first_plain
            and where.model_id
            and await devices.models_by_ids(session, [where.model_id])
        ):
            await repo.record_search(
                session,
                business_id=business_id,
                model_id=where.model_id,
                category_id=where.category_id,
                day=now.date(),
                unmet=not rows,
            )
        return await _views(session, rows)


async def report_part(
    session: AsyncSession,
    reporter_business_id: UUID,
    part_id: UUID,
    *,
    reason: str,
    now: datetime,
) -> tuple[UUID, bool]:
    """Returns (supplier's business id, whether this is a new report)."""
    async with system_context(session):
        row = await repo.part(session, part_id, lock=True)
        supplier = await repo.profile(session, row.business_id) if row else None
        if (
            row is None
            or row.status != "active"
            or row.business_id == reporter_business_id
            or supplier is None
            or supplier.status != "approved"
        ):
            raise NotFound("parts.not_found")
        for report in await repo.open_reports(session, [part_id]):
            if report.reporter_business_id == reporter_business_id:
                report.reason = reason
                await session.flush()
                return row.business_id, False
        session.add(
            PartReport(
                id=uuid7(),
                business_id=row.business_id,
                part_id=part_id,
                reporter_business_id=reporter_business_id,
                reason=reason,
            )
        )
        await session.flush()
        return row.business_id, True


async def demand(
    session: AsyncSession, business_id: UUID, *, now: datetime
) -> list[tuple[UUID, UUID | None, int]]:
    async with system_context(session):
        row = await repo.profile(session, business_id)
        if row is None or row.status != "approved":
            raise AppError("supplier.not_approved", status=403, title="For approved suppliers")
        return await repo.demand(
            session, since=(now - DEMAND_WINDOW).date(), exclude_business=business_id, limit=20
        )


async def stale_suppliers(session: AsyncSession, *, now: datetime) -> list[tuple[UUID, int]]:
    """Requires the system context."""
    return await repo.stale_counts(session, before=now - REMIND_AFTER)


async def purge(session: AsyncSession, *, now: datetime) -> None:
    """Requires the system context. Demand and rate-limit rows are only useful while recent."""
    await repo.purge(
        session,
        searches_before=(now - timedelta(days=90)).date(),
        usage_before=now - timedelta(days=2),
    )
