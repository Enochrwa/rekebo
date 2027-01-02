"""Tickets public facade (S6-01 … S6-04).

A ticket opens inside the transaction that approves a quote (`open_for_approval`, called by the
quotes facade with plain data: tickets never import quotes). From then on:

- the SHOP moves it forward (`transition`), attaches evidence photos (`attach_evidence`) and hands
  the phone back (`handover`); it can never mark it collected;
- the CUSTOMER confirms collection (`confirm_collection`) or, before any work started, cancels;
- the SYSTEM closes a handed-over ticket after a grace period (`sweep`).

Every change is an append-only `ticket_events` row and an outbox event, so notifications ride the
same transaction (ADR-0014).
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from io import BytesIO
from typing import Any
from uuid import UUID

import segno
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, Conflict, NotFound
from app.core.preconditions import require_match
from app.core.public_code import new_public_code
from app.db.locks import lock_request
from app.db.outbox import enqueue
from app.db.rls import system_context
from app.db.uuid7 import uuid7
from app.modules.media import service as media
from app.modules.tickets import repo
from app.modules.tickets.models import (
    ACTIVE_STATUSES,
    CANCEL_REASONS,
    EVIDENCE_STAGES,
    Ticket,
    TicketEvent,
    TicketMedia,
)
from app.modules.tickets.service import pure

OPENED = "ticket.opened"
STATUS_CHANGED = "ticket.status_changed"
HANDED_OVER = "ticket.handed_over"
COLLECTED = "ticket.collected"
CANCELLED = "ticket.cancelled"
EVIDENCE_PURPOSES = {"evidence"}
# Until the accountant confirms what a printed receipt must say, the card is a job summary.
DOCUMENT_TITLE = "JOB SUMMARY"
DOCUMENT_NOTE = "Not a tax receipt"


@dataclass(frozen=True)
class TicketsContext:
    settings: Settings
    media: media.MediaContext


@dataclass(frozen=True)
class OpenData:
    """Plain data copied from the approved quote and its snapshot."""

    quote_id: UUID
    snapshot_id: UUID
    request_id: UUID
    business_id: UUID
    customer_ref: str
    category_id: UUID
    currency: str
    total_amount: int
    warranty_days: int
    turnaround_hours: int
    lang: str
    walk_in: bool
    approved_at: datetime


def etag_of(ticket: Ticket) -> str:
    return f"t{ticket.revision}"


# --- opening -----------------------------------------------------------------------------------


async def open_for_approval(session: AsyncSession, data: OpenData) -> Ticket:
    """Idempotent per quote: a retried approval returns the ticket it already opened."""
    async with system_context(session):
        existing = await repo.by_quote(session, data.quote_id)
        if existing is not None:
            return existing
        ticket = Ticket(
            id=uuid7(),
            public_code=new_public_code(),
            business_id=data.business_id,
            request_id=data.request_id,
            quote_id=data.quote_id,
            snapshot_id=data.snapshot_id,
            customer_ref=data.customer_ref,
            status="quote_approved",
            revision=1,
            currency=data.currency,
            total_amount=data.total_amount,
            warranty_days=data.warranty_days,
            lang=data.lang,
            walk_in=data.walk_in,
            category_id=data.category_id,
            approved_at=data.approved_at,
            promised_ready_at=data.approved_at + timedelta(hours=data.turnaround_hours),
        )
        session.add(ticket)
        await session.flush()
        session.add(
            TicketEvent(
                id=uuid7(),
                ticket_id=ticket.id,
                business_id=ticket.business_id,
                kind="status",
                from_status=None,
                to_status="quote_approved",
                actor_kind="customer",
                created_at=data.approved_at,
            )
        )
        await session.flush()
    await enqueue(session, OPENED, {"ticket_id": str(ticket.id)})
    return ticket


# --- reading -----------------------------------------------------------------------------------


async def shop_ticket(session: AsyncSession, business_id: UUID, ticket_id: UUID) -> Ticket:
    """Caller set the business RLS context; a foreign id is simply invisible."""
    ticket = await repo.get(session, ticket_id)
    if ticket is None or ticket.business_id != business_id:
        raise NotFound("ticket.not_found")
    return ticket


async def customer_ticket(
    session: AsyncSession, customer_ref: str, ticket_id: UUID, *, lock: bool = False
) -> Ticket:
    ticket = await repo.get(session, ticket_id, lock=lock)
    if ticket is None or ticket.customer_ref != customer_ref:
        raise NotFound("ticket.not_found")
    return ticket


async def completed_with_shop(
    session: AsyncSession,
    *,
    customer_ref: str,
    business_id: UUID,
    since: datetime,
    before: datetime | None = None,
) -> bool:
    """A repair this customer collected from this shop (PRD §5.1). Call in the system context."""
    stmt = select(Ticket.id).where(
        Ticket.business_id == business_id,
        Ticket.customer_ref == customer_ref,
        Ticket.status == "collected",
        Ticket.collected_at >= since,
    )
    if before is not None:
        stmt = stmt.where(Ticket.collected_at < before)
    return (await session.execute(stmt.limit(1))).first() is not None


async def load_for_worker(session: AsyncSession, ticket_id: UUID) -> Ticket | None:
    async with system_context(session):
        return await repo.get(session, ticket_id)


# --- history -----------------------------------------------------------------------------------


async def _record(
    session: AsyncSession,
    ticket: Ticket,
    *,
    kind: str,
    from_status: str | None,
    to_status: str,
    actor_kind: str,
    actor_user_id: UUID | None,
    note: str | None,
    now: datetime,
) -> None:
    session.add(
        TicketEvent(
            id=uuid7(),
            ticket_id=ticket.id,
            business_id=ticket.business_id,
            kind=kind,
            from_status=from_status,
            to_status=to_status,
            actor_kind=actor_kind,
            actor_user_id=actor_user_id,
            note=note,
            created_at=now,
        )
    )
    ticket.revision += 1
    ticket.updated_at = now
    await session.flush()


# --- shop: status ------------------------------------------------------------------------------


async def transition(
    session: AsyncSession,
    *,
    business_id: UUID,
    ticket_id: UUID,
    to: str,
    actor_user_id: UUID,
    if_match: str | None,
    note: str | None,
    cancel_reason: str | None,
    now: datetime,
) -> Ticket:
    await shop_ticket(session, business_id, ticket_id)
    await lock_request(session, ticket_id)
    ticket = await repo.get(session, ticket_id, lock=True)
    assert ticket is not None
    if ticket.status == to:
        return ticket  # a retry after a lost answer
    require_match(if_match, etag_of(ticket), allow_wildcard=False)
    if not pure.can_shop_move(ticket.status, to):
        raise AppError(
            "ticket.invalid_transition",
            status=409,
            title="That step is not available from here",
            extra={
                "from": ticket.status,
                "to": to,
                "allowed": list(pure.next_steps(ticket.status)),
            },
        )
    if to == "cancelled":
        if cancel_reason not in CANCEL_REASONS:
            raise AppError("ticket.cancel_reason_required", status=422, title="Say why")
    elif cancel_reason:
        raise AppError("ticket.cancel_reason_unexpected", status=422, title="Only for cancelling")
    if to == "ready":
        total, _ = await repo.media_counts(session, ticket.id)
        if total < 1:
            raise AppError(
                "ticket.evidence_required",
                status=422,
                title="Add at least one photo of the repaired phone first",
            )
    previous = ticket.status
    ticket.status = to
    if to == "received" and ticket.received_at is None:
        ticket.received_at = now
    if to == "ready":
        ticket.ready_at = now
    if to == "cancelled":
        ticket.cancelled_at = now
        ticket.cancel_reason = cancel_reason
    await _record(
        session,
        ticket,
        kind="status",
        from_status=previous,
        to_status=to,
        actor_kind="shop",
        actor_user_id=actor_user_id,
        note=note,
        now=now,
    )
    await enqueue(
        session,
        CANCELLED if to == "cancelled" else STATUS_CHANGED,
        {"ticket_id": str(ticket.id), "status": to},
    )
    return ticket


async def assign(
    session: AsyncSession,
    *,
    business_id: UUID,
    ticket_id: UUID,
    technician_user_id: UUID | None,
    actor_user_id: UUID,
    if_match: str | None,
    now: datetime,
) -> Ticket:
    await shop_ticket(session, business_id, ticket_id)
    ticket = await repo.get(session, ticket_id, lock=True)
    assert ticket is not None
    require_match(if_match, etag_of(ticket), allow_wildcard=False)
    if ticket.status in ("collected", "cancelled"):
        raise Conflict("ticket.final")
    ticket.technician_user_id = technician_user_id
    await _record(
        session,
        ticket,
        kind="assign",
        from_status=ticket.status,
        to_status=ticket.status,
        actor_kind="shop",
        actor_user_id=actor_user_id,
        note=None,
        now=now,
    )
    return ticket


async def handover(
    session: AsyncSession,
    *,
    business_id: UUID,
    ticket_id: UUID,
    actor_user_id: UUID,
    if_match: str | None,
    now: datetime,
) -> Ticket:
    """The shop says it put the phone in the customer's hands. It does NOT complete the ticket:
    the customer confirms, or the sweep does after the grace period."""
    await shop_ticket(session, business_id, ticket_id)
    ticket = await repo.get(session, ticket_id, lock=True)
    assert ticket is not None
    if ticket.status == "ready" and ticket.handed_over_at is not None:
        return ticket
    require_match(if_match, etag_of(ticket), allow_wildcard=False)
    if ticket.status != "ready":
        raise AppError("ticket.invalid_transition", status=409, title="Not ready yet")
    ticket.handed_over_at = now
    await _record(
        session,
        ticket,
        kind="handover",
        from_status="ready",
        to_status="ready",
        actor_kind="shop",
        actor_user_id=actor_user_id,
        note=None,
        now=now,
    )
    await enqueue(session, HANDED_OVER, {"ticket_id": str(ticket.id)})
    return ticket


# --- customer ----------------------------------------------------------------------------------


async def confirm_collection(
    session: AsyncSession, *, customer_ref: str, ticket_id: UUID, now: datetime
) -> Ticket:
    ticket = await customer_ticket(session, customer_ref, ticket_id, lock=True)
    if ticket.status == "collected":
        return ticket  # a retry after a lost answer
    if ticket.status != "ready":
        raise AppError("ticket.not_ready", status=409, title="The shop has not marked it ready")
    ticket.status = "collected"
    ticket.collected_at = now
    ticket.collection_basis = "customer"
    await _record(
        session,
        ticket,
        kind="status",
        from_status="ready",
        to_status="collected",
        actor_kind="customer",
        actor_user_id=None,
        note=None,
        now=now,
    )
    await enqueue(session, COLLECTED, {"ticket_id": str(ticket.id), "basis": "customer"})
    return ticket


async def cancel_by_customer(
    session: AsyncSession, *, customer_ref: str, ticket_id: UUID, now: datetime
) -> Ticket:
    """Only before the shop has the phone: afterwards it is a conversation with the shop."""
    ticket = await customer_ticket(session, customer_ref, ticket_id, lock=True)
    if ticket.status == "cancelled":
        return ticket
    if ticket.status != "quote_approved":
        raise AppError(
            "ticket.cancel_not_allowed",
            status=409,
            title="The shop already has your phone: talk to the shop",
        )
    ticket.status = "cancelled"
    ticket.cancelled_at = now
    ticket.cancel_reason = "customer_declined"
    await _record(
        session,
        ticket,
        kind="status",
        from_status="quote_approved",
        to_status="cancelled",
        actor_kind="customer",
        actor_user_id=None,
        note=None,
        now=now,
    )
    await enqueue(session, CANCELLED, {"ticket_id": str(ticket.id), "status": "cancelled"})
    return ticket


# --- system ------------------------------------------------------------------------------------


async def sweep(session: AsyncSession, *, now: datetime) -> int:
    """Close tickets the shop handed over and the customer never confirmed. The basis is `auto`,
    so such a ticket never opens the review gate."""
    closed = 0
    async with system_context(session):
        for due in await repo.handover_due(session, now - pure.HANDOVER_GRACE):
            ticket = await repo.get(session, due.id, lock=True)
            if (
                ticket is None
                or ticket.status != "ready"
                or not pure.auto_close_due(ticket.handed_over_at, now)
            ):
                continue
            ticket.status = "collected"
            ticket.collected_at = now
            ticket.collection_basis = "auto"
            await _record(
                session,
                ticket,
                kind="status",
                from_status="ready",
                to_status="collected",
                actor_kind="system",
                actor_user_id=None,
                note=None,
                now=now,
            )
            await enqueue(session, COLLECTED, {"ticket_id": str(ticket.id), "basis": "auto"})
            closed += 1
    return closed


# --- evidence ----------------------------------------------------------------------------------


async def attach_evidence(
    session: AsyncSession,
    *,
    business_id: UUID,
    ticket_id: UUID,
    user_id: UUID,
    stage: str,
    media_ids: list[UUID],
    caption: str | None,
    now: datetime,
) -> list[TicketMedia]:
    if stage not in EVIDENCE_STAGES:
        raise AppError("ticket.invalid_stage", status=422, title="Unknown stage")
    ticket = await shop_ticket(session, business_id, ticket_id)
    if ticket.status in ("collected", "cancelled"):
        raise Conflict("ticket.final")
    if not media_ids or len(set(media_ids)) != len(media_ids):
        raise AppError("ticket.invalid_photos", status=422, title="Send each photo once")
    await media.ready_owned_assets(
        session, ids=media_ids, user_id=user_id, purposes=EVIDENCE_PURPOSES
    )
    existing = {m.media_id for m in await repo.media(session, ticket.id, include_removed=True)}
    if existing & set(media_ids):
        raise AppError("ticket.photo_already_attached", status=409, title="Already attached")
    total, per_stage = await repo.media_counts(session, ticket.id)
    if per_stage.get(stage, 0) + len(media_ids) > pure.MAX_PHOTOS_PER_STAGE:
        raise AppError("ticket.too_many_photos_stage", status=422, title="Too many photos here")
    if total + len(media_ids) > pure.MAX_PHOTOS_PER_TICKET:
        raise AppError("ticket.too_many_photos", status=422, title="Too many photos")
    rows = [
        TicketMedia(
            id=uuid7(),
            ticket_id=ticket.id,
            business_id=ticket.business_id,
            media_id=m,
            stage=stage,
            caption=caption,
            uploaded_by_user_id=user_id,
            created_at=now,
        )
        for m in media_ids
    ]
    session.add_all(rows)
    await session.flush()
    return rows


async def remove_evidence(
    session: AsyncSession, *, business_id: UUID, ticket_id: UUID, link_id: UUID, now: datetime
) -> None:
    ticket = await shop_ticket(session, business_id, ticket_id)
    if ticket.status in ("collected", "cancelled"):
        raise Conflict("ticket.final")
    link = await repo.media_item(session, ticket.id, link_id)
    if link is None:
        raise NotFound("ticket.photo_not_found")
    if link.removed_at is None:
        link.removed_at = now
        await session.flush()


async def evidence_out(
    session: AsyncSession, ctx: TicketsContext, ticket_id: UUID
) -> list[dict[str, Any]]:
    """Live evidence with short-lived signed URLs (the bucket is private)."""
    links = await repo.media(session, ticket_id)
    assets = {
        a["id"]: a
        for a in await media.private_assets(session, ctx.media, [x.media_id for x in links])
    }
    out: list[dict[str, Any]] = []
    for link in links:
        asset = assets.get(link.media_id)
        if asset is None:
            continue
        out.append(
            {
                "id": link.id,
                "stage": link.stage,
                "caption": link.caption,
                "created_at": link.created_at,
                "variants": asset["variants"],
            }
        )
    return out


async def parts_evidence(session: AsyncSession, ticket_id: UUID) -> bool:
    """A photo of the part is on the repair (and has not been removed)."""
    return await repo.has_stage(session, ticket_id, "parts")


async def photo_links(session: AsyncSession, ticket_id: UUID) -> list[TicketMedia]:
    """Live evidence rows. The caller must already have checked who may see them."""
    return await repo.media(session, ticket_id)


async def evidence_total(session: AsyncSession, ticket_id: UUID) -> int:
    total, _ = await repo.media_counts(session, ticket_id)
    return total


# --- warranty card -----------------------------------------------------------------------------


def warranty_url(ctx: TicketsContext, ticket: Ticket) -> str:
    return f"{ctx.settings.web_public_url.rstrip('/')}/w/{ticket.public_code}"


def warranty_facts(ticket: Ticket, now: datetime) -> dict[str, Any]:
    start = ticket.collected_at
    ends = pure.warranty_ends_at(start, ticket.warranty_days)
    return {
        "days": ticket.warranty_days,
        "starts_at": start,
        "ends_at": ends,
        "state": pure.warranty_state(ends, ticket.warranty_days, now),
    }


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    ):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def render_card(
    ctx: TicketsContext, ticket: Ticket, *, shop_name: str, item: str, now: datetime, fmt: str
) -> bytes:
    """Job summary + warranty card as PNG or PDF. No customer name, phone or address ever
    appears on it."""
    facts = warranty_facts(ticket, now)
    img = Image.new("RGB", (900, 620), "white")
    draw = ImageDraw.Draw(img)
    big, mid, small = _font(40), _font(28), _font(22)
    draw.rectangle((0, 0, 900, 90), fill=(14, 94, 80))
    draw.text((30, 24), f"{DOCUMENT_TITLE} · Rekebo", font=big, fill="white")
    y = 120
    for line in (
        shop_name,
        item,
        f"Total: {ticket.currency} {ticket.total_amount:,}",
        f"Code: {ticket.public_code}",
    ):
        draw.text((30, y), line, font=mid, fill=(20, 20, 20))
        y += 46
    if facts["days"] > 0:
        if facts["ends_at"] is not None:
            warranty = f"Warranty: {facts['days']} days, until {facts['ends_at']:%d %b %Y}"
        else:
            warranty = f"Warranty: {facts['days']} days from collection"
    else:
        warranty = "No warranty offered"
    draw.text((30, y + 10), warranty, font=mid, fill=(20, 20, 20))
    draw.text((30, 560), DOCUMENT_NOTE, font=small, fill=(110, 110, 110))
    qr = segno.make(warranty_url(ctx, ticket), error="m")
    buf = BytesIO()
    qr.save(buf, kind="png", scale=6, border=1)
    code = Image.open(BytesIO(buf.getvalue())).convert("RGB")
    img.paste(code, (900 - code.width - 30, 620 - code.height - 30))
    out = BytesIO()
    if fmt == "pdf":
        img.save(out, format="PDF", resolution=150)
    else:
        img.save(out, format="PNG")
    return out.getvalue()


def card_available(ticket: Ticket) -> bool:
    return ticket.status in ("ready", "collected")


# --- facade for the Passport ---------------------------------------------------------------


async def collected_page(
    session: AsyncSession, *, after: UUID | None, limit: int = 200
) -> list[Ticket]:
    async with system_context(session):
        return await repo.collected_page(session, after=after, limit=limit)


async def shop_has_job(session: AsyncSession, business_id: UUID, request_ids: list[UUID]) -> bool:
    """Is one of these requests a repair this shop has (or had), not cancelled?"""
    found = await repo.by_requests(session, request_ids)
    return any(t.business_id == business_id and t.status != "cancelled" for t in found.values())


# --- facade for reviews and dashboards ---------------------------------------------------------


async def review_gate(
    session: AsyncSession, *, customer_ref: str, ticket_id: UUID, now: datetime
) -> Ticket:
    """The ticket a customer may review, or the precise reason they may not (PRD §5.3): they
    confirmed collection themselves, there is evidence, and the window is still open."""
    ticket = await customer_ticket(session, customer_ref, ticket_id)
    if ticket.status != "collected" or ticket.collection_basis != "customer":
        raise AppError(
            "review.not_collected",
            status=409,
            title="Confirm that you collected your phone before reviewing",
        )
    if not pure.review_open(ticket.collected_at, ticket.collection_basis, now):
        raise AppError("review.window_closed", status=409, title="The review window has closed")
    if await evidence_total(session, ticket.id) < 1:
        raise AppError(
            "review.no_evidence",
            status=409,
            title="Reviews need at least one evidence photo from the shop",
        )
    return ticket


async def ticket_of(session: AsyncSession, ticket_id: UUID) -> Ticket | None:
    return await repo.get(session, ticket_id)


async def completed_counts(
    session: AsyncSession, business_ids: list[UUID], since: datetime
) -> dict[UUID, int]:
    async with system_context(session):
        return await repo.completed_counts(session, business_ids, since)


async def dashboard_counts(
    session: AsyncSession, business_id: UUID, *, now: datetime
) -> dict[str, Any]:
    by_status = await repo.status_counts(session, business_id)
    return {
        "by_status": by_status,
        "active": sum(n for s, n in by_status.items() if s not in ("collected", "cancelled")),
        "ready": by_status.get("ready", 0),
        "overdue": await repo.overdue_count(session, business_id, now),
        "awaiting_confirmation": await repo.awaiting_confirmation(session, business_id),
    }


async def insights(session: AsyncSession, business_id: UUID, *, since: datetime) -> dict[str, Any]:
    return await repo.shop_insights(session, business_id, since)


async def platform_stats(session: AsyncSession, since: datetime) -> dict[str, Any]:
    async with system_context(session):
        return await repo.platform_stats(session, since)


async def public_by_code(session: AsyncSession, code: str) -> Ticket | None:
    """Public warranty page: looked up by the unguessable code, system context, and the caller
    only ever serializes non-personal fields."""
    async with system_context(session):
        return await repo.by_code(session, code)


async def shop_page(
    session: AsyncSession,
    *,
    business_id: UUID,
    statuses: tuple[str, ...] | None,
    before: UUID | None,
    limit: int,
) -> list[Ticket]:
    return await repo.shop_page(
        session, business_id=business_id, statuses=statuses, before=before, limit=limit
    )


async def mine(
    session: AsyncSession, customer_ref: str, *, before: UUID | None, limit: int
) -> list[Ticket]:
    return await repo.mine(session, customer_ref, before=before, limit=limit)


# The steps of an unfinished repair, in their normal order; the last one is ready to collect.
REPAIR_PATH: tuple[str, ...] = ACTIVE_STATUSES


async def active_mine(
    session: AsyncSession, customer_ref: str, *, limit: int
) -> tuple[list[Ticket], int]:
    return await repo.active_mine(session, customer_ref, statuses=ACTIVE_STATUSES, limit=limit)


async def events_of(session: AsyncSession, ticket_id: UUID) -> list[TicketEvent]:
    return await repo.events(session, ticket_id)


async def evidence_counts(session: AsyncSession, ticket_ids: list[UUID]) -> dict[UUID, int]:
    return await repo.evidence_counts(session, ticket_ids)


async def find_for_request(
    session: AsyncSession, customer_ref: str, request_id: UUID
) -> Ticket | None:
    ticket = await repo.by_request(session, request_id)
    return ticket if ticket is not None and ticket.customer_ref == customer_ref else None


async def customer_ticket_for_request(
    session: AsyncSession, customer_ref: str, request_id: UUID
) -> Ticket:
    ticket = await repo.by_request(session, request_id)
    if ticket is None or ticket.customer_ref != customer_ref:
        raise NotFound("ticket.not_found")
    return ticket


async def claim_guest_tickets(session: AsyncSession, *, guest_ref: str, user_ref: str) -> None:
    """After sign-in: repairs of the guest identity of this phone become the account's."""
    async with system_context(session):
        await session.execute(
            update(Ticket).where(Ticket.customer_ref == guest_ref).values(customer_ref=user_ref)
        )
