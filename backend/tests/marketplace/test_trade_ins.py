"""Sprint 20: trade-in, upgrade, the value tracker and the resale view."""

from datetime import timedelta

import pytest
from app.core import clock
from app.core.config import get_settings
from app.core.security import Hasher
from app.db.rls import system_context
from app.db.session import get_sessionmaker
from app.modules.privacy import service as privacy
from app.workers import tradein as flows
from sqlalchemy import text

from tests.conftest import auth, sign_in
from tests.marketplace.test_listings import GOOD, _create, _published, _shop, key
from tests.s3 import category_id, lookups, staff_sign_in

pytestmark = pytest.mark.db


async def _verify(admin_engine, shop):  # type: ignore[no-untyped-def]
    async with admin_engine.begin() as conn:
        await conn.execute(
            text("UPDATE businesses SET verification_tier = 'verified' WHERE id = :i"),
            {"i": shop["id"]},
        )


async def _district(env):  # type: ignore[no-untyped-def]
    areas = (await lookups(env))["areas"]
    return next(a["id"] for a in areas if a["code"].endswith("GASABO"))


async def _device(env, tokens, **over):  # type: ignore[no-untyped-def]
    made = await env.client.post(
        "/v1/me/devices",
        json={"category_id": await category_id(env, "smartphones"), **over},
        headers=auth(tokens),
    )
    assert made.status_code == 201, made.text
    return made.json()


async def _ask(env, tokens, device, **over):  # type: ignore[no-untyped-def]
    body = {
        "device_id": device["id"],
        "district_id": await _district(env),
        "checks": GOOD,
        **over,
    }
    return await env.client.post(
        "/v1/me/trade-ins?lang=en", json=body, headers={**auth(tokens), **key()}
    )


async def _offer(env, tokens, shop, trade_in_id, amount):  # type: ignore[no-untyped-def]
    return await env.client.put(
        f"/v1/businesses/{shop['id']}/trade-ins/{trade_in_id}/offer",
        json={"amount": amount},
        headers=auth(tokens),
    )


async def _mine(env, tokens, trade_in_id):  # type: ignore[no-untyped-def]
    r = await env.client.get(f"/v1/me/trade-ins/{trade_in_id}?lang=en", headers=auth(tokens))
    assert r.status_code == 200, r.text
    return r.json()


async def _post(env, tokens, path, **kwargs):  # type: ignore[no-untyped-def]
    return await env.client.post(f"/v1{path}", headers=auth(tokens), **kwargs)


