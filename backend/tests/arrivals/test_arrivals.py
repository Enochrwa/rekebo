"""Sprint 30 exit: a verified shop posts an arrival, the people who asked hear about it once,
and nobody else's phone buzzes."""

from datetime import timedelta
from uuid import uuid4

import pytest
from app.core import clock
from app.db.session import get_sessionmaker
from app.workers.sweeps import sweep
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.conftest import Env, auth, make_image, sign_in, upload
from tests.s3 import category_id, shop_at, staff_sign_in
from tests.s4 import Worker, at_daytime, headers

pytestmark = pytest.mark.db


async def _shop(env: Env, admin: AsyncEngine, tier: str = "verified") -> tuple[dict, dict]:  # type: ignore[type-arg]
    owner = await sign_in(env)
    shop = await shop_at(
        env,
        owner,
        lat=-1.95,
        lng=30.06,
        category_ids=[await category_id(env, "smartphones")],
    )
    async with admin.begin() as conn:
        await conn.execute(
            text("UPDATE businesses SET verification_tier = :t WHERE id = :i"),
            {"t": tier, "i": shop["id"]},
        )
    return owner, shop


async def _body(env: Env, owner: dict, **over: object) -> dict:  # type: ignore[type-arg]
    photo = await upload(env, owner, purpose="arrival_photo", data=make_image((900, 700)))
    assert photo["purpose"] == "shop_photo"  # /v1 keeps the values it already had
    return {
        "category_id": await category_id(env, "smartphones"),
        "title": "Tecno Camon 30",
        "lang": "en",
        "condition": "new",
        "price": 250_000,
        "quantity": 3,
        "photo_ids": [photo["id"]],
        **over,
    }


async def _arrive(env: Env, owner: dict, shop: dict, **over: object) -> dict:  # type: ignore[type-arg]
    r = await env.client.post(
        f"/v1/businesses/{shop['id']}/arrivals",
        json=await _body(env, owner, **over),
        headers=headers(**auth(owner)),
    )
    assert r.status_code == 201, r.text
    return r.json()["arrival"]  # type: ignore[no-any-return]


async def _patch(env: Env, owner: dict, shop: dict, item: dict, **changes: object) -> dict:  # type: ignore[type-arg]
    r = await env.client.patch(
        f"/v1/businesses/{shop['id']}/arrivals/{item['id']}", json=changes, headers=auth(owner)
    )
    assert r.status_code == 200, r.text
    return r.json()["arrival"]  # type: ignore[no-any-return]


async def _follow(env: Env, who: dict, kind: str, target: str) -> None:  # type: ignore[type-arg]
    r = await env.client.put(f"/v1/me/follows/{kind}/{target}", headers=auth(who))
    assert r.status_code == 200, r.text


async def _prefs(env: Env, who: dict, **over: bool) -> None:  # type: ignore[type-arg]
    body = {"follow_alerts": True, "push_new": False, "upgrade_suggestions": False, **over}
    r = await env.client.put("/v1/me/arrivals/preferences", json=body, headers=auth(who))
    assert r.status_code == 200, r.text


async def _notices(env: Env, who: dict) -> list[str]:  # type: ignore[type-arg]
    r = await env.client.get("/v1/me/notifications", headers=auth(who))
    assert r.status_code == 200, r.text
    return [n["kind"] for n in r.json()["items"] if n["kind"].startswith("arrival.")]


async def _pushes(admin: AsyncEngine, who: dict) -> int:  # type: ignore[type-arg]
    async with admin.connect() as conn:
        found = await conn.execute(
            text(
                "SELECT count(*) FROM outbox WHERE topic = 'push.send' AND "
                "payload->>'kind' LIKE 'arrival.%' AND payload->>'user_id' = :u"
            ),
            {"u": who["user"]["id"]},
        )
        return int(found.scalar_one())


