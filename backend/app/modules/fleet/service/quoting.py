"""Group quotes: an organisation asks about several devices at once, verified shops price them
device by device, one shop is chosen and the work is followed line by line. No money moves
through Rekebo: every amount is what a shop said it would charge."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, Conflict, NotFound
from app.db.rls import system_context
from app.modules.devices import service as devices
from app.modules.fleet import repo
from app.modules.fleet.models import (
    FleetLine,
    FleetQuote,
    FleetQuoteLine,
    FleetRequest,
    Organization,
)
from app.modules.fleet.service import pure
from app.modules.fleet.service.inventory import owner_ref
from app.modules.fleet.service.organisations import require

BOARD_VIEWS = ("open", "answered", "won")


@dataclass(frozen=True)
class Shop:
    business_id: UUID
    district_id: UUID | None
    category_ids: tuple[UUID, ...]


@dataclass(frozen=True)
class Line:
    row: FleetLine
    brand: str | None
    model_name: str | None


@dataclass(frozen=True)
class Quote:
    row: FleetQuote
    amounts: dict[UUID, int | None]


@dataclass
class RequestView:
    row: FleetRequest
    organisation: Organization
    lines: list[Line] = field(default_factory=list)
    quotes: list[Quote] = field(default_factory=list)


@dataclass(frozen=True)
class Board:
    items: list[RequestView]
    next_cursor: str | None


@dataclass(frozen=True)
class Item:
    device_id: UUID
    problem: str


async def _views(session: AsyncSession, rows: list[FleetRequest]) -> list[RequestView]:
    """Caller holds the system context."""
    ids = [r.id for r in rows]
    orgs = await repo.organisations_by_id(session, [r.organization_id for r in rows])
    lines = await repo.lines_of(session, ids)
    named = await devices.models_of(session, [line.device_id for line in lines])
    quotes = await repo.quotes_of(session, ids)
    priced = await repo.quote_lines(session, [q.id for q in quotes])
    out = []
    for row in rows:
        out.append(
            RequestView(
                row=row,
                organisation=orgs[row.organization_id],
                lines=[
                    Line(line, *named.get(line.device_id, (None, None)))
                    for line in lines
                    if line.request_id == row.id
                ],
                quotes=[
                    Quote(q, {p.line_id: p.amount for p in priced if p.quote_id == q.id})
                    for q in quotes
                    if q.request_id == row.id
                ],
            )
        )
    return out


async def organisation_of(session: AsyncSession, request_id: UUID) -> UUID:
    async with system_context(session):
        row = await repo.request(session, request_id)
    if row is None:
        raise NotFound("fleet.request_not_found")
    return row.organization_id


async def create_request(
    session: AsyncSession,
    *,
    organisation_id: UUID,
    user_id: UUID,
    title: str,
    note: str,
    district_id: UUID | None,
    items: list[Item],
    now: datetime,
) -> FleetRequest:
    org, _ = await require(session, organisation_id, user_id, *pure.WRITERS, lock=True)
    limits = pure.request_limits(org.verified_at is not None)
    ids = [i.device_id for i in items]
    if len(set(ids)) != len(ids):
        raise AppError("fleet.line_repeated", status=422, title="A device is listed twice")
    if len(ids) > limits.lines:
        raise AppError("fleet.too_many_lines", status=422, title="Too many devices")
    async with system_context(session):
        if await repo.live_request_count(session, org.id) >= limits.requests:
            raise AppError("fleet.too_many_requests", status=422, title="Finish one first")
        holding = await devices.holdings(session, ids, now=now)
        for device_id in ids:
            held = holding.get(device_id)
            if held is None or held.owner_ref != owner_ref(org.id) or not held.active:
                raise NotFound("device.not_found")
            if held.transfer_pending:
                raise Conflict("fleet.device_leaving")
        if await repo.devices_in_live_requests(session, ids):
            raise Conflict("fleet.device_in_request")
        row = FleetRequest(
            organization_id=org.id,
            district_id=district_id or org.district_id,
            title=title,
            note=note,
            status="open",
            created_by_user_id=user_id,
            expires_at=now + pure.REQUEST_OPEN_FOR,
            created_at=now,
        )
        session.add(row)
        await session.flush()
        meta = await repo.fleet_devices(session, org.id)
        categories = await devices.categories_of(session, ids)
        for item in items:
            found = meta.get(item.device_id)
            session.add(
                FleetLine(
                    request_id=row.id,
                    device_id=item.device_id,
                    department_id=found.department_id if found else None,
                    category_id=categories[item.device_id],
                    problem=item.problem,
                    status="pending",
                )
            )
        await session.flush()
    return row


async def my_requests(
    session: AsyncSession,
    *,
    organisation_id: UUID,
    user_id: UUID,
    before: UUID | None,
    limit: int,
) -> Board:
    await require(session, organisation_id, user_id)
    async with system_context(session):
        rows = await repo.requests_of(session, organisation_id, before=before, limit=limit)
        items = await _views(session, rows)
    return Board(items, str(rows[-1].id) if len(rows) == limit else None)


async def _request(
    session: AsyncSession, organisation_id: UUID, request_id: UUID, *, lock: bool = False
) -> FleetRequest:
    row = await repo.request(session, request_id, lock=lock)
    if row is None or row.organization_id != organisation_id:
        raise NotFound("fleet.request_not_found")
    return row


async def request_view(
    session: AsyncSession, *, organisation_id: UUID, user_id: UUID, request_id: UUID
) -> RequestView:
    await require(session, organisation_id, user_id)
    async with system_context(session):
        row = await _request(session, organisation_id, request_id)
        return (await _views(session, [row]))[0]


async def cancel_request(
    session: AsyncSession,
    *,
    organisation_id: UUID,
    user_id: UUID,
    request_id: UUID,
    now: datetime,
) -> list[UUID]:
    """Returns the shops to tell. Before any work is reported the request is called off. After
    that only the devices still waiting can be stopped: what was reported stays on the record,
    so a shop that goes quiet cannot hold the organisation's devices for ever."""
    await require(session, organisation_id, user_id, *pure.WRITERS)
    async with system_context(session):
        row = await _request(session, organisation_id, request_id, lock=True)
        if row.status not in repo.LIVE_REQUEST:
            raise Conflict("fleet.wrong_state")
        lines = await repo.lines_of(session, [row.id])
        reported = any(line.done_at is not None for line in lines)
        if reported and not any(line.status == "pending" for line in lines):
            raise Conflict("fleet.work_started")
        for line in lines:
            if line.status == "pending":
                line.status = "cancelled"
        if reported:
            shop = (await _accepted(session, row)).business_id
            _finish_if_done(row, lines, now)
            return [shop]
        told = []
        for quote in await repo.quotes_of(session, [row.id]):
            if quote.status in ("offered", "accepted"):
                told.append(quote.business_id)
                quote.status = "declined"
        row.status, row.closed_at = "cancelled", now
    return told