async def test_offer_accept_revise_and_hand_over(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=200)
    seller, shop = await _shop(env)
    rival, rival_shop = await _shop(env)
    await _verify(admin_engine, rival_shop)
    owner = await sign_in(env)
    device = await _device(env, owner)

    made = await _ask(env, owner, device, note="Charger included")
    assert made.status_code == 201, made.text
    trade = made.json()
    assert trade["status"] == "open" and trade["device"]["grade"] == "b"
    assert trade["device"]["truth_label"] == "reported"
    again = await _ask(env, owner, device)
    assert again.json()["code"] == "tradein.already_open"

    # An unverified shop sees nothing to answer and cannot offer.
    board = f"/v1/businesses/{shop['id']}/trade-ins"
    closed = (await env.client.get(board, headers=auth(seller))).json()
    assert closed == {"items": [], "next_cursor": None, "can_offer": False}
    refused = await _offer(env, seller, shop, trade["id"], 50_000)
    assert refused.json()["code"] == "tradein.verification_required"
    await _verify(admin_engine, shop)

    listed = (await env.client.get(board, headers=auth(seller))).json()
    row = next(i for i in listed["items"] if i["id"] == trade["id"])
    assert "device_id" not in row and row["received_device_id"] is None
    assert owner["phone"] not in str(listed)

    assert (await _offer(env, seller, shop, trade["id"], 50_000)).status_code == 200
    changed = await _offer(env, seller, shop, trade["id"], 55_000)
    assert changed.json()["my_offer"]["amount"] == 55_000
    assert (await _offer(env, rival, rival_shop, trade["id"], 40_000)).status_code == 200
    seen = await _mine(env, owner, trade["id"])
    assert [o["amount"] for o in seen["offers"]] == [55_000, 40_000]

    best = seen["offers"][0]["id"]
    base = f"/me/trade-ins/{trade['id']}"
    taken = await _post(env, owner, f"{base}/offers/{best}/accept")
    assert taken.status_code == 200, taken.text
    assert [o["status"] for o in taken.json()["offers"]] == ["accepted", "declined"]
    late = await _offer(env, rival, rival_shop, trade["id"], 90_000)
    assert late.status_code == 409
    # The shop that lost hears about it; the winner is not told it ended.
    lost = (await env.client.get("/v1/me/notifications", headers=auth(rival))).json()
    assert "tradein.shop_closed" in [n["kind"] for n in lost["items"]], lost
    won = (await env.client.get("/v1/me/notifications", headers=auth(seller))).json()
    assert "tradein.shop_closed" not in [n["kind"] for n in won["items"]], won

    shop_url = f"/businesses/{shop['id']}/trade-ins/{trade['id']}"
    other_url = f"/businesses/{rival_shop['id']}/trade-ins/{trade['id']}"
    assert (await _post(env, rival, f"{other_url}/revise", json={"amount": 1})).status_code == 409
    revised = await _post(env, seller, f"{shop_url}/revise", json={"amount": 45_000})
    assert revised.json()["my_offer"]["revised_amount"] == 45_000
    waiting = await _post(env, owner, f"{base}/handover")
    assert waiting.json()["code"] == "tradein.revision_pending"
    agreed = await _post(env, owner, f"{base}/revision", json={"agree": True})
    assert agreed.json()["offers"][0]["amount"] == 45_000, agreed.text

    code = (await _post(env, owner, f"{base}/handover")).json()["code"]
    wrong = await _post(env, seller, f"{shop_url}/complete", json={"code": "ABCDEFGHJKMN"})
    assert wrong.json()["code"] == "tradein.code_wrong"
    done = await _post(env, seller, f"{shop_url}/complete", json={"code": code})
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "completed"
    assert done.json()["received_device_id"] == device["id"]
    assert (await _mine(env, owner, trade["id"]))["status"] == "completed"
    gone = await env.client.get(f"/v1/me/devices/{device['id']}", headers=auth(owner))
    assert gone.status_code == 404

    # The shop can now list it with its Passport: the loop closes.
    listing = await _published(env, seller, shop, device_id=device["id"])
    assert listing["passport_code"] == device["public_code"]

    staff = await staff_sign_in(env, admin_engine, "admin")
    numbers = await env.client.get("/v1/admin/listings/numbers", headers=auth(staff))
    assert numbers.json()["trade_ins_completed"] >= 1, numbers.text

    seller = await sign_in(env, seller["phone"])
    staff_view = await env.client.get(f"{board}?view=answered", headers=auth(seller))
    assert trade["id"] in [i["id"] for i in staff_view.json()["items"]]


async def test_upgrade_goes_to_one_shop_and_shows_the_difference(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=200)
    seller, shop = await _shop(env)
    rival, rival_shop = await _shop(env)
    await _verify(admin_engine, shop)
    await _verify(admin_engine, rival_shop)
    listing = await _published(env, seller, shop, price=200_000)
    owner = await sign_in(env)
    device = await _device(env, owner)

    own = await _ask(env, seller, await _device(env, seller), target_listing_id=listing["id"])
    assert own.json()["code"] == "tradein.own"
    trade = (await _ask(env, owner, device, target_listing_id=listing["id"])).json()
    assert trade["target"]["price"] == 200_000 and trade["target"]["available"]
    hidden = await _offer(env, rival, rival_shop, trade["id"], 10_000)
    assert hidden.status_code == 404
    await _offer(env, seller, shop, trade["id"], 60_000)
    seen = await _mine(env, owner, trade["id"])
    assert seen["offers"][0]["you_pay"] == 140_000

    withdrawn = await env.client.delete(
        f"/v1/businesses/{shop['id']}/trade-ins/{trade['id']}/offer", headers=auth(seller)
    )
    assert withdrawn.status_code == 204
    assert (await _mine(env, owner, trade["id"]))["offers"] == []


async def test_only_the_owner_and_the_sweep_end_them(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=200)
    owner = await sign_in(env)
    stranger = await sign_in(env)
    device = await _device(env, owner)
    other = await _device(env, stranger)
    assert (await _ask(env, owner, other)).status_code == 404

    first = (await _ask(env, owner, device)).json()
    peek = await env.client.get(f"/v1/me/trade-ins/{first['id']}", headers=auth(stranger))
    assert peek.status_code == 404
    assert (await _post(env, stranger, f"/me/trade-ins/{first['id']}/cancel")).status_code == 404
    ended = await _post(env, owner, f"/me/trade-ins/{first['id']}/cancel")
    assert ended.json()["status"] == "cancelled"

    # A device that moves on by another route closes its trade-in.
    second = (await _ask(env, owner, device)).json()
    code = (await _post(env, owner, f"/me/devices/{device['id']}/transfer")).json()["code"]
    await _post(env, stranger, "/me/devices/transfers/accept", json={"code": code})
    third = (await _ask(env, stranger, other)).json()
    async with get_sessionmaker()() as s, s.begin(), system_context(s):
        await flows.sweep(s, now=clock.utcnow())
    assert (await _mine(env, owner, second["id"]))["status"] == "cancelled"
    assert (await _mine(env, stranger, third["id"]))["status"] == "open"

    clock.advance(timedelta(days=15))
    async with get_sessionmaker()() as s, s.begin(), system_context(s):
        await flows.sweep(s, now=clock.utcnow())
    stranger = await sign_in(env, stranger["phone"])
    assert (await _mine(env, stranger, third["id"]))["status"] == "expired"


