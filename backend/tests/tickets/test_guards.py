"""The database, not just the service, protects history, terms and reviews."""

import pytest
from app.db.rls import system_context
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from tests.tickets.test_journey import approved_ticket

pytestmark = pytest.mark.db


async def _fails(app_engine, sql: str, params: dict, match: str) -> None:  # type: ignore[no-untyped-def,type-arg]
    async with AsyncSession(app_engine) as s:
        await s.begin()
        async with system_context(s):
            with pytest.raises(DBAPIError, match=match):
                await s.execute(text(sql), params)
        await s.rollback()


async def test_history_and_terms_are_frozen(make_env, app_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    _, _, _, _, _, ticket = await approved_ticket(env)
    p = {"t": ticket["id"]}
    # even the platform's own system role cannot rewrite or delete the history
    await _fails(
        app_engine,
        "UPDATE ticket_events SET note = 'x' WHERE ticket_id = :t",
        p,
        "permission denied",
    )
    await _fails(
        app_engine, "DELETE FROM ticket_events WHERE ticket_id = :t", p, "permission denied"
    )
    await _fails(app_engine, "TRUNCATE ticket_events", p, "permission denied")
    # the agreed price and warranty never change, whoever asks
    await _fails(
        app_engine, "UPDATE tickets SET total_amount = 1 WHERE id = :t", p, "terms of a ticket"
    )
    await _fails(
        app_engine, "UPDATE tickets SET warranty_days = 365 WHERE id = :t", p, "terms of a ticket"
    )
    await _fails(app_engine, "DELETE FROM tickets WHERE id = :t", p, "permission denied")
    # collected without a basis is impossible
    await _fails(
        app_engine, "UPDATE tickets SET status = 'collected' WHERE id = :t", p, "collected_fields"
    )


async def test_reviews_cannot_be_edited_or_deleted(make_env, app_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    _, _, _, _, _, ticket = await approved_ticket(env)
    async with AsyncSession(app_engine) as s, s.begin():
        async with system_context(s):
            await s.execute(
                text(
                    "INSERT INTO reviews (id, ticket_id, business_id, customer_ref, rating, lang) "
                    "SELECT gen_random_uuid(), id, business_id, customer_ref, 5, 'en' "
                    "FROM tickets WHERE id = :t"
                ),
                {"t": ticket["id"]},
            )
    p = {"t": ticket["id"]}
    await _fails(
        app_engine, "UPDATE reviews SET rating = 1 WHERE ticket_id = :t", p, "cannot be edited"
    )
    await _fails(app_engine, "DELETE FROM reviews WHERE ticket_id = :t", p, "permission denied")
    # only one review per ticket
    await _fails(
        app_engine,
        "INSERT INTO reviews (id, ticket_id, business_id, customer_ref, rating, lang) "
        "SELECT gen_random_uuid(), id, business_id, customer_ref, 4, 'en' FROM tickets WHERE id = :t",
        p,
        "uq_reviews_ticket|duplicate",
    )