async def award(
    session: AsyncSession,
    *,
    organisation_id: UUID,
    user_id: UUID,
    request_id: UUID,
    quote_id: UUID,
    now: datetime,
) -> tuple[UUID, list[UUID]]:
    """(chosen shop, shops that lost). Devices the chosen shop did not price drop out."""
    await require(session, organisation_id, user_id, *pure.WRITERS, writing=True)
    async with system_context(session):
        row = await _request(session, organisation_id, request_id, lock=True)
        if row.status != "open" or row.expires_at <= now:
            raise Conflict("fleet.wrong_state")
        quotes = await repo.quotes_of(session, [row.id])
        chosen = next((q for q in quotes if q.id == quote_id and q.status == "offered"), None)
        if chosen is None:
            raise NotFound("fleet.quote_not_found")
        lost = []
        for quote in quotes:
            if quote.status == "offered":
                quote.status = "accepted" if quote.id == chosen.id else "declined"
                if quote.id != chosen.id:
                    lost.append(quote.business_id)
        priced = {
            p.line_id for p in await repo.quote_lines(session, [chosen.id]) if p.amount is not None
        }
        for line in await repo.lines_of(session, [row.id]):
            if line.id not in priced:
                line.status = "cancelled"
        row.status, row.accepted_quote_id, row.awarded_at = "awarded", chosen.id, now
    return chosen.business_id, lost


# --- shops ----------------------------------------------------------------------------------


def _fits(shop: Shop, row: FleetRequest, lines: list[FleetLine]) -> bool:
    return row.district_id == shop.district_id and any(
        line.category_id in shop.category_ids for line in lines
    )


async def board(
    session: AsyncSession,
    shop: Shop,
    *,
    view: str,
    before: UUID | None,
    limit: int,
    now: datetime,
) -> Board:
    async with system_context(session):
        stmt = select(FleetRequest)
        if view == "open":
            stmt = stmt.where(
                FleetRequest.status == "open",
                FleetRequest.expires_at > now,
                FleetRequest.district_id == shop.district_id,
                FleetRequest.id.in_(
                    select(FleetLine.request_id).where(FleetLine.category_id.in_(shop.category_ids))
                ),
            )
        else:
            mine = select(FleetQuote.request_id).where(FleetQuote.business_id == shop.business_id)
            mine = mine.where(
                FleetQuote.status == "accepted"
                if view == "won"
                else FleetQuote.status != "withdrawn"
            )
            stmt = stmt.where(FleetRequest.id.in_(mine))
        if before:
            stmt = stmt.where(FleetRequest.id < before)
        rows = list(
            (await session.execute(stmt.order_by(FleetRequest.id.desc()).limit(limit))).scalars()
        )
        items = [_for_shop(v, shop.business_id) for v in await _views(session, rows)]
    return Board(items, str(rows[-1].id) if len(rows) == limit else None)


