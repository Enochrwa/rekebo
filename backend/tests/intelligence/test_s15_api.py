"""Sprint 15 endpoints: the advisor, and the recommendation on a real set of quotes."""

from uuid import uuid4

import pytest

from tests.conftest import auth, sign_in
from tests.quotes.helpers import matched_request, send_quote
from tests.s4 import at_daytime

pytestmark = pytest.mark.db


async def test_advisor_is_open_but_a_device_needs_its_owner(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=100)
    body = {"repair_cost": 20000, "replacement_cost": 150000, "age_months": 14}
    r = await env.client.post("/v1/advisor/repair-or-replace", json=body)
    assert r.status_code == 200, r.text
    assert r.json()["verdict"] == "repair" and r.json()["truth_label"] == "estimated"
    mine = {**body, "device_id": str(uuid4())}
    assert (await env.client.post("/v1/advisor/repair-or-replace", json=mine)).status_code == 401
    someone = await sign_in(env)
    r = await env.client.post("/v1/advisor/repair-or-replace", json=mine, headers=auth(someone))
    assert r.json()["code"] == "device.not_found", r.text


async def test_recommendation_follows_the_priority(make_env) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    # A wide fan-out: shops other tests leave in this district must not take these two's places.
    env = await make_env(otp_ip_limit=100, request_fanout_size=500)
    shops, guest_token, _, request, _ = await matched_request(env, shops=2)
    request_id = request["id"]
    for (tokens, shop), total in zip(shops, (20000, 60000), strict=True):
        await send_quote(env, tokens, shop, request_id, total_part=total)
    url = f"/v1/me/requests/{request_id}/recommendation"
    r = await env.client.get(
        url, params={"priority": "price"}, headers={"X-Guest-Token": guest_token}
    )
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["available"] and out["picks"][0]["strengths"].count("price") == 1
    assert "score" not in str(out)
    stranger = await sign_in(env)
    assert (await env.client.get(url, headers=auth(stranger))).status_code == 404
