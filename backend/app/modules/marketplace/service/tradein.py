"""Trade-in and upgrade (Sprint 20, ADR-0039).

A person asks shops what they would pay for a device they hold. Shops answer with an offer, the
person picks one, and the device changes hands through the Passport's own one-time code. No money
moves through Rekebo and no name or phone number is given to a shop.

As elsewhere in this module, callers prove identity and membership first; every function takes the
acting person or shop and checks the row belongs to them.
"""

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, Conflict, NotFound, TooManyRequests
from app.db.rls import system_context
from app.db.uuid7 import uuid7
from app.modules.devices import service as devices
from app.modules.marketplace import repo
from app.modules.marketplace.models import TradeIn, TradeInOffer
from app.modules.marketplace.service.grading import Checks, supported_grade

OPEN_FOR = timedelta(days=14)
HANDOVER_WITHIN = timedelta(days=7)
MAX_LIVE = 3
MAX_PER_DAY = 10
MAX_OFFERS = 10
MAX_AMOUNT = 50_000_000


@dataclass(frozen=True)
class NewTradeIn:
    device_id: UUID
    district_id: UUID
    checks: Checks
    note: str = ""
    target_listing_id: UUID | None = None


@dataclass(frozen=True)
class Shop:
    """What the caller knows about the acting shop (businesses is not imported here)."""

    business_id: UUID
    district_id: UUID | None
    category_ids: tuple[UUID, ...]


async def create(
    session: AsyncSession, *, user_id: UUID, owner_ref: str, data: NewTradeIn, now: datetime
) -> TradeIn:
    async with system_context(session):
        device, _ = await devices.get_mine(session, owner_ref, data.device_id)
        if device.status != "active":
            raise Conflict("device.not_active")
        if await devices.pending_transfer(session, owner_ref, device.id, now=now):
            raise Conflict("tradein.transfer_pending")
        live, recent = await repo.trade_in_counts(session, owner_ref, since=now - timedelta(days=1))
        if live >= MAX_LIVE:
            raise AppError("tradein.limit_reached", status=422, title="Finish a trade-in first")
        if recent >= MAX_PER_DAY:
            raise TooManyRequests("tradein.daily_limit", retry_after=3600)
        row = TradeIn(
            id=uuid7(),
            owner_ref=owner_ref,
            user_id=user_id,
            device_id=device.id,
            category_id=device.category_id,
            device_model_id=device.model_id,
            district_id=data.district_id,
            checks=asdict(data.checks),
            grade=supported_grade(data.checks),
            note=data.note,
            target_listing_id=data.target_listing_id,
            status="open",
            expires_at=now + OPEN_FOR,
        )
        session.add(row)
        try:
            await session.flush()
        except IntegrityError as exc:
            if "uq_trade_ins_device_live" not in str(exc.orig):
                raise
            raise Conflict("tradein.already_open") from exc
        await session.refresh(row)
    return row


# --- reading ----------------------------------------------------------------------------------


async def mine(
    session: AsyncSession, owner_ref: str, *, before: UUID | None, limit: int
) -> list[TradeIn]:
    async with system_context(session):
        return await repo.trade_ins_of(session, owner_ref, before=before, limit=limit)


async def _owned(session: AsyncSession, owner_ref: str, trade_in_id: UUID) -> TradeIn:
    row = await repo.trade_in(session, trade_in_id, lock=True)
    if row is None or row.owner_ref != owner_ref:
        raise NotFound("tradein.not_found")
    return row


async def one_of_mine(session: AsyncSession, owner_ref: str, trade_in_id: UUID) -> TradeIn:
    async with system_context(session):
        return await _owned(session, owner_ref, trade_in_id)


async def offers(session: AsyncSession, ids: list[UUID]) -> dict[UUID, list[TradeInOffer]]:
    out: dict[UUID, list[TradeInOffer]] = {}
    if not ids:
        return out
    async with system_context(session):
        for offer in await repo.offers_of(session, ids):
            out.setdefault(offer.trade_in_id, []).append(offer)
    return out


async def for_shop(
    session: AsyncSession,
    shop: Shop,
    *,
    view: str,
    now: datetime,
    before: UUID | None,
    limit: int,
) -> list[TradeIn]:
    async with system_context(session):
        if view == "answered":
            return await repo.answered_by(session, shop.business_id, before=before, limit=limit)
        return await repo.board(
            session,
            district_id=shop.district_id,
            category_ids=list(shop.category_ids),
            listing_ids_of=shop.business_id,
            now=now,
            before=before,
            limit=limit,
        )


async def _visible(session: AsyncSession, shop: Shop, row: TradeIn) -> TradeInOffer | None:
    """The shop's own latest offer, or NotFound when this shop has no business seeing `row`."""
    own = [
        o
        for o in await repo.offers_of(session, [row.id])
        if o.business_id == shop.business_id and o.status != "withdrawn"
    ]
    if own:
        return own[-1]
    if row.status == "open":
        if row.target_listing_id:
            target = await repo.get(session, row.target_listing_id)
            if target and target.business_id == shop.business_id:
                return None
        elif row.district_id == shop.district_id and row.category_id in shop.category_ids:
            return None
    raise NotFound("tradein.not_found")


