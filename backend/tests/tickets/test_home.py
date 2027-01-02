"""S34: the signed-in customer's home summary (`GET /v1/me/home`)."""

import pytest

from tests.conftest import auth, sign_in
from tests.tickets.test_journey import advance, approved_ticket

pytestmark = pytest.mark.db


async def test_home_is_empty_for_a_new_account(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=100)
    tokens = await sign_in(env)
    r = await env.client.get("/v1/me/home?lang=en", headers=auth(tokens))
    assert r.status_code == 200, r.text
    assert r.json() == {"repair": None, "repairs_active": 0, "request": None, "requests_waiting": 0}


async def test_home_needs_a_signed_in_person(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    assert (await env.client.get("/v1/me/home")).status_code == 401


async def test_home_follows_the_repair_and_hides_it_from_others(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    tokens, shop, _guest, phone, _worker, ticket = await approved_ticket(env)
    await advance(env, tokens, shop, ticket["id"], "received", "diagnosed")

    # the customer signs in with the phone they used as a guest: the repair follows them
    mine = await sign_in(env, phone)
    body = (await env.client.get("/v1/me/home?lang=en", headers=auth(mine))).json()
    assert body["repairs_active"] == 1
    repair = body["repair"]
    assert repair["ticket_id"] == ticket["id"] and repair["status"] == "diagnosed"
    assert (repair["step"], repair["steps"]) == (3, 7)
    assert repair["shop"]["slug"] == shop["slug"] and repair["item"]
    # the approved request no longer waits for a decision
    assert body["request"] is None and body["requests_waiting"] == 0

    stranger = await sign_in(env)
    other = (await env.client.get("/v1/me/home", headers=auth(stranger))).json()
    assert other["repair"] is None and other["repairs_active"] == 0
