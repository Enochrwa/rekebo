"""Second-Life facade (Sprint 19, ADR-0038).

The caller has already proven membership (or a staff permission). Writes and public reads happen
here inside the system context; every shop function takes the acting shop explicitly and checks
that the listing belongs to it. What a device's Passport says (who holds it, whether a sale was
taken up) comes from the devices facade.
"""

from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, Conflict, NotFound
from app.db.rls import system_context
from app.db.uuid7 import uuid7
from app.modules.catalog import service as catalog
from app.modules.devices import service as devices
from app.modules.marketplace import repo
from app.modules.marketplace.models import (
    LISTING_STATUSES,
    REPORT_REASONS,
    DeviceListing,
    ListingReport,
)
from app.modules.marketplace.service import tradein, valuation
from app.modules.marketplace.service.grading import (
    GRADES,
    Checks,
    overstates,
    supported_grade,
)
from app.modules.media import service as media

PHOTO_PURPOSE = "listing_photo"
MAX_PHOTOS = 8
MIN_PHOTOS = 2
MAX_OPEN = 200
LIVE_FOR = timedelta(days=30)  # unconfirmed this long: buyers no longer see it
REMIND_AFTER = timedelta(days=21)
REPORTS_TO_HIDE = 3
SALES_GATE = 200  # Stage 5: verified used-device sales (PRD §4)

__all__ = [
    "GRADES",
    "LISTING_STATUSES",
    "MAX_PHOTOS",
    "MIN_PHOTOS",
    "REPORT_REASONS",
    "SALES_GATE",
    "Checks",
    "DeviceListing",
    "ListingFields",
    "supported_grade",
    "tradein",
    "valuation",
]


@dataclass(frozen=True)
class ListingFields:
    category_id: UUID
    title: str
    price: int
    declared_grade: str
    checks: Checks
    description: str = ""
    defects: str = ""
    parts_replaced: str = ""
    warranty_days: int = 0
    device_model_id: UUID | None = None
    device_id: UUID | None = None
    photo_ids: tuple[UUID, ...] = field(default=())


def is_current(row: DeviceListing, now: datetime) -> bool:
    return row.confirmed_at is not None and row.confirmed_at > now - LIVE_FOR


def expires_at(row: DeviceListing) -> datetime | None:
    return row.confirmed_at + LIVE_FOR if row.confirmed_at else None


def checks_of(data: dict[str, Any]) -> Checks:
    return Checks(**data)


# --- writing ----------------------------------------------------------------------------------


async def _check(
    session: AsyncSession,
    data: ListingFields,
    *,
    user_id: UUID,
    kept_photos: set[UUID],
) -> None:
    (category,) = await catalog.require_active(session, [data.category_id])
    if category.kind != "device":
        raise AppError("listing.category_invalid", status=422, title="Choose a kind of device")
    if overstates(data.declared_grade, data.checks):
        raise AppError(
            "listing.grade_too_high",
            status=422,
            title="The answers do not support this grade",
            extra={"supported_grade": supported_grade(data.checks)},
        )
    if data.declared_grade == "d" and not data.defects:
        raise AppError("listing.defects_required", status=422, title="Say what is wrong")
    if len(set(data.photo_ids)) != len(data.photo_ids) or len(data.photo_ids) > MAX_PHOTOS:
        raise AppError("listing.too_many_photos", status=422, title="Too many photos")
    # Photos already on the listing stay even when a colleague uploaded them.
    new = [p for p in data.photo_ids if p not in kept_photos]
    if new:
        await media.ready_owned_assets(session, ids=new, user_id=user_id, purposes={PHOTO_PURPOSE})