async def one_for_shop(session: AsyncSession, shop: Shop, trade_in_id: UUID) -> TradeIn:
    async with system_context(session):
        row = await repo.trade_in(session, trade_in_id)
        if row is None:
            raise NotFound("tradein.not_found")
        await _visible(session, shop, row)
    return row


# --- shop actions -----------------------------------------------------------------------------


async def _for_offer(
    session: AsyncSession, shop: Shop, trade_in_id: UUID, user_id: UUID, now: datetime
) -> tuple[TradeIn, TradeInOffer | None]:
    row = await repo.trade_in(session, trade_in_id, lock=True)
    if row is None:
        raise NotFound("tradein.not_found")
    own = await _visible(session, shop, row)
    if row.status != "open" or row.expires_at <= now:
        raise Conflict("tradein.wrong_state")
    if row.user_id == user_id:
        raise Conflict("tradein.own")
    return row, own


async def make_offer(
    session: AsyncSession,
    shop: Shop,
    trade_in_id: UUID,
    *,
    amount: int,
    note: str,
    user_id: UUID,
    now: datetime,
) -> tuple[TradeIn, bool]:
    """One live offer per shop: a second call changes it. True when it is new."""
    async with system_context(session):
        row, own = await _for_offer(session, shop, trade_in_id, user_id, now)
        if own is not None and own.status == "offered":
            own.amount, own.note, own.created_by_user_id = amount, note, user_id
            return row, False
        live = [o for o in await repo.offers_of(session, [row.id]) if o.status == "offered"]
        if len(live) >= MAX_OFFERS:
            raise Conflict("tradein.enough_offers")
        session.add(
            TradeInOffer(
                id=uuid7(),
                business_id=shop.business_id,
                trade_in_id=row.id,
                created_by_user_id=user_id,
                amount=amount,
                note=note,
                status="offered",
            )
        )
    return row, True


async def withdraw_offer(session: AsyncSession, shop: Shop, trade_in_id: UUID) -> TradeIn:
    async with system_context(session):
        row = await repo.trade_in(session, trade_in_id, lock=True)
        if row is None:
            raise NotFound("tradein.not_found")
        own = await _visible(session, shop, row)
        if own is None or own.status != "offered" or row.status != "open":
            raise Conflict("tradein.wrong_state")
        own.status = "withdrawn"
    return row


async def _accepted_offer(session: AsyncSession, row: TradeIn) -> TradeInOffer:
    for offer in await repo.offers_of(session, [row.id]):
        if offer.id == row.accepted_offer_id:
            return offer
    raise Conflict("tradein.wrong_state")


async def _won_by(
    session: AsyncSession, business_id: UUID, trade_in_id: UUID
) -> tuple[TradeIn, TradeInOffer]:
    row = await repo.trade_in(session, trade_in_id, lock=True)
    if row is None:
        raise NotFound("tradein.not_found")
    offers_ = await repo.offers_of(session, [row.id])
    if not any(o.business_id == business_id for o in offers_):
        raise NotFound("tradein.not_found")
    offer = next((o for o in offers_ if o.id == row.accepted_offer_id), None)
    if row.status != "accepted" or offer is None or offer.business_id != business_id:
        raise Conflict("tradein.wrong_state")
    return row, offer


async def revise(
    session: AsyncSession, business_id: UUID, trade_in_id: UUID, *, amount: int, note: str
) -> TradeIn:
    """After looking at the device. Nothing changes until the owner agrees."""
    async with system_context(session):
        row, offer = await _won_by(session, business_id, trade_in_id)
        if amount == offer.amount:
            raise AppError("tradein.same_amount", status=422, title="That is the same amount")
        offer.revised_amount, offer.revision_note = amount, note
    return row


async def complete(
    session: AsyncSession,
    ctx: devices.DevicesContext,
    business_id: UUID,
    trade_in_id: UUID,
    *,
    code: str,
    owner_ref: str,
    user_id: UUID,
    now: datetime,
) -> TradeIn:
    """The member of staff enters the owner's hand-over code and takes over the device."""
    async with system_context(session):
        row, offer = await _won_by(session, business_id, trade_in_id)
        if offer.revised_amount is not None:
            raise Conflict("tradein.revision_pending")
        if row.transfer_id is None or not await devices.transfer_matches(
            session, row.transfer_id, code, now=now
        ):
            raise NotFound("tradein.code_wrong")
    await devices.accept_transfer(
        session, ctx, owner_ref=owner_ref, user_id=user_id, code=code, now=now
    )
    async with system_context(session):
        row.status, row.completed_at = "completed", now
    return row


# --- owner actions ----------------------------------------------------------------------------


