"""Sprint 15: a technician asks several suppliers, they hold stock, one offer wins and everyone
else gets their stock back."""

from datetime import timedelta

import pytest
from app.core import clock
from app.db.session import get_sessionmaker
from app.workers import sweeps

from tests.conftest import auth, sign_in
from tests.parts.test_radar import _approved_supplier, _model, _part, _shop, key
from tests.s3 import category_id, staff_sign_in
from tests.s4 import at_daytime

pytestmark = pytest.mark.db


async def _listing(env, tokens, shop, **over):  # type: ignore[no-untyped-def]
    r = await env.client.post(
        f"/v1/businesses/{shop['id']}/parts",
        json=await _part(env, **over),
        headers={**auth(tokens), **key()},
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _order(env, tokens, shop, **over):  # type: ignore[no-untyped-def]
    body = {
        "category_id": await category_id(env, "screens"),
        "title": "Screen for a customer",
        "quantity": 2,
        **over,
    }
    return await env.client.post(
        f"/v1/businesses/{shop['id']}/part-orders?lang=en",
        json=body,
        headers={**auth(tokens), **key()},
    )


async def _stock(env, tokens, shop, part_id):  # type: ignore[no-untyped-def]
    r = await env.client.get(f"/v1/businesses/{shop['id']}/parts", headers=auth(tokens))
    return next(p["stock_qty"] for p in r.json()["items"] if p["id"] == part_id)


async def _ask(env, tokens, shop, state="active"):  # type: ignore[no-untyped-def]
    r = await env.client.get(
        f"/v1/businesses/{shop['id']}/part-asks",
        params={"state": state, "lang": "en"},
        headers=auth(tokens),
    )
    assert r.status_code == 200, r.text
    return r.json()["items"][0]


async def _answer(env, tokens, shop, line_id, verb="hold", **body):  # type: ignore[no-untyped-def]
    if verb == "hold":
        body = {"price": 17000, "part_grade": "oem", **body}
    return await env.client.post(
        f"/v1/businesses/{shop['id']}/part-asks/{line_id}/{verb}",
        json=body,
        headers=auth(tokens),
    )


async def _world(make_env, admin_engine):  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env(otp_ip_limit=100)
    admin = await staff_sign_in(env, admin_engine, "admin")
    first = await _approved_supplier(env, admin)
    second = await _approved_supplier(env, admin)
    tech = await _shop(env)
    listings = [await _listing(env, *s, stock_qty=5) for s in (first, second)]
    return env, first, second, tech, listings


async def test_ask_two_hold_accept_and_collect(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env, first, second, (tech, tshop), (a, b) = await _world(make_env, admin_engine)
    base = f"/v1/businesses/{tshop['id']}/part-orders"

    made = await _order(env, tech, tshop, part_ids=[a["id"], b["id"]], note="Black frame")
    assert made.status_code == 201, made.text
    order = made.json()
    assert order["status"] == "open" and len(order["lines"]) == 2
    assert {x["status"] for x in order["lines"]} == {"asked"}

    ask_a, ask_b = await _ask(env, *first), await _ask(env, *second)
    assert ask_a["quantity"] == 2 and ask_a["shop"]["contact_phone"]
    # One supplier cannot answer for another.
    stolen = await _answer(env, *second, ask_a["id"])
    assert stolen.status_code == 404, stolen.text

    assert (await _answer(env, *first, ask_a["id"])).status_code == 204
    assert (await _answer(env, *first, ask_a["id"])).json()["code"] == "partorder.wrong_state"
    assert (await _answer(env, *second, ask_b["id"], price=16000)).status_code == 204
    assert await _stock(env, *first, a["id"]) == 3  # set aside
    assert await _stock(env, *second, b["id"]) == 3

    seen = (await env.client.get(f"{base}/{order['id']}", headers=auth(tech))).json()
    assert [x["price"] for x in seen["lines"]] == [16000, 17000]  # cheapest offer first
    cheap, dear = seen["lines"]
    done = await env.client.post(
        f"{base}/{order['id']}/accept", json={"line_id": cheap["id"]}, headers=auth(tech)
    )
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "reserved"
    assert await _stock(env, *first, a["id"]) == 5  # the other one got it back
    assert await _stock(env, *second, b["id"]) == 3
    again = await env.client.post(
        f"{base}/{order['id']}/accept", json={"line_id": dear["id"]}, headers=auth(tech)
    )
    assert again.json()["code"] == "partorder.wrong_state"

    got = await env.client.post(f"{base}/{order['id']}/collected", headers=auth(tech))
    assert got.json()["status"] == "collected", got.text
    assert await _stock(env, *second, b["id"]) == 3  # gone for good
    closed = (await env.client.get(f"{base}?state=closed", headers=auth(tech))).json()
    assert closed["items"][0]["id"] == order["id"]

    clock.advance(timedelta(minutes=2))  # past the resend pause
    owner = await sign_in(env, second[0]["phone"])
    notes = (await env.client.get("/v1/me/notifications", headers=auth(owner))).json()["items"]
    assert {"partreq.new", "partreq.chosen", "partreq.collected"} <= {n["kind"] for n in notes}


async def test_stock_decline_cancel_and_expiry(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env, first, second, (tech, tshop), (a, b) = await _world(make_env, admin_engine)
    base = f"/v1/businesses/{tshop['id']}/part-orders"

    # More than the listing holds: refused, nothing taken.
    order = (await _order(env, tech, tshop, part_ids=[a["id"]], quantity=9)).json()
    ask = await _ask(env, *first)
    assert (await _answer(env, *first, ask["id"])).json()["code"] == "partorder.not_enough_stock"
    assert await _stock(env, *first, a["id"]) == 5
    # The only supplier says no: the request closes instead of waiting for nothing.
    no = await _answer(env, *first, ask["id"], "decline", reason="out_of_stock")
    assert no.status_code == 204, no.text
    after = (await env.client.get(f"{base}/{order['id']}", headers=auth(tech))).json()
    assert after["status"] == "expired" and after["lines"][0]["decline_reason"] == "out_of_stock"

    order = (await _order(env, tech, tshop, part_ids=[a["id"]])).json()
    ask = await _ask(env, *first)
    assert (await _answer(env, *first, ask["id"])).status_code == 204
    gone = await env.client.post(f"{base}/{order['id']}/cancel", headers=auth(tech))
    assert gone.json()["status"] == "cancelled"
    assert await _stock(env, *first, a["id"]) == 5

    # A hold that runs out puts the stock back.
    order = (await _order(env, tech, tshop, part_ids=[b["id"]])).json()
    ask = await _ask(env, *second)
    assert (await _answer(env, *second, ask["id"], hold_hours=2)).status_code == 204
    clock.advance(timedelta(hours=3))
    tech = await sign_in(env, tech["phone"])
    second = (await sign_in(env, second[0]["phone"]), second[1])
    late = await env.client.post(
        f"{base}/{order['id']}/accept",
        json={"line_id": order["lines"][0]["id"]},
        headers=auth(tech),
    )
    assert late.json()["code"] == "partorder.hold_lapsed", late.text
    await sweeps.sweep(get_sessionmaker(), env.settings)
    after = (await env.client.get(f"{base}/{order['id']}", headers=auth(tech))).json()
    assert after["status"] == "expired" and after["lines"][0]["status"] == "released"
    assert await _stock(env, *second, b["id"]) == 5


async def test_auto_match_and_permissions(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env, first, second, (tech, tshop), _ = await _world(make_env, admin_engine)
    model = await _model(env, "Infinix Note 40")
    a = await _listing(env, *first, model_ids=[model["id"]], stock_qty=3)
    b = await _listing(env, *second, model_ids=[model["id"]], stock_qty=0)

    made = await _order(env, tech, tshop, model_id=model["id"])
    assert made.status_code == 201, made.text
    lines = {x["supplier"]["business_id"]: x for x in made.json()["lines"]}
    assert lines[first[1]["id"]]["listing_title"] == a["title"]
    # An empty shelf is still asked, without a listing to hold from.
    assert lines[second[1]["id"]]["listing_title"] is None and b["stock_qty"] == 0

    none = await _order(env, tech, tshop, category_id=await category_id(env, "cameras"))
    assert none.json()["code"] == "partorder.no_suppliers", none.text
    own = await _order(env, *first, part_ids=[a["id"]])
    assert own.json()["code"] == "parts.not_found"

    stranger = await sign_in(env)
    for path in ("part-orders", "part-asks"):
        r = await env.client.get(f"/v1/businesses/{tshop['id']}/{path}", headers=auth(stranger))
        assert r.status_code == 404
    other = await env.client.get(
        f"/v1/businesses/{first[1]['id']}/part-orders/{made.json()['id']}", headers=auth(first[0])
    )
    assert other.status_code == 404