async def _resolve_device(
    session: AsyncSession,
    data: ListingFields,
    *,
    owner_ref: str,
    row: DeviceListing,
) -> None:
    """Link (or unlink) the Passport. Only the person holding the device may link it."""
    if data.device_id is None:
        row.device_id, row.device_owner_ref = None, None
        row.category_id, row.device_model_id = data.category_id, data.device_model_id
        if data.device_model_id:
            found = await devices.models_by_ids(session, [data.device_model_id])
            # Values are compared per model, so a model of another kind of device is refused.
            if not found or found[0].category_id != data.category_id:
                raise AppError("device.model_invalid", status=422, title="Unknown device model")
        return
    if data.device_id != row.device_id:
        device, _ = await devices.get_mine(session, owner_ref, data.device_id)
        if device.status != "active":
            raise Conflict("device.not_active")
        row.device_id, row.device_owner_ref = device.id, owner_ref
        row.category_id, row.device_model_id = device.category_id, device.model_id
    # else: a colleague editing the listing keeps the link as it is.


def _assign(row: DeviceListing, data: ListingFields) -> None:
    row.title, row.description, row.price = data.title, data.description, data.price
    row.declared_grade, row.declared_checks = data.declared_grade, asdict(data.checks)
    row.defects, row.parts_replaced = data.defects, data.parts_replaced
    row.warranty_days, row.photo_ids = data.warranty_days, list(data.photo_ids)


def _clear_inspection(row: DeviceListing) -> None:
    row.inspection_checks, row.inspected_grade = None, None
    row.inspected_at, row.inspected_by_user_id = None, None


async def _mine(
    session: AsyncSession, business_id: UUID, listing_id: UUID, *, lock: bool = True
) -> DeviceListing:
    row = await repo.get(session, listing_id, lock=lock)
    if row is None or row.business_id != business_id:
        raise NotFound("listing.not_found")
    return row


async def _save(session: AsyncSession, row: DeviceListing) -> DeviceListing:
    try:
        await session.flush()
    except IntegrityError as exc:
        if "uq_device_listings_device_published" not in str(exc.orig):
            raise
        raise Conflict("listing.device_already_listed") from exc
    await session.refresh(row)
    return row


async def create(
    session: AsyncSession,
    business_id: UUID,
    *,
    user_id: UUID,
    owner_ref: str,
    data: ListingFields,
) -> DeviceListing:
    async with system_context(session):
        await _check(session, data, user_id=user_id, kept_photos=set())
        if await repo.open_count(session, business_id) >= MAX_OPEN:
            raise AppError("listing.limit_reached", status=403, title="Listing limit reached")
        row = DeviceListing(id=uuid7(), business_id=business_id, created_by_user_id=user_id)
        row.status, row.currency = "draft", "RWF"
        _assign(row, data)
        await _resolve_device(session, data, owner_ref=owner_ref, row=row)
        session.add(row)
        return await _save(session, row)


async def update(
    session: AsyncSession,
    business_id: UUID,
    listing_id: UUID,
    *,
    user_id: UUID,
    owner_ref: str,
    data: ListingFields,
) -> DeviceListing:
    # One system context for the whole edit: the checks query the database, and an autoflush
    # of the half-edited row outside it would be refused by row security.
    async with system_context(session):
        row = await _mine(session, business_id, listing_id)
        if row.status not in ("draft", "published"):
            raise Conflict("listing.wrong_state")
        await _check(session, data, user_id=user_id, kept_photos=set(row.photo_ids))
        before = (row.declared_checks, row.declared_grade, row.device_id)
        _assign(row, data)
        await _resolve_device(session, data, owner_ref=owner_ref, row=row)
        # An inspection was of the device as then described: change that and it no longer stands.
        if before != (row.declared_checks, row.declared_grade, row.device_id):
            _clear_inspection(row)
        if row.status == "published":
            _require_complete(row)
        return await _save(session, row)


def _require_complete(row: DeviceListing) -> None:
    if len(row.photo_ids) < MIN_PHOTOS:
        raise AppError(
            "listing.photos_required",
            status=422,
            title="Add more photos",
            extra={"minimum": MIN_PHOTOS},
        )


async def _require_still_held(
    session: AsyncSession, row: DeviceListing, now: datetime, *, pending_ok: bool = False
) -> None:
    if row.device_id is None:
        return
    held = await devices.holdings(session, [row.device_id], now=now)
    found = held.get(row.device_id)
    if found is None or not found.active or found.owner_ref != row.device_owner_ref:
        raise Conflict("listing.device_moved")
    if found.transfer_pending and not pending_ok:
        raise Conflict("listing.transfer_pending")