async def test_only_a_verified_shop_can_post_and_the_public_can_browse(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env()
    owner, shop = await _shop(env, admin_engine, tier="basic")
    url = f"/v1/businesses/{shop['id']}/arrivals"
    body = await _body(env, owner)
    r = await env.client.post(url, json=body, headers=headers(**auth(owner)))
    assert r.status_code == 409, r.text

    owner, shop = await _shop(env, admin_engine)
    item = await _arrive(env, owner, shop)
    url = f"/v1/businesses/{shop['id']}/arrivals"
    assert item["availability"] == "in_stock" and item["previous_price"] is None
    seen = (await env.client.get("/v1/public/arrivals", params={"q": "camon"})).json()
    assert item["id"] in [i["id"] for i in seen["items"]]
    one = await env.client.get(f"/v1/public/arrivals/{item['id']}")
    assert one.status_code == 200 and one.json()["photos"][0]["variants"]
    on_page = await env.client.get(f"/v1/public/businesses/{shop['slug']}/arrivals")
    assert [i["id"] for i in on_page.json()["items"]] == [item["id"]]

    r = await env.client.delete(f"{url}/{item['id']}", headers=auth(owner))
    assert r.status_code == 204
    assert (await env.client.get(f"/v1/public/arrivals/{item['id']}")).status_code == 404


async def test_shoes_and_clothes_have_categories_and_sizes(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    owner, shop = await _shop(env, admin_engine)
    sneakers = await category_id(env, "sneakers")
    item = await _arrive(env, owner, shop, category_id=sneakers, sizes=["42", "43", "42"])
    assert item["sizes"] == ["42", "43"]
    footwear = await category_id(env, "footwear")
    found = (await env.client.get("/v1/public/arrivals", params={"category_id": footwear})).json()
    assert item["id"] in [i["id"] for i in found["items"]]

    r = await env.client.post(
        f"/v1/businesses/{shop['id']}/arrivals",
        json=await _body(env, owner, sizes=["42"]),  # a phone has no size
        headers=headers(**auth(owner)),
    )
    assert r.status_code == 422, r.text


async def test_followers_hear_once_and_their_phones_stay_quiet_unless_asked(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env()
    owner, shop = await _shop(env, admin_engine)
    quiet, loud, muted, off = [await sign_in(env) for _ in range(4)]
    for who in (quiet, loud, muted, off):
        await _follow(env, who, "shop", shop["id"])
    await _follow(env, loud, "category", await category_id(env, "smartphones"))
    await _follow(env, muted, "category", await category_id(env, "smartphones"))
    await _prefs(env, loud, push_new=True)
    await _prefs(env, off, follow_alerts=False)
    r = await env.client.patch(
        f"/v1/me/follows/shop/{shop['id']}", json={"promos_muted": True}, headers=auth(muted)
    )
    assert r.status_code == 200, r.text

    first = await _arrive(env, owner, shop)
    await _arrive(env, owner, shop, title="A second phone")  # one per shop per day
    worker = Worker(env)
    await worker.drain()
    assert await _notices(env, quiet) == ["arrival.new"]
    assert await _notices(env, loud) == ["arrival.new"]
    assert await _notices(env, muted) == []
    assert await _notices(env, off) == []
    assert await _pushes(admin_engine, quiet) == 0
    assert await _pushes(admin_engine, loud) == 1

    mine = (await env.client.get("/v1/me/arrivals", headers=auth(quiet))).json()
    assert first["id"] in [i["id"] for i in mine["items"]]


async def test_a_drop_counts_down_then_tells_the_people_waiting(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env()
    owner, shop = await _shop(env, admin_engine)
    drops_at = clock.utcnow() + timedelta(hours=1)
    item = await _arrive(env, owner, shop, drops_at=drops_at.isoformat())
    assert item["availability"] == "upcoming"
    public = (await env.client.get(f"/v1/public/arrivals/{item['id']}")).json()
    assert public["quantity"] is None  # stock is not shown before it goes on sale

    fan = await sign_in(env)
    url = f"/v1/me/arrivals/{item['id']}/reminder"
    assert (await env.client.put(url, headers=auth(fan))).status_code == 204
    assert (await env.client.put(url, headers=auth(fan))).status_code == 204
    watches = (await env.client.get("/v1/me/arrivals/watches", headers=auth(fan))).json()
    assert watches["items"][0]["reminder"] and not watches["items"][0]["saved"]
    mine = await env.client.get(f"/v1/businesses/{shop['id']}/arrivals", headers=auth(owner))
    assert mine.json()["items"][0]["reminders"] == 5  # one person reads as "a few"

    worker = Worker(env)
    await worker.drain()
    assert await _notices(env, fan) == []
    clock.advance(timedelta(hours=2))
    await worker.drain()
    fan = await sign_in(env, fan["phone"])
    assert await _notices(env, fan) == ["arrival.drop"]
    assert await _pushes(admin_engine, fan) == 1
    late = await sign_in(env)
    assert (await env.client.put(url, headers=auth(late))).status_code == 409


async def test_saved_items_alert_on_restock_and_on_a_real_price_drop_only(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env()
    owner, shop = await _shop(env, admin_engine)
    item = await _arrive(env, owner, shop, price=100_000)
    fan = await sign_in(env)
    r = await env.client.put(f"/v1/me/arrivals/{item['id']}/saved", headers=auth(fan))
    assert r.status_code == 204, r.text
    worker = Worker(env)

    # Raising the price and lowering it back is not a discount.
    await _patch(env, owner, shop, item, price=150_000)
    seen = await _patch(env, owner, shop, item, price=100_000)
    assert seen["previous_price"] is None
    await worker.drain()
    assert await _notices(env, fan) == []

    seen = await _patch(env, owner, shop, item, price=90_000)
    assert seen["previous_price"] == 100_000
    await worker.drain()
    assert await _notices(env, fan) == ["arrival.price_drop"]

    await _patch(env, owner, shop, item, quantity=0)
    seen = await _patch(env, owner, shop, item, quantity=4)
    await worker.drain()
    assert sorted(await _notices(env, fan)) == ["arrival.price_drop", "arrival.restock"]


async def test_an_older_device_gets_a_suggestion_only_after_opting_in(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env()
    owner, shop = await _shop(env, admin_engine)
    phones = await category_id(env, "smartphones")
    old = await _insert_model(admin_engine, phones, "Spark 8", 2021)
    new = await _insert_model(admin_engine, phones, "Spark 30", 2025)
    fan = await sign_in(env)
    r = await env.client.post(
        "/v1/me/devices",
        json={"category_id": phones, "model_id": old},
        headers=headers(**auth(fan)),
    )
    assert r.status_code == 201, r.text
    await _arrive(env, owner, shop, device_model_id=new)
    worker = Worker(env)
    await worker.drain()
    got = (await env.client.get("/v1/me/arrivals/upgrades", headers=auth(fan))).json()
    assert got == {"enabled": False, "items": []}
    assert await _notices(env, fan) == []

    await _prefs(env, fan, upgrade_suggestions=True)
    item = await _arrive(env, owner, shop, device_model_id=new, title="Spark 30 in black")
    await worker.drain()
    assert await _notices(env, fan) == ["arrival.upgrade"]
    assert await _pushes(admin_engine, fan) == 0
    got = (await env.client.get("/v1/me/arrivals/upgrades", headers=auth(fan))).json()
    assert item["id"] in [u["arrival"]["id"] for u in got["items"]]


async def _insert_model(admin: AsyncEngine, category: str, name: str, year: int) -> str:
    unique = f"{name} {uuid4().hex[:8]}"
    async with admin.begin() as conn:
        model = (
            await conn.execute(
                text(
                    "INSERT INTO device_models (id, category_id, brand, name) VALUES "
                    "(gen_random_uuid(), :c, 'Tecnotest', :n) RETURNING id::text"
                ),
                {"c": category, "n": unique},
            )
        ).scalar_one()
        await conn.execute(
            text(
                "INSERT INTO device_model_profiles (id, model_id, slug, status, release_year, "
                "truth_label) "
                "VALUES (gen_random_uuid(), CAST(:m AS uuid), :s, 'published', :y, 'estimated')"
            ),
            {"m": model, "s": f"m-{model}", "y": year},
        )
    return str(model)


async def test_a_drop_with_no_stock_is_announced_when_stock_arrives(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env()
    owner, shop = await _shop(env, admin_engine)
    drops_at = clock.utcnow() + timedelta(hours=1)
    item = await _arrive(env, owner, shop, drops_at=drops_at.isoformat(), quantity=0)
    fan = await sign_in(env)
    url = f"/v1/me/arrivals/{item['id']}/reminder"
    assert (await env.client.put(url, headers=auth(fan))).status_code == 204
    worker = Worker(env)
    clock.advance(timedelta(hours=2))
    await worker.drain()
    fan = await sign_in(env, fan["phone"])
    assert await _notices(env, fan) == []

    owner = await sign_in(env, owner["phone"])
    await _patch(env, owner, shop, item, quantity=2)
    await worker.drain()
    assert await _notices(env, fan) == ["arrival.drop"]


async def test_staff_can_hide_and_restore_a_reported_arrival(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    owner, shop = await _shop(env, admin_engine)
    item = await _arrive(env, owner, shop)
    fan = await sign_in(env)
    for _ in range(2):
        r = await env.client.post(
            f"/v1/arrivals/{item['id']}/reports", json={"reason": "scam"}, headers=auth(fan)
        )
        assert r.status_code == 204, r.text
    admin = await staff_sign_in(env, admin_engine, "admin")
    assert (await env.client.get("/v1/admin/arrivals", headers=auth(owner))).status_code == 403

    async def queued() -> dict:  # type: ignore[type-arg]
        rows = (await env.client.get("/v1/admin/arrivals", headers=auth(admin))).json()
        return next(r for r in rows if r["arrival"]["id"] == item["id"])

    assert (await queued())["reasons"] == ["scam"]
    url = f"/v1/admin/arrivals/{item['id']}"
    r = await env.client.post(url, json={"action": "hide"}, headers=auth(admin))
    assert r.status_code == 422
    r = await env.client.post(
        url, json={"action": "hide", "reason": "Not for sale"}, headers=auth(admin)
    )
    assert r.status_code == 204
    assert (await env.client.get(f"/v1/public/arrivals/{item['id']}")).status_code == 404
    assert (await queued())["status"] == "hidden"
    r = await env.client.post(url, json={"action": "restore"}, headers=auth(admin))
    assert r.status_code == 204
    assert (await env.client.get(f"/v1/public/arrivals/{item['id']}")).status_code == 200


async def test_removed_arrivals_and_their_photos_are_swept(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    owner, shop = await _shop(env, admin_engine)
    item = await _arrive(env, owner, shop)
    await env.client.delete(
        f"/v1/businesses/{shop['id']}/arrivals/{item['id']}", headers=auth(owner)
    )
    clock.advance(timedelta(days=91))
    await sweep(get_sessionmaker(), env.settings)
    async with admin_engine.connect() as conn:
        left = await conn.execute(
            text("SELECT count(*) FROM arrivals WHERE id = :i"), {"i": item["id"]}
        )
        assert left.scalar_one() == 0
