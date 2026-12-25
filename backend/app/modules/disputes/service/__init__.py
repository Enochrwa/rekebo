"""Dispute workflow (S8-03). See the models module for the states."""

import hashlib
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.canonical_json import canonical_json
from app.core.errors import AppError, Conflict, Forbidden, NotFound
from app.core.public_code import new_public_code
from app.db.outbox import enqueue
from app.db.rls import system_context
from app.modules.audit import service as audit
from app.modules.disputes import repo
from app.modules.disputes.models import OPEN_STATUSES, Dispute, DisputeEvent
from app.modules.disputes.service import pure

OPENED = "dispute.opened"
UPDATED = "dispute.updated"

Side = str  # 'customer' | 'shop'


async def _event(
    session: AsyncSession,
    dispute: Dispute,
    *,
    kind: str,
    actor_kind: str,
    actor_user_id: UUID | None,
    body: str | None = None,
    data: dict[str, Any] | None = None,
    visibility: str = "parties",
    now: datetime,
) -> DisputeEvent:
    row = DisputeEvent(
        dispute_id=dispute.id,
        business_id=dispute.business_id,
        customer_ref=dispute.customer_ref,
        kind=kind,
        actor_kind=actor_kind,
        actor_user_id=actor_user_id,
        visibility=visibility,
        body=body,
        data=data or {},
        created_at=now,
    )
    session.add(row)
    await session.flush()
    return row


async def _tell(session: AsyncSession, dispute: Dispute, *, kind: str, to: tuple[str, ...]) -> None:
    await enqueue(
        session,
        UPDATED,
        {"dispute_id": str(dispute.id), "kind": kind, "to": list(to)},
    )


def _open(dispute: Dispute) -> None:
    if dispute.status not in OPEN_STATUSES:
        raise Conflict("dispute.closed")


def bundle_hash(bundle: dict[str, Any]) -> bytes:
    return hashlib.sha256(canonical_json(bundle)).digest()


# --- the parties --------------------------------------------------------------------------------


async def open_dispute(
    session: AsyncSession,
    *,
    side: Side,
    ticket: Any,
    user_id: UUID | None,
    reason: str,
    wanted: str,
    description: str,
    bundle: dict[str, Any],
    now: datetime,
) -> Dispute:
    if reason not in pure.allowed_reasons(side):
        raise AppError("dispute.reason_invalid", status=422, title="Reason does not fit")
    problem = pure.eligibility(
        side,
        status=ticket.status,
        collected_at=ticket.collected_at,
        warranty_days=ticket.warranty_days,
        now=now,
    )
    if problem:
        raise Conflict(problem)
    if await repo.open_for_ticket(session, ticket.id) is not None:
        raise Conflict("dispute.already_open")
    response_due, due = pure.deadlines(now)
    dispute = Dispute(
        public_code=new_public_code(),
        ticket_id=ticket.id,
        business_id=ticket.business_id,
        customer_ref=ticket.customer_ref,
        opened_by=side,
        opened_by_user_id=user_id,
        reason=reason,
        wanted=wanted,
        description=description.strip(),
        status="open",
        response_due_at=response_due,
        due_at=due,
        bundle=bundle,
        bundle_sha256=bundle_hash(bundle),
        created_at=now,
        updated_at=now,
    )
    session.add(dispute)
    await session.flush()
    await _event(
        session,
        dispute,
        kind="opened",
        actor_kind=side,
        actor_user_id=user_id,
        body=dispute.description,
        data={"reason": reason, "wanted": wanted, "bundle_sha256": dispute.bundle_sha256.hex()},
        now=now,
    )
    await enqueue(session, OPENED, {"dispute_id": str(dispute.id)})
    return dispute


def _party(dispute: Dispute, side: Side) -> None:
    if side not in ("customer", "shop"):  # pragma: no cover - guarded by the router
        raise Forbidden("dispute.not_a_party")


async def respond(
    session: AsyncSession,
    *,
    side: Side,
    dispute: Dispute,
    user_id: UUID | None,
    body: str,
    now: datetime,
) -> Dispute:
    """The side that did not open the case answers. That sends it to the mediation queue."""
    _party(dispute, side)
    _open(dispute)
    if side == dispute.opened_by:
        raise Conflict("dispute.opener_cannot_respond")
    if dispute.responded_at is not None:
        raise Conflict("dispute.already_responded")
    dispute.responded_at = now
    await _event(
        session,
        dispute,
        kind="response",
        actor_kind=side,
        actor_user_id=user_id,
        body=body,
        now=now,
    )
    if dispute.status == "open":
        dispute.status = "in_mediation"
        dispute.escalated_reason = "responded"
        await _event(
            session,
            dispute,
            kind="escalated",
            actor_kind="system",
            actor_user_id=None,
            data={"reason": "responded"},
            now=now,
        )
    dispute.updated_at = now
    await session.flush()
    await _tell(session, dispute, kind="response", to=(pure.other_side(side),))
    return dispute