async def test_value_comes_from_what_was_seen_here(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=200)
    async with admin_engine.begin() as conn:
        model = (
            await conn.execute(
                text(
                    "INSERT INTO device_models (id, category_id, brand, name) VALUES "
                    "(gen_random_uuid(), (SELECT id FROM categories WHERE slug = 'smartphones'), "
                    "'Test', 'Value ' || substr(gen_random_uuid()::text, 1, 8)) RETURNING id"
                )
            )
        ).scalar_one()
    owner = await sign_in(env)
    device = await _device(env, owner, model_id=str(model), price_amount=150_000)
    url = f"/v1/me/devices/{device['id']}/value"

    empty = (await env.client.get(url, headers=auth(owner))).json()
    assert empty["state"] == "not_enough_data" and empty["resale"] is None
    assert empty["truth_label"] == "estimated" and empty["paid"] == 150_000

    for prices in ((90_000, 100_000), (110_000,)):
        tokens, shop = await _shop(env)
        for price in prices:
            await _published(env, tokens, shop, price=price, device_model_id=str(model))
    tokens_x, shop_x = await _shop(env)
    wrong = await _create(
        env,
        tokens_x,
        shop_x,
        category_id=await category_id(env, "laptops"),
        device_model_id=str(model),
    )
    assert wrong.json()["code"] == "device.model_invalid", wrong.text
    known = (await env.client.get(f"{url}?grade=b", headers=auth(owner))).json()
    assert known["state"] == "ok", known
    assert known["resale"]["mid"] == 100_000 and known["resale"]["shops"] == 2
    assert known["resale"]["confidence"] == "low" and known["resale"]["sales"] == 0
    assert known["history"][-1]["mid"] == 100_000

    guide = await env.client.get(
        f"/v1/businesses/{shop['id']}/price-guide?device_model_id={model}", headers=auth(tokens)
    )
    assert guide.json()["paid"] is None and guide.json()["state"] == "ok", guide.text

    # The resale view shows the value only when the owner put it in the link.
    async def link(include_value):  # type: ignore[no-untyped-def]
        made = await _post(
            env,
            owner,
            f"/me/devices/{device['id']}/share-grants",
            json={"scope": ["history"], "include_value": include_value},
        )
        assert made.status_code == 201, made.text
        assert made.json()["scope"] == ["history"]
        assert made.json()["value_included"] is include_value
        return made.json()["url"].rsplit("/", 1)[1]

    without = await link(False)
    assert (await env.client.get(f"/v1/public/shared/{without}/value")).status_code == 404
    with_value = await link(True)
    opened = (await env.client.get(f"/v1/public/shared/{with_value}")).json()
    assert opened["scope"] == ["history"] and opened["value_included"] is True
    shared = (await env.client.get(f"/v1/public/shared/{with_value}/value")).json()
    assert shared["value"]["state"] == "ok" and shared["value"]["paid"] is None
    assert shared["shop_records"] == 0

    plain = await _device(env, owner)
    none = await env.client.get(f"/v1/me/devices/{plain['id']}/value", headers=auth(owner))
    assert none.json()["state"] == "no_model"


async def test_trade_ins_follow_privacy_rights(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=200)
    owner = await sign_in(env)
    trade = (await _ask(env, owner, await _device(env, owner), note="my own words")).json()
    async with admin_engine.connect() as conn:
        user_id = (
            await conn.execute(
                text("SELECT user_id FROM trade_ins WHERE id = :i"), {"i": trade["id"]}
            )
        ).scalar_one()
    async with get_sessionmaker()() as s, s.begin():
        data = await privacy.build_export(s, user_id, now=clock.utcnow())
    assert "my own words" in str(data)
    async with get_sessionmaker()() as s, s.begin(), system_context(s):
        await privacy.erase_rows(
            s, Hasher.from_settings(get_settings()), user_id, now=clock.utcnow()
        )
    async with admin_engine.connect() as conn:
        left = await conn.execute(
            text("SELECT count(*) FROM trade_ins WHERE id = :i"), {"i": trade["id"]}
        )
        assert left.scalar_one() == 0