def _for_shop(view: RequestView, business_id: UUID) -> RequestView:
    """A shop sees its own quote and nobody else's."""
    view.quotes = [q for q in view.quotes if q.row.business_id == business_id]
    return view


async def shop_view(
    session: AsyncSession, shop: Shop, request_id: UUID, *, now: datetime
) -> RequestView:
    async with system_context(session):
        row = await repo.request(session, request_id)
        if row is None:
            raise NotFound("fleet.request_not_found")
        view = (await _views(session, [row]))[0]
    mine = [
        q
        for q in view.quotes
        if q.row.business_id == shop.business_id and q.row.status != "withdrawn"
    ]
    open_to_me = (
        row.status == "open"
        and row.expires_at > now
        and _fits(shop, row, [line.row for line in view.lines])
    )
    if not mine and not open_to_me:
        raise NotFound("fleet.request_not_found")
    return _for_shop(view, shop.business_id)


async def offer_quote(
    session: AsyncSession,
    shop: Shop,
    *,
    request_id: UUID,
    user_id: UUID,
    amounts: Mapping[UUID, int | None],
    days: int,
    warranty_days: int,
    note: str,
    now: datetime,
) -> tuple[FleetQuote, bool]:
    """Every device is answered: a price, or no price when the shop will not take it on.
    Returns (quote, whether this shop had not quoted before)."""
    async with system_context(session):
        row = await repo.request(session, request_id, lock=True)
        if row is None:
            raise NotFound("fleet.request_not_found")
        lines = await repo.lines_of(session, [row.id])
        if not _fits(shop, row, lines):
            raise NotFound("fleet.request_not_found")
        if row.status != "open" or row.expires_at <= now:
            raise Conflict("fleet.wrong_state")
        if await repo.member(session, row.organization_id, user_id):
            raise Conflict("fleet.own_request")
        if set(amounts) != {line.id for line in lines}:
            raise AppError("fleet.quote_incomplete", status=422, title="Answer every device")
        total = sum(a for a in amounts.values() if a)
        if not total:
            raise AppError("fleet.quote_empty", status=422, title="Price at least one device")
        if total > pure.MAX_AMOUNT:
            raise AppError("fleet.quote_too_large", status=422, title="Check the amounts")
        quote = await repo.quote_of_shop(session, row.id, shop.business_id)
        created = quote is None
        if quote is None:
            quote = FleetQuote(business_id=shop.business_id, request_id=row.id, created_at=now)
            session.add(quote)
        quote.total, quote.days, quote.warranty_days = total, days, warranty_days
        quote.note, quote.status, quote.created_by_user_id = note, "offered", user_id
        await session.flush()
        existing = {p.line_id: p for p in await repo.quote_lines(session, [quote.id])}
        for line_id, amount in amounts.items():
            priced = existing.get(line_id)
            if priced is None:
                session.add(
                    FleetQuoteLine(
                        quote_id=quote.id, line_id=line_id, amount=amount, created_at=now
                    )
                )
            else:
                priced.amount = amount
    return quote, created


async def withdraw_quote(session: AsyncSession, business_id: UUID, request_id: UUID) -> None:
    async with system_context(session):
        row = await repo.request(session, request_id, lock=True)
        quote = await repo.quote_of_shop(session, request_id, business_id)
        if row is None or quote is None or quote.status != "offered":
            raise NotFound("fleet.quote_not_found")
        if row.status != "open":
            raise Conflict("fleet.wrong_state")
        quote.status = "withdrawn"


def _finish_if_done(row: FleetRequest, lines: list[FleetLine], now: datetime) -> bool:
    if row.status != "awarded" or any(line.status in ("pending", "done") for line in lines):
        return False
    row.status, row.closed_at = "completed", now
    return True