async def post_message(
    session: AsyncSession,
    *,
    side: Side,
    dispute: Dispute,
    user_id: UUID | None,
    body: str,
    now: datetime,
) -> DisputeEvent:
    _party(dispute, side)
    _open(dispute)
    if await repo.count_events(session, dispute.id, side) >= pure.MAX_MESSAGES_PER_SIDE:
        raise AppError("dispute.message_limit", status=429, title="Too many messages on this case")
    row = await _event(
        session, dispute, kind="message", actor_kind=side, actor_user_id=user_id, body=body, now=now
    )
    dispute.updated_at = now
    await session.flush()
    await _tell(session, dispute, kind="message", to=(pure.other_side(side),))
    return row


async def request_mediation(
    session: AsyncSession, *, side: Side, dispute: Dispute, user_id: UUID | None, now: datetime
) -> Dispute:
    _party(dispute, side)
    _open(dispute)
    if dispute.status != "open":
        return dispute
    dispute.status = "in_mediation"
    dispute.escalated_reason = "requested"
    dispute.updated_at = now
    await _event(
        session,
        dispute,
        kind="escalated",
        actor_kind=side,
        actor_user_id=user_id,
        data={"reason": "requested"},
        now=now,
    )
    return dispute


async def withdraw(
    session: AsyncSession, *, side: Side, dispute: Dispute, user_id: UUID | None, now: datetime
) -> Dispute:
    _party(dispute, side)
    _open(dispute)
    if side != dispute.opened_by:
        raise Forbidden("dispute.only_opener_withdraws")
    dispute.status = "withdrawn"
    dispute.outcome = "withdrawn"
    dispute.resolved_at = now
    dispute.updated_at = now
    await _event(
        session, dispute, kind="withdrawn", actor_kind=side, actor_user_id=user_id, now=now
    )
    await _tell(session, dispute, kind="withdrawn", to=(pure.other_side(side),))
    return dispute


async def answer_proposal(
    session: AsyncSession,
    *,
    side: Side,
    dispute: Dispute,
    user_id: UUID | None,
    accept: bool,
    now: datetime,
) -> Dispute:
    _party(dispute, side)
    if dispute.status != "proposed":
        raise Conflict("dispute.no_proposal")
    if accept:
        if side == "customer":
            dispute.customer_accepted_at = dispute.customer_accepted_at or now
        else:
            dispute.shop_accepted_at = dispute.shop_accepted_at or now
        await _event(
            session, dispute, kind="accepted", actor_kind=side, actor_user_id=user_id, now=now
        )
        if dispute.customer_accepted_at and dispute.shop_accepted_at:
            dispute.status = "resolved"
            dispute.outcome = "agreed"
            dispute.resolution_note = dispute.proposal_note
            dispute.resolved_at = now
            await _event(
                session,
                dispute,
                kind="resolved",
                actor_kind="system",
                actor_user_id=None,
                data={"outcome": "agreed", "proposal": dispute.proposal_outcome},
                now=now,
            )
            await _tell(session, dispute, kind="resolved", to=("customer", "shop"))
        else:
            await _tell(session, dispute, kind="accepted", to=(pure.other_side(side),))
    else:
        dispute.status = "in_mediation"
        dispute.customer_accepted_at = None
        dispute.shop_accepted_at = None
        await _event(
            session, dispute, kind="declined", actor_kind=side, actor_user_id=user_id, now=now
        )
        await _tell(session, dispute, kind="declined", to=(pure.other_side(side),))
    dispute.updated_at = now
    await session.flush()
    return dispute


# --- staff --------------------------------------------------------------------------------------


async def claim(
    session: AsyncSession, *, dispute: Dispute, staff_id: UUID, now: datetime
) -> Dispute:
    _open(dispute)
    if dispute.mediator_user_id not in (None, staff_id):
        raise Conflict("dispute.already_claimed")
    dispute.mediator_user_id = staff_id
    dispute.mediator_assigned_at = now
    if dispute.status == "open":  # staff may take a case before the other side has answered
        dispute.status = "in_mediation"
        dispute.escalated_reason = dispute.escalated_reason or "requested"
    dispute.updated_at = now
    await _event(
        session, dispute, kind="assigned", actor_kind="staff", actor_user_id=staff_id, now=now
    )
    await audit.record(
        session,
        action="dispute.claimed",
        entity_type="dispute",
        entity_id=dispute.id,
        actor_user_id=staff_id,
        actor_type="admin",
    )
    await _tell(session, dispute, kind="assigned", to=("customer", "shop"))
    return dispute


def _mine(dispute: Dispute, staff_id: UUID) -> None:
    if dispute.mediator_user_id != staff_id:
        raise Forbidden("dispute.not_your_case")


async def staff_note(
    session: AsyncSession,
    *,
    dispute: Dispute,
    staff_id: UUID,
    body: str,
    to_parties: bool,
    now: datetime,
) -> DisputeEvent:
    _open(dispute)
    _mine(dispute, staff_id)
    row = await _event(
        session,
        dispute,
        kind="message" if to_parties else "note",
        actor_kind="staff",
        actor_user_id=staff_id,
        body=body,
        visibility="parties" if to_parties else "staff",
        now=now,
    )
    if to_parties:
        await _tell(session, dispute, kind="message", to=("customer", "shop"))
    return row


