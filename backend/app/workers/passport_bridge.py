"""Turns a finished ticket into a Passport event (S7-04). The one place where tickets, shops,
identity and devices meet: the modules themselves do not import each other."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.db.rls import system_context
from app.modules.businesses import service as businesses
from app.modules.devices import service as devices
from app.modules.tickets import service as tickets
from app.modules.tickets.models import Ticket


async def record_collected(
    session: AsyncSession, ctx: devices.DevicesContext, ticket: Ticket
) -> None:
    if ticket.status != "collected" or ticket.collected_at is None:
        return
    async with system_context(session):
        shop = await businesses.get_business(session, ticket.business_id)
        evidence = await tickets.evidence_total(session, ticket.id)
    await devices.record_repair(
        session,
        ctx,
        devices.RepairFacts(
            ticket_id=ticket.id,
            request_id=ticket.request_id,
            customer_ref=ticket.customer_ref,
            category_id=ticket.category_id,
            business_id=ticket.business_id,
            shop_tier=shop.verification_tier,
            customer_confirmed=ticket.collection_basis == "customer",
            evidence_photos=evidence,
            warranty_days=ticket.warranty_days,
            collected_at=ticket.collected_at,
        ),
        owner_user_id=_user_of(ticket.customer_ref),
        now=utcnow(),
    )


def _user_of(customer_ref: str) -> UUID | None:
    return UUID(customer_ref[2:]) if customer_ref.startswith("u:") else None


async def backfill(session: AsyncSession, ctx: devices.DevicesContext) -> int:
    """Repairs finished before Sprint 7, or whose event was lost, get their history."""
    written = 0
    after: UUID | None = None
    while page := await tickets.collected_page(session, after=after):
        done = await devices.recorded_tickets(session, [t.id for t in page])
        for ticket in page:
            if ticket.id not in done:
                await record_collected(session, ctx, ticket)
                written += 1
        after = page[-1].id
    return written