async def publish(
    session: AsyncSession,
    business_id: UUID,
    listing_id: UUID,
    *,
    district_id: UUID | None,
    now: datetime,
) -> DeviceListing:
    async with system_context(session):
        row = await _mine(session, business_id, listing_id)
        if row.status not in ("draft", "withdrawn"):
            raise Conflict("listing.wrong_state")
    _require_complete(row)
    await _require_still_held(session, row, now)
    async with system_context(session):
        row.status, row.district_id = "published", district_id
        row.published_at, row.confirmed_at = now, now
        return await _save(session, row)


async def confirm(
    session: AsyncSession, business_id: UUID, listing_id: UUID, *, now: datetime
) -> DeviceListing:
    """ "It is still for sale": restarts the 30 days."""
    async with system_context(session):
        row = await _mine(session, business_id, listing_id)
        if row.status != "published":
            raise Conflict("listing.wrong_state")
    await _require_still_held(session, row, now)
    async with system_context(session):
        row.confirmed_at = now
        return await _save(session, row)


async def withdraw(session: AsyncSession, business_id: UUID, listing_id: UUID) -> DeviceListing:
    async with system_context(session):
        row = await _mine(session, business_id, listing_id)
        if row.status not in ("draft", "published"):
            raise Conflict("listing.wrong_state")
        row.status = "withdrawn"
        return await _save(session, row)


async def inspect(
    session: AsyncSession,
    business_id: UUID,
    listing_id: UUID,
    *,
    checks: Checks,
    user_id: UUID,
    now: datetime,
) -> DeviceListing:
    """A verified shop's own check. The result is whatever the answers support."""
    async with system_context(session):
        row = await _mine(session, business_id, listing_id)
        if row.status not in ("draft", "published"):
            raise Conflict("listing.wrong_state")
        row.inspection_checks = asdict(checks)
        row.inspected_grade = supported_grade(checks)
        row.inspected_at, row.inspected_by_user_id = now, user_id
        return await _save(session, row)


async def _new_code(
    session: AsyncSession,
    ctx: devices.DevicesContext,
    row: DeviceListing,
    *,
    owner_ref: str,
    now: datetime,
) -> str:
    if row.device_owner_ref != owner_ref:
        raise Conflict("listing.seller_must_hold")
    assert row.device_id is not None
    await _require_still_held(session, row, now, pending_ok=True)
    # Device rows are keyed to their owner; `start_transfer` checks `owner_ref` itself.
    async with system_context(session):
        transfer, code = await devices.start_transfer(
            session, ctx, owner_ref=owner_ref, device_id=row.device_id, now=now
        )
        row.transfer_id = transfer.id
    return code


async def mark_sold(
    session: AsyncSession,
    ctx: devices.DevicesContext,
    business_id: UUID,
    listing_id: UUID,
    *,
    owner_ref: str,
    now: datetime,
) -> tuple[DeviceListing, str | None]:
    """Closes the listing. With a Passport, also returns the hand-over code for the buyer: the
    sale counts as verified once someone else accepts it."""
    async with system_context(session):
        row = await _mine(session, business_id, listing_id)
        if row.status != "published":
            raise Conflict("listing.wrong_state")
    code = None
    if row.device_id is not None:
        if row.device_owner_ref != owner_ref:
            raise Conflict("listing.seller_must_hold")
        code = await _new_code(session, ctx, row, owner_ref=owner_ref, now=now)
    async with system_context(session):
        row.status, row.sold_at = "sold", now
        return await _save(session, row), code


async def reissue_code(
    session: AsyncSession,
    ctx: devices.DevicesContext,
    business_id: UUID,
    listing_id: UUID,
    *,
    owner_ref: str,
    now: datetime,
) -> str:
    """The buyer did not use the code in time."""
    async with system_context(session):
        row = await _mine(session, business_id, listing_id)
    if row.status != "sold" or row.device_id is None:
        raise Conflict("listing.wrong_state")
    if row.transfer_id and row.transfer_id in await devices.accepted_transfers(
        session, [row.transfer_id]
    ):
        raise Conflict("listing.sale_already_verified")
    return await _new_code(session, ctx, row, owner_ref=owner_ref, now=now)