async def mark_line(
    session: AsyncSession,
    *,
    business_id: UUID,
    request_id: UUID,
    line_id: UUID,
    done: bool,
    note: str,
    now: datetime,
) -> tuple[FleetRequest, bool]:
    """The chosen shop reports one device. Returns (request, whether that completed it)."""
    async with system_context(session):
        row = await repo.request(session, request_id, lock=True)
        quote = await repo.quote_of_shop(session, request_id, business_id)
        if row is None or quote is None or quote.status != "accepted":
            raise NotFound("fleet.request_not_found")
        lines = await repo.lines_of(session, [row.id])
        line = next((x for x in lines if x.id == line_id), None)
        if line is None:
            raise NotFound("fleet.line_not_found")
        if row.status != "awarded" or line.status != "pending":
            raise Conflict("fleet.wrong_state")
        line.status = "done" if done else "unrepairable"
        line.shop_note, line.done_at = note, now
        completed = _finish_if_done(row, lines, now)
    return row, completed


@dataclass(frozen=True)
class Work:
    """One confirmed device, for its Passport."""

    line_id: UUID
    device_id: UUID
    business_id: UUID
    warranty_days: int
    done_at: datetime
    by_org: bool


async def _accepted(session: AsyncSession, row: FleetRequest) -> FleetQuote:
    assert row.accepted_quote_id is not None
    quote = await session.get(FleetQuote, row.accepted_quote_id)
    assert quote is not None
    return quote


def _confirm(line: FleetLine, quote: FleetQuote, *, by_org: bool, now: datetime) -> Work:
    line.status, line.confirmed_at, line.confirmed_by_org = "confirmed", now, by_org
    return Work(
        line.id,
        line.device_id,
        quote.business_id,
        quote.warranty_days,
        line.done_at or now,
        by_org,
    )


async def confirm_lines(
    session: AsyncSession,
    *,
    organisation_id: UUID,
    user_id: UUID,
    request_id: UUID,
    line_ids: list[UUID],
    agree: bool,
    now: datetime,
) -> tuple[list[Work], UUID, bool]:
    """The organisation checks what was reported done. Disagreeing sends it back to the shop.
    Returns (confirmed work, the shop, whether the request is now complete)."""
    await require(session, organisation_id, user_id, *pure.WRITERS)
    async with system_context(session):
        row = await _request(session, organisation_id, request_id, lock=True)
        if row.status not in ("awarded", "completed"):
            raise Conflict("fleet.wrong_state")
        quote = await _accepted(session, row)
        lines = await repo.lines_of(session, [row.id])
        chosen = [x for x in lines if x.id in set(line_ids)]
        if len(chosen) != len(set(line_ids)) or any(x.status != "done" for x in chosen):
            raise Conflict("fleet.wrong_state")
        work: list[Work] = []
        for line in chosen:
            if agree:
                work.append(_confirm(line, quote, by_org=True, now=now))
            else:
                # `done_at` stays: it records that the shop did report this one.
                line.status = "pending"
        completed = _finish_if_done(row, lines, now)
    return work, quote.business_id, completed


@dataclass(frozen=True)
class Due:
    request: FleetRequest
    outcome: str  # "expired" or "confirmed"
    shops: list[UUID]
    work: list[Work]


async def due(session: AsyncSession, *, now: datetime) -> list[Due]:
    """Close what ran out of time: unanswered requests, and work nobody objected to."""
    out: list[Due] = []
    async with system_context(session):
        expired = (
            await session.execute(
                select(FleetRequest)
                .where(FleetRequest.status == "open", FleetRequest.expires_at <= now)
                .order_by(FleetRequest.id)
                .limit(100)
                .with_for_update(skip_locked=True)
            )
        ).scalars()
        for row in list(expired):
            shops = []
            for quote in await repo.quotes_of(session, [row.id]):
                if quote.status == "offered":
                    quote.status = "declined"
                    shops.append(quote.business_id)
            for line in await repo.lines_of(session, [row.id]):
                line.status = "cancelled"
            row.status, row.closed_at = "expired", now
            out.append(Due(row, "expired", shops, []))

        waiting = (
            await session.execute(
                select(FleetRequest)
                .where(
                    FleetRequest.status.in_(("awarded", "completed")),
                    FleetRequest.id.in_(
                        select(FleetLine.request_id).where(
                            FleetLine.status == "done",
                            FleetLine.done_at <= now - pure.CONFIRM_WITHIN,
                        )
                    ),
                )
                .order_by(FleetRequest.id)
                .limit(100)
                .with_for_update(skip_locked=True)
            )
        ).scalars()
        for row in list(waiting):
            quote = await _accepted(session, row)
            lines = await repo.lines_of(session, [row.id])
            work = [
                _confirm(x, quote, by_org=False, now=now)
                for x in lines
                if x.status == "done" and x.done_at and x.done_at <= now - pure.CONFIRM_WITHIN
            ]
            _finish_if_done(row, lines, now)
            out.append(Due(row, "confirmed", [quote.business_id], work))
    return out
