"""Requests to several suppliers and reservations (Sprint 15, ADR-0034).

Every transition locks the request first, then its lines, then listings in id order, so two
people acting at once cannot hold the same stock twice or deadlock. A hold takes stock off the
listing; releasing it puts the stock back.

Functions return `Event`s naming who should hear what; the composition layer sends them.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, Conflict, NotFound, TooManyRequests
from app.core.part_grades import PART_GRADES
from app.db.rls import system_context
from app.db.uuid7 import uuid7
from app.modules.catalog import service as catalog
from app.modules.devices import service as devices
from app.modules.parts import repo
from app.modules.parts.models import (
    DECLINE_REASONS,
    PartRequest,
    PartRequestLine,
    SupplierPart,
)
from app.modules.parts.repo import orders as order_repo

MAX_SUPPLIERS = 5
MAX_ACTIVE = 20
MAX_PER_DAY = 30
OPEN_FOR = timedelta(hours=48)
MAX_HOLD_HOURS = 72
RESPONSE_WINDOW = timedelta(days=90)
ANSWER_GRACE = timedelta(hours=24)


@dataclass(frozen=True)
class Event:
    business_id: UUID
    kind: str
    line_id: UUID
    request_id: UUID


@dataclass(frozen=True)
class OrderView:
    request: PartRequest
    lines: list[PartRequestLine]
    parts: dict[UUID, SupplierPart]


@dataclass(frozen=True)
class NewOrder:
    category_id: UUID
    title: str
    quantity: int
    model_id: UUID | None = None
    max_price: int | None = None
    note: str = ""


@dataclass(frozen=True)
class Target:
    """A supplier to ask, with the listing that made us think of them (if any)."""

    business_id: UUID
    part_id: UUID | None


def _supplier(line: PartRequestLine, kind: str) -> Event:
    return Event(line.business_id, f"partreq.{kind}", line.id, line.request_id)


def _asker(line: PartRequestLine, kind: str) -> Event:
    return Event(line.requester_business_id, f"partorder.{kind}", line.id, line.request_id)


async def _approved(session: AsyncSession, business_id: UUID) -> bool:
    row = await repo.profile(session, business_id)
    return row is not None and row.status == "approved"


async def check_order(session: AsyncSession, data: NewOrder) -> None:
    (category,) = await catalog.require_active(session, [data.category_id])
    if category.kind != "part":
        raise AppError("parts.category_invalid", status=422, title="Choose a part category")
    if data.model_id and not await devices.models_by_ids(session, [data.model_id]):
        raise AppError("device.model_invalid", status=422, title="Unknown device model")


async def targets_for_parts(
    session: AsyncSession, business_id: UUID, part_ids: Sequence[UUID], *, confirmed_since: datetime
) -> list[Target]:
    """The listings the technician ticked: one per supplier, all still visible to them."""
    async with system_context(session):
        found = await order_repo.parts_by_id(session, list(part_ids))
        targets: dict[UUID, Target] = {}
        for part_id in part_ids:
            part = found.get(part_id)
            if (
                part is None
                or part.status != "active"
                or part.business_id == business_id
                or part.last_confirmed_at < confirmed_since
                or not await _approved(session, part.business_id)
            ):
                raise NotFound("parts.not_found")
            targets.setdefault(part.business_id, Target(part.business_id, part.id))
    return list(targets.values())


async def candidates(
    session: AsyncSession,
    business_id: UUID,
    data: NewOrder,
    *,
    confirmed_since: datetime,
    limit: int = 200,
) -> list[SupplierPart]:
    """Listings that could fill an order when nobody was picked by hand. Price and stock are
    not filtered: a listing that is dear or empty still marks someone who deals in the part."""
    async with system_context(session):
        stmt = repo.search_query(
            exclude_business=business_id,
            confirmed_since=confirmed_since,
            category_ids=await catalog.with_descendants(session, data.category_id),
            model_id=data.model_id,
            q=None,
            q_model_ids=(),
            grades=(),
            in_stock=False,
        )
        return await repo.search(session, stmt, sort="fresh", after=None, limit=limit)


async def create(
    session: AsyncSession,
    business_id: UUID,
    *,
    user_id: UUID,
    data: NewOrder,
    targets: Sequence[Target],
    now: datetime,
) -> tuple[OrderView, list[Event]]:
    if not targets:
        raise AppError("partorder.no_suppliers", status=422, title="No supplier lists this yet")
    if len(targets) > MAX_SUPPLIERS:
        raise AppError("partorder.too_many_suppliers", status=422, title="Ask five at most")
    async with system_context(session):
        if await order_repo.active_count(session, business_id) >= MAX_ACTIVE:
            raise AppError("partorder.limit_reached", status=403, title="Too many open requests")
        if (
            await order_repo.created_since(session, business_id, now - timedelta(days=1))
            >= MAX_PER_DAY
        ):
            raise TooManyRequests("partorder.daily_limit", retry_after=3600)
        row = PartRequest(
            id=uuid7(),
            business_id=business_id,
            created_by_user_id=user_id,
            category_id=data.category_id,
            device_model_id=data.model_id,
            title=data.title,
            quantity=data.quantity,
            max_price=data.max_price,
            note=data.note,
            status="open",
            expires_at=now + OPEN_FOR,
            created_at=now,
        )
        session.add(row)
        await session.flush()
        lines = [
            PartRequestLine(
                id=uuid7(),
                business_id=t.business_id,
                requester_business_id=business_id,
                request_id=row.id,
                part_id=t.part_id,
                status="asked",
                created_at=now,
            )
            for t in targets
        ]
        session.add_all(lines)
        await session.flush()
        return (await _view(session, row)), [_supplier(x, "new") for x in lines]


async def _view(session: AsyncSession, row: PartRequest) -> OrderView:
    await session.flush()
    await session.refresh(row)
    lines = await order_repo.lines_of(session, [row.id])
    for line in lines:
        await session.refresh(line)
    parts = await order_repo.parts_by_id(session, [x.part_id for x in lines if x.part_id])
    return OrderView(row, lines, parts)


async def _give_back(session: AsyncSession, line: PartRequestLine) -> None:
    """Return held stock to the listing it came from."""
    if line.held_qty and line.part_id:
        part = await order_repo.locked_part(session, line.part_id)
        if part is not None:
            part.stock_qty += line.held_qty
    line.held_qty = 0


async def _release(session: AsyncSession, lines: Sequence[PartRequestLine]) -> list[Event]:
    """End every still-live line. Suppliers who had set stock aside are told."""
    events: list[Event] = []
    for line in sorted(lines, key=lambda x: str(x.part_id)):
        if line.status not in ("asked", "held", "chosen"):
            continue
        if line.status != "asked":
            events.append(_supplier(line, "released"))
        await _give_back(session, line)
        line.status = "released"
    return events


def _close_if_dead(row: PartRequest, lines: Sequence[PartRequestLine], now: datetime) -> None:
    """A request nobody can fill any more should not look as if it were still waiting."""
    if not any(x.status in ("asked", "held", "chosen") for x in lines):
        row.status, row.closed_at = "expired", now


async def _locked_own(
    session: AsyncSession, business_id: UUID, request_id: UUID
) -> tuple[PartRequest, list[PartRequestLine]]:
    row = await order_repo.request(session, request_id, lock=True)
    if row is None or row.business_id != business_id:
        raise NotFound("partorder.not_found")
    return row, await order_repo.lines_of(session, [row.id], lock=True)


async def _locked_line(
    session: AsyncSession, supplier_id: UUID, line_id: UUID
) -> tuple[PartRequest, PartRequestLine, list[PartRequestLine]]:
    found = await order_repo.line(session, line_id)
    if found is None or found.business_id != supplier_id:
        raise NotFound("partorder.not_found")
    row = await order_repo.request(session, found.request_id, lock=True)
    assert row is not None  # the foreign key guarantees it
    lines = await order_repo.lines_of(session, [row.id], lock=True)
    return row, next(x for x in lines if x.id == line_id), lines


# --- the supplier's side --------------------------------------------------------------------


@dataclass(frozen=True)
class Offer:
    hold_hours: int
    price: int
    part_grade: str
    warranty_days: int = 0
    note: str = ""


async def hold(
    session: AsyncSession, supplier_id: UUID, line_id: UUID, *, offer: Offer, now: datetime
) -> list[Event]:
    """'Yes, it is yours until then': sets the price and takes the stock off the listing."""
    if offer.part_grade not in PART_GRADES or not 1 <= offer.hold_hours <= MAX_HOLD_HOURS:
        raise AppError("partorder.offer_invalid", status=422, title="Check the offer")
    async with system_context(session):
        row, line, _ = await _locked_line(session, supplier_id, line_id)
        if not await _approved(session, supplier_id):
            raise AppError("supplier.not_approved", status=403, title="For approved suppliers")
        if row.status != "open" or row.expires_at <= now or line.status != "asked":
            raise Conflict("partorder.wrong_state")
        if line.part_id:
            part = await order_repo.locked_part(session, line.part_id)
            if part is None or part.status != "active":
                line.part_id = None  # the listing was removed; the offer stands on its own
            elif part.stock_qty < row.quantity:
                raise Conflict("partorder.not_enough_stock")
            else:
                part.stock_qty -= row.quantity
                part.last_confirmed_at = now  # they just looked at the shelf
                line.held_qty = row.quantity
        line.status, line.answered_at = "held", now
        line.price, line.part_grade = offer.price, offer.part_grade
        line.warranty_days, line.note = offer.warranty_days, offer.note
        line.hold_until = now + timedelta(hours=offer.hold_hours)
        await session.flush()
        return [_asker(line, "held")]


async def decline(
    session: AsyncSession, supplier_id: UUID, line_id: UUID, *, reason: str, now: datetime
) -> list[Event]:
    """'No' to a question, or taking back a hold that can no longer be honoured."""
    if reason not in DECLINE_REASONS:
        raise AppError("partorder.reason_invalid", status=422, title="Say why")
    async with system_context(session):
        row, line, lines = await _locked_line(session, supplier_id, line_id)
        if row.status not in order_repo.ACTIVE or line.status not in ("asked", "held", "chosen"):
            raise Conflict("partorder.wrong_state")
        was = line.status
        await _give_back(session, line)
        line.status, line.decline_reason, line.answered_at = "declined", reason, now
        _close_if_dead(row, lines, now)  # the other offers ended when this one was chosen
        await session.flush()
        return [_asker(line, "declined" if was == "asked" else "withdrawn")]


# --- the asking shop's side -----------------------------------------------------------------


async def accept(
    session: AsyncSession, business_id: UUID, request_id: UUID, line_id: UUID, *, now: datetime
) -> tuple[OrderView, list[Event]]:
    """Choose one offer; every other supplier gets their stock back."""
    async with system_context(session):
        row, lines = await _locked_own(session, business_id, request_id)
        line = next((x for x in lines if x.id == line_id), None)
        if line is None:
            raise NotFound("partorder.not_found")
        if row.status != "open" or line.status != "held":
            raise Conflict("partorder.wrong_state")
        if line.hold_until is None or line.hold_until <= now:
            raise Conflict("partorder.hold_lapsed")
        if not await _approved(session, line.business_id):
            raise Conflict("partorder.supplier_unavailable")
        events = await _release(session, [x for x in lines if x.id != line.id])
        line.status, row.status = "chosen", "reserved"
        events.append(_supplier(line, "chosen"))
        return (await _view(session, row)), events


async def cancel(
    session: AsyncSession, business_id: UUID, request_id: UUID, *, now: datetime
) -> tuple[OrderView, list[Event]]:
    async with system_context(session):
        row, lines = await _locked_own(session, business_id, request_id)
        if row.status not in order_repo.ACTIVE:
            raise Conflict("partorder.wrong_state")
        events = await _release(session, lines)
        row.status, row.closed_at = "cancelled", now
        return (await _view(session, row)), events


async def _collect(row: PartRequest, line: PartRequestLine, now: datetime) -> None:
    if row.status != "reserved" or line.status != "chosen":
        raise Conflict("partorder.wrong_state")
    line.status, line.held_qty = "collected", 0  # the stock is gone for good
    row.status, row.closed_at = "collected", now


async def collected_by_asker(
    session: AsyncSession, business_id: UUID, request_id: UUID, *, now: datetime
) -> tuple[OrderView, list[Event]]:
    async with system_context(session):
        row, lines = await _locked_own(session, business_id, request_id)
        line = next((x for x in lines if x.status == "chosen"), None)
        if line is None:
            raise Conflict("partorder.wrong_state")
        await _collect(row, line, now)
        return (await _view(session, row)), [_supplier(line, "collected")]


async def collected_by_supplier(
    session: AsyncSession, supplier_id: UUID, line_id: UUID, *, now: datetime
) -> list[Event]:
    async with system_context(session):
        row, line, _ = await _locked_line(session, supplier_id, line_id)
        await _collect(row, line, now)
        await session.flush()
        return [_asker(line, "collected")]


# --- reading --------------------------------------------------------------------------------


async def get(session: AsyncSession, business_id: UUID, request_id: UUID) -> OrderView:
    async with system_context(session):
        row = await order_repo.request(session, request_id)
        if row is None or row.business_id != business_id:
            raise NotFound("partorder.not_found")
        return await _view(session, row)


async def mine(
    session: AsyncSession,
    business_id: UUID,
    *,
    active: bool,
    after: tuple[datetime, UUID] | None,
    limit: int,
) -> list[OrderView]:
    async with system_context(session):
        rows = await order_repo.own_requests(
            session, business_id, active=active, after=after, limit=limit
        )
        lines = await order_repo.lines_of(session, [r.id for r in rows])
        parts = await order_repo.parts_by_id(session, [x.part_id for x in lines if x.part_id])
        return [OrderView(r, [x for x in lines if x.request_id == r.id], parts) for r in rows]


@dataclass(frozen=True)
class AskView:
    line: PartRequestLine
    request: PartRequest
    part: SupplierPart | None


async def asks(
    session: AsyncSession,
    supplier_id: UUID,
    *,
    active: bool,
    after: tuple[datetime, UUID] | None,
    limit: int,
) -> list[AskView]:
    async with system_context(session):
        lines = await order_repo.supplier_lines(
            session, supplier_id, active=active, after=after, limit=limit
        )
        rows = await order_repo.requests_by_id(session, [x.request_id for x in lines])
        parts = await order_repo.parts_by_id(session, [x.part_id for x in lines if x.part_id])
        return [
            AskView(x, rows[x.request_id], parts.get(x.part_id) if x.part_id else None)
            for x in lines
        ]


async def responsiveness(
    session: AsyncSession, business_ids: Sequence[UUID], *, now: datetime
) -> dict[UUID, tuple[int, int]]:
    async with system_context(session):
        return await order_repo.answer_counts(
            session, business_ids, since=now - RESPONSE_WINDOW, cutoff=now - ANSWER_GRACE
        )


async def expire(session: AsyncSession, *, now: datetime, limit: int = 200) -> list[Event]:
    """Requires the system context. Lapsed holds give their stock back; a request whose time is
    up, or whose chosen hold ran out, closes."""
    events: list[Event] = []
    for request_id in await order_repo.due_requests(session, now=now, limit=limit):
        row = await order_repo.request(session, request_id, lock=True)
        if row is None or row.status not in order_repo.ACTIVE:
            continue
        lines = await order_repo.lines_of(session, [row.id], lock=True)
        lapsed = [
            x
            for x in lines
            if x.status in ("held", "chosen") and x.hold_until and x.hold_until <= now
        ]
        chosen_lapsed = any(x.status == "chosen" for x in lapsed)
        if chosen_lapsed or (row.status == "open" and row.expires_at <= now):
            events += await _release(session, lines)
            row.status, row.closed_at = "expired", now
            if lines:
                events.append(_asker(lines[0], "expired"))
        else:
            events += await _release(session, lapsed)
            _close_if_dead(row, lines, now)
            if row.status == "expired":
                events.append(_asker(lines[0], "expired"))
    await session.flush()
    return events