# --- reading ----------------------------------------------------------------------------------


async def of_shop(
    session: AsyncSession,
    business_id: UUID,
    *,
    status: str | None,
    before: UUID | None,
    limit: int,
) -> list[DeviceListing]:
    async with system_context(session):
        return await repo.of_business(
            session, business_id, status=status, before=before, limit=limit
        )


async def one_of_shop(session: AsyncSession, business_id: UUID, listing_id: UUID) -> DeviceListing:
    async with system_context(session):
        return await _mine(session, business_id, listing_id, lock=False)


async def followed(
    session: AsyncSession,
    *,
    shop_ids: list[UUID],
    category_ids: list[UUID],
    model_ids: list[UUID],
    before: tuple[datetime, UUID] | None,
    limit: int,
    now: datetime,
) -> list[DeviceListing]:
    """Current listings from followed shops, kinds and models, newest first (S29-05)."""
    async with system_context(session):
        rows = await repo.followed(
            session,
            confirmed_after=now - LIVE_FOR,
            shop_ids=shop_ids,
            category_ids=category_ids,
            model_ids=model_ids,
            before=before,
            limit=limit * 2,  # some may be dropped below; keep the page full
        )
        return (await _still_held(session, rows, now))[:limit]


async def browse(
    session: AsyncSession,
    *,
    now: datetime,
    category_id: UUID | None,
    district_id: UUID | None,
    grades: tuple[str, ...],
    max_price: int | None,
    q: str | None,
    inspected_only: bool,
    before: UUID | None,
    limit: int,
) -> tuple[list[DeviceListing], UUID | None]:
    """A page of what buyers may see, and where the next page starts."""
    async with system_context(session):
        rows = await repo.browse(
            session,
            confirmed_after=now - LIVE_FOR,
            category_id=category_id,
            district_id=district_id,
            grades=grades,
            max_price=max_price,
            q=q,
            inspected_only=inspected_only,
            before=before,
            limit=limit,
        )
    after = rows[-1].id if len(rows) == limit else None
    return await _still_held(session, rows, now), after


async def _still_held(
    session: AsyncSession, rows: list[DeviceListing], now: datetime
) -> list[DeviceListing]:
    ids = [r.device_id for r in rows if r.device_id]
    held = await devices.holdings(session, ids, now=now) if ids else {}
    out = []
    for row in rows:
        if row.device_id:
            found = held.get(row.device_id)
            if found is None or not found.active or found.owner_ref != row.device_owner_ref:
                continue
        out.append(row)
    return out


async def public_one(session: AsyncSession, listing_id: UUID, *, now: datetime) -> DeviceListing:
    async with system_context(session):
        row = await repo.get(session, listing_id)
    if (
        row is None
        or row.status != "published"
        or row.hidden_at is not None
        or not is_current(row, now)
        or not await _still_held(session, [row], now)
    ):
        raise NotFound("listing.not_found")
    return row


async def listing_brief(
    session: AsyncSession, listing_id: UUID, *, now: datetime
) -> tuple[DeviceListing, bool] | None:
    """A listing someone is upgrading towards, and whether it can still be bought."""
    async with system_context(session):
        row = await repo.get(session, listing_id)
    if row is None:
        return None
    available = (
        row.status == "published"
        and row.hidden_at is None
        and is_current(row, now)
        and bool(await _still_held(session, [row], now))
    )
    return row, available


async def open_reports(session: AsyncSession, ids: list[UUID]) -> dict[UUID, list[str]]:
    if not ids:
        return {}
    async with system_context(session):
        return await repo.open_reports(session, ids)


# --- reports and moderation -------------------------------------------------------------------