async def propose(
    session: AsyncSession,
    *,
    dispute: Dispute,
    staff_id: UUID,
    outcome: str,
    note: str,
    now: datetime,
) -> Dispute:
    _open(dispute)
    _mine(dispute, staff_id)
    if dispute.status == "open":
        raise Conflict("dispute.not_in_mediation")
    dispute.status = "proposed"
    dispute.proposal_outcome = outcome
    dispute.proposal_note = note
    dispute.proposed_at = now
    dispute.customer_accepted_at = None
    dispute.shop_accepted_at = None
    dispute.updated_at = now
    await _event(
        session,
        dispute,
        kind="proposal",
        actor_kind="staff",
        actor_user_id=staff_id,
        body=note,
        data={"outcome": outcome},
        now=now,
    )
    await _tell(session, dispute, kind="proposal", to=("customer", "shop"))
    return dispute


async def decide(
    session: AsyncSession,
    *,
    dispute: Dispute,
    staff_id: UUID,
    outcome: str,
    note: str,
    now: datetime,
) -> Dispute:
    _open(dispute)
    _mine(dispute, staff_id)
    if dispute.status == "open":
        raise Conflict("dispute.not_in_mediation")
    dispute.status = "resolved"
    dispute.outcome = outcome
    dispute.resolution_note = note
    dispute.resolved_at = now
    dispute.updated_at = now
    await _event(
        session,
        dispute,
        kind="resolved",
        actor_kind="staff",
        actor_user_id=staff_id,
        body=note,
        data={"outcome": outcome},
        now=now,
    )
    await audit.record(
        session,
        action="dispute.decided",
        entity_type="dispute",
        entity_id=dispute.id,
        actor_user_id=staff_id,
        actor_type="admin",
        meta={"outcome": outcome},
    )
    await _tell(session, dispute, kind="resolved", to=("customer", "shop"))
    return dispute


# --- reads --------------------------------------------------------------------------------------


async def load(session: AsyncSession, dispute_id: UUID) -> Dispute:
    found = await repo.get(session, dispute_id)
    if found is None:
        raise NotFound("dispute.not_found")
    return found


async def case_file(session: AsyncSession, dispute_id: UUID, *, staff: bool) -> list[DisputeEvent]:
    return await repo.events(session, dispute_id, staff=staff)


async def for_ticket(session: AsyncSession, ticket_id: UUID) -> list[Dispute]:
    return await repo.for_ticket(session, ticket_id)


async def page(session: AsyncSession, **kwargs: Any) -> list[Dispute]:
    return await repo.page(session, **kwargs)


async def queue(
    session: AsyncSession, *, statuses: tuple[str, ...], mediator: UUID | None, limit: int
) -> list[Dispute]:
    return await repo.queue(session, statuses=statuses, mediator=mediator, limit=limit)


async def stats(session: AsyncSession, *, since: datetime, now: datetime) -> dict[str, Any]:
    return await repo.stats(session, since, now)


async def load_for_worker(session: AsyncSession, dispute_id: UUID) -> Dispute | None:
    async with system_context(session):
        return await repo.get(session, dispute_id)


# --- sweep --------------------------------------------------------------------------------------


async def sweep(session: AsyncSession, *, now: datetime) -> tuple[int, int]:
    """A case nobody answered goes to the mediators; a proposal nobody answered closes."""
    escalated = closed = 0
    async with system_context(session):
        for dispute in await repo.due_for_escalation(session, now):
            dispute.status = "in_mediation"
            dispute.escalated_reason = "no_response"
            dispute.updated_at = now
            await _event(
                session,
                dispute,
                kind="escalated",
                actor_kind="system",
                actor_user_id=None,
                data={"reason": "no_response"},
                now=now,
            )
            await _tell(session, dispute, kind="escalated", to=("customer", "shop"))
            escalated += 1
        cutoff = now - timedelta(days=pure.STALE_PROPOSAL_DAYS)
        for dispute in await repo.stale_proposals(session, cutoff):
            dispute.status = "resolved"
            dispute.outcome = "no_response"
            dispute.resolved_at = now
            dispute.updated_at = now
            await _event(
                session,
                dispute,
                kind="resolved",
                actor_kind="system",
                actor_user_id=None,
                data={"outcome": "no_response"},
                now=now,
            )
            await _tell(session, dispute, kind="resolved", to=("customer", "shop"))
            closed += 1
    return escalated, closed


async def claim_guest_cases(session: AsyncSession, *, guest_ref: str, user_ref: str) -> None:
    """After sign-in: cases of the guest identity of this phone become the account's."""
    async with system_context(session):
        await session.execute(
            update(Dispute).where(Dispute.customer_ref == guest_ref).values(customer_ref=user_ref)
        )
        await session.execute(
            update(DisputeEvent)
            .where(DisputeEvent.customer_ref == guest_ref)
            .values(customer_ref=user_ref)
        )