async def accept(
    session: AsyncSession, owner_ref: str, trade_in_id: UUID, offer_id: UUID, *, now: datetime
) -> tuple[TradeIn, TradeInOffer, list[UUID]]:
    """Also returns the shops whose offers lost, so they can be told."""
    async with system_context(session):
        row = await _owned(session, owner_ref, trade_in_id)
        if row.status != "open" or row.expires_at <= now:
            raise Conflict("tradein.wrong_state")
        found = await repo.offers_of(session, [row.id])
        chosen = next((o for o in found if o.id == offer_id and o.status == "offered"), None)
        if chosen is None:
            raise NotFound("tradein.offer_not_found")
        lost = []
        for offer in found:
            if offer.status == "offered":
                offer.status = "accepted" if offer.id == offer_id else "declined"
                if offer.id != offer_id:
                    lost.append(offer.business_id)
        row.status, row.accepted_offer_id = "accepted", chosen.id
        row.expires_at = now + HANDOVER_WITHIN
    return row, chosen, lost


async def _close(session: AsyncSession, row: TradeIn, status: str, *, now: datetime) -> list[UUID]:
    """Ends it and says which shops were still waiting. Caller holds the system context."""
    waiting = []
    for offer in await repo.offers_of(session, [row.id]):
        if offer.status in ("offered", "accepted"):
            waiting.append(offer.business_id)
            offer.status, offer.revised_amount = "declined", None
    if (
        row.transfer_id is not None
        and row.device_id is not None
        and await devices.pending_transfer(session, row.owner_ref, row.device_id, now=now)
    ):
        await devices.cancel_transfer(
            session, owner_ref=row.owner_ref, device_id=row.device_id, now=now
        )
    row.status = status
    return waiting


async def cancel(
    session: AsyncSession, owner_ref: str, trade_in_id: UUID, *, now: datetime
) -> tuple[TradeIn, list[UUID]]:
    async with system_context(session):
        row = await _owned(session, owner_ref, trade_in_id)
        if row.status not in ("open", "accepted"):
            raise Conflict("tradein.wrong_state")
        waiting = await _close(session, row, "cancelled", now=now)
    return row, waiting


async def answer_revision(
    session: AsyncSession, owner_ref: str, trade_in_id: UUID, *, agree: bool, now: datetime
) -> tuple[TradeIn, UUID]:
    """Agreeing makes the new amount the offer; refusing ends the trade-in."""
    async with system_context(session):
        row = await _owned(session, owner_ref, trade_in_id)
        if row.status != "accepted":
            raise Conflict("tradein.wrong_state")
        offer = await _accepted_offer(session, row)
        if offer.revised_amount is None:
            raise Conflict("tradein.wrong_state")
        if agree:
            offer.amount, offer.revised_amount = offer.revised_amount, None
        else:
            await _close(session, row, "cancelled", now=now)
    return row, offer.business_id


async def handover(
    session: AsyncSession,
    ctx: devices.DevicesContext,
    owner_ref: str,
    trade_in_id: UUID,
    *,
    now: datetime,
) -> tuple[TradeIn, str, datetime]:
    """A one-time code to give the shop at the counter. A new code replaces the old one."""
    async with system_context(session):
        row = await _owned(session, owner_ref, trade_in_id)
        if row.status != "accepted" or row.device_id is None:
            raise Conflict("tradein.wrong_state")
        if (await _accepted_offer(session, row)).revised_amount is not None:
            raise Conflict("tradein.revision_pending")
        transfer, code = await devices.start_transfer(
            session, ctx, owner_ref=owner_ref, device_id=row.device_id, now=now
        )
        row.transfer_id = transfer.id
    return row, code, transfer.expires_at


# --- the hourly sweep -------------------------------------------------------------------------


@dataclass(frozen=True)
class Lapsed:
    row: TradeIn
    outcome: str  # "expired" | "moved" | "taken"
    shops: list[UUID]
    new_holder: str | None = None


async def due(session: AsyncSession, *, now: datetime) -> list[Lapsed]:
    """Trade-ins that ran out of time or whose device went elsewhere. System context required.
    For "taken" the caller decides whether the new holder works at the chosen shop."""
    rows = await repo.lapsing(session)
    held = await devices.holdings(session, [r.device_id for r in rows if r.device_id], now=now)
    handed = await devices.accepted_transfers(
        session, [r.transfer_id for r in rows if r.transfer_id]
    )
    out = []
    for row in rows:
        holding = held.get(row.device_id) if row.device_id else None
        moved = holding is None or not holding.active or holding.owner_ref != row.owner_ref
        if moved and row.status == "accepted" and row.transfer_id in handed:
            offer = await _accepted_offer(session, row)
            out.append(
                Lapsed(row, "taken", [offer.business_id], holding.owner_ref if holding else None)
            )
        elif moved:
            out.append(Lapsed(row, "moved", await _close(session, row, "cancelled", now=now)))
        elif row.expires_at <= now:
            out.append(Lapsed(row, "expired", await _close(session, row, "expired", now=now)))
    return out


async def settle_taken(
    session: AsyncSession, item: Lapsed, *, by_the_shop: bool, now: datetime
) -> None:
    """System context required."""
    if by_the_shop:
        item.row.status, item.row.completed_at = "completed", now
    else:
        await _close(session, item.row, "cancelled", now=now)


async def completed_total(session: AsyncSession) -> int:
    async with system_context(session):
        return await repo.completed_count(session)