async def report(
    session: AsyncSession, listing_id: UUID, *, user_id: UUID, reason: str, now: datetime
) -> tuple[DeviceListing, bool]:
    """One open report per person. Returns True when this one hid the listing."""
    row = await public_one(session, listing_id, now=now)
    async with system_context(session):
        session.add(
            ListingReport(
                id=uuid7(),
                business_id=row.business_id,
                listing_id=row.id,
                reporter_user_id=user_id,
                reason=reason,
            )
        )
        try:
            await session.flush()
        except IntegrityError as exc:
            if "uq_listing_reports_open" not in str(exc.orig):
                raise
            raise Conflict("listing.already_reported") from exc
        open_now = (await repo.open_reports(session, [row.id])).get(row.id, [])
        hid = len(open_now) >= REPORTS_TO_HIDE and row.hidden_at is None
        if hid:
            row.hidden_at, row.hidden_reason = now, "reports"
            await session.flush()
    return row, hid


async def moderation_queue(
    session: AsyncSession, *, state: str, before: UUID | None, limit: int
) -> list[DeviceListing]:
    async with system_context(session):
        return await repo.moderation_queue(session, state=state, before=before, limit=limit)


async def moderate(
    session: AsyncSession, listing_id: UUID, *, action: str, now: datetime
) -> DeviceListing:
    """`hide` takes it down; `restore` puts it back and closes the open reports."""
    async with system_context(session):
        row = await repo.get(session, listing_id, lock=True)
        if row is None:
            raise NotFound("listing.not_found")
        if action == "hide":
            row.hidden_at, row.hidden_reason = row.hidden_at or now, "staff"
        else:
            row.hidden_at, row.hidden_reason = None, None
        await repo.resolve_reports(session, row.id, now)
        return await _save(session, row)


async def verified_among(session: AsyncSession, rows: list[DeviceListing]) -> set[UUID]:
    """Sold listings whose Passport hand-over the buyer has accepted."""
    ids = [r.transfer_id for r in rows if r.status == "sold" and r.transfer_id]
    accepted = await devices.accepted_transfers(session, ids) if ids else set()
    return {r.id for r in rows if r.transfer_id in accepted}


@dataclass(frozen=True)
class SalesNumbers:
    published: int
    sold: int
    verified_sales: int


async def numbers(session: AsyncSession) -> SalesNumbers:
    async with system_context(session):
        published, sold = await repo.counts(session)
        ids = await repo.sold_transfer_ids(session)
    verified = len(await devices.accepted_transfers(session, ids)) if ids else 0
    return SalesNumbers(published, sold, verified)


async def quiet_shops(session: AsyncSession, *, now: datetime) -> list[tuple[UUID, int]]:
    """Shops with listings about to drop out of sight. Requires the system context."""
    return await repo.quiet(session, confirmed_before=now - REMIND_AFTER)


# --- the value tracker ------------------------------------------------------------------------


async def price_observations(
    session: AsyncSession, model_id: UUID, *, now: datetime, exclude_device: UUID | None = None
) -> list[valuation.Observation]:
    """Every price seen for this model. No ids of people; the caller only publishes ranges."""
    since = now - valuation.WINDOW - timedelta(days=31 * valuation.HISTORY_MONTHS)
    async with system_context(session):
        listings = await repo.priced_listings(
            session, model_id, since=since, fresh_after=now - LIVE_FOR
        )
        trades = await repo.completed_trade_ins(session, model_id, since=since)
    verified = await verified_among(session, listings)
    out = []
    for row in listings:
        if exclude_device and row.device_id == exclude_device:
            continue
        if row.status == "sold":
            kind: valuation.Kind = "verified_sale" if row.id in verified else "sale"
            at = row.sold_at
        else:
            kind, at = "asking", row.published_at
        if at is not None:
            grade = row.inspected_grade or row.declared_grade
            out.append(valuation.Observation(row.price, row.business_id, kind, grade, at))
    out += [
        valuation.Observation(o.amount, o.business_id, "trade", t.grade, t.completed_at)
        for t, o in trades
        if t.completed_at is not None and not (exclude_device and t.device_id == exclude_device)
    ]
    return out
