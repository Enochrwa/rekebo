"""Sprint 29 exit: a follower sees a shop's post; nobody gets a promotion without opting in."""

from datetime import UTC, datetime, timedelta

import pytest
from app.api.v1.meta import client_config
from app.core import clock
from app.db.session import get_sessionmaker
from app.modules.notifications.service import marketing
from app.workers.sweeps import sweep
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import Env, auth, make_image, sign_in, upload
from tests.s3 import category_id, shop_at, staff_sign_in
from tests.s4 import Worker, at_daytime, headers

pytestmark = pytest.mark.db

OFFER = "Screen repairs for Tecno phones at a lower price this week"


async def _verify(admin: AsyncEngine, shop_id: str) -> None:
    async with admin.begin() as conn:
        await conn.execute(
            text("UPDATE businesses SET verification_tier = 'verified' WHERE id = :i"),
            {"i": shop_id},
        )


async def _shop(env: Env, admin: AsyncEngine) -> tuple[dict, dict]:  # type: ignore[type-arg]
    owner = await sign_in(env)
    shop = await shop_at(
        env,
        owner,
        lat=-1.95,
        lng=30.06,
        category_ids=[await category_id(env, "smartphones")],
    )
    await _verify(admin, shop["id"])
    return owner, shop


async def _post(env: Env, owner: dict, shop: dict, **over: object) -> dict:  # type: ignore[type-arg]
    body = {"kind": "offer", "body": OFFER, "lang": "en", **over}
    r = await env.client.post(
        f"/v1/businesses/{shop['id']}/posts", json=body, headers=headers(**auth(owner))
    )
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


async def _follow(env: Env, who: dict, kind: str, target: str) -> None:  # type: ignore[type-arg]
    r = await env.client.put(f"/v1/me/follows/{kind}/{target}", headers=auth(who))
    assert r.status_code == 200, r.text


async def _feed(env: Env, who: dict, **params: object) -> dict:  # type: ignore[type-arg]
    r = await env.client.get("/v1/me/feed", params={"lang": "en", **params}, headers=auth(who))
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


async def _agree(env: Env, who: dict, channels: list[str], night: bool = False) -> dict:  # type: ignore[type-arg]
    r = await env.client.put(
        "/v1/me/marketing-consent",
        json={"channels": channels, "night_allowed": night, "version": 1, "lang": "en"},
        headers=auth(who),
    )
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


async def _promote(env: Env, owner: dict, shop: dict, post: dict):  # type: ignore[no-untyped-def, type-arg]
    return await env.client.post(
        f"/v1/businesses/{shop['id']}/posts/{post['post']['id']}/promotion",
        headers=headers(**auth(owner)),
    )


def _offers(worker: Worker) -> list:  # type: ignore[type-arg]
    return [m for m in worker.sent if m.template_key == "promo.offer"]


def _mine(worker: Worker, who: dict) -> list:  # type: ignore[type-arg]
    return [m for m in _offers(worker) if m.recipient == who["phone"]]


async def _log(admin: AsyncEngine, shop_post: str) -> list[tuple[str, str | None]]:
    async with admin.connect() as conn:
        rows = await conn.execute(
            text("SELECT status, reason FROM notification_log WHERE dedupe_key LIKE :k"),
            {"k": f"offer:{shop_post}:%"},
        )
        return [(r.status, r.reason) for r in rows]


# --- following and the feed -------------------------------------------------------------------


async def test_a_follower_sees_a_shops_post_and_nobody_else_does(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env()
    owner, shop = await _shop(env, admin_engine)
    fan, stranger = await sign_in(env), await sign_in(env)
    photo = await upload(env, owner, purpose="post_photo", data=make_image((900, 700), gps=True))
    await _follow(env, fan, "shop", shop["id"])
    await _follow(env, fan, "shop", shop["id"])  # repeating is harmless
    post = await _post(env, owner, shop, photo_ids=[photo["id"]])

    seen = await _feed(env, fan)
    assert [i["id"] for i in seen["items"]] == [post["post"]["id"]]
    assert seen["following"] == 1
    assert seen["items"][0]["shop"]["slug"] == shop["slug"]
    assert seen["items"][0]["photos"][0]["variants"]
    assert (await _feed(env, stranger))["items"] == []

    public = await env.client.get(f"/v1/public/businesses/{shop['slug']}/posts")
    assert public.json()["followers"] == 1 and len(public.json()["items"]) == 1
    mine = (await env.client.get("/v1/me/follows", headers=auth(fan))).json()
    assert mine["items"][0]["slug"] == shop["slug"]

    r = await env.client.delete(f"/v1/me/follows/shop/{shop['id']}", headers=auth(fan))
    assert r.status_code == 204
    assert (await _feed(env, fan))["items"] == []


async def test_feed_follows_groups_and_models_newest_first_in_pages(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env()
    owner, shop = await _shop(env, admin_engine)
    fan = await sign_in(env)
    phones = await category_id(env, "smartphones")
    tree = (await env.client.get("/v1/categories")).json()
    parent = next(n for n in tree if any(c["id"] == phones for c in n["children"]))
    model = (await env.client.get("/v1/device-models", headers=auth(fan))).json()[0]
    await _follow(env, fan, "category", parent["id"])
    await _follow(env, fan, "device_model", model["id"])
    in_group = await _post(env, owner, shop, category_id=phones)
    clock.advance(timedelta(seconds=5))
    for_model = await _post(env, owner, shop, device_model_id=model["id"], kind="update")
    clock.advance(timedelta(seconds=5))
    await _post(env, owner, shop)  # tagged with neither: only followers of the shop see it

    first = await _feed(env, fan, limit=1)
    second = await _feed(env, fan, limit=1, cursor=first["next_cursor"])
    assert first["items"][0]["id"] == for_model["post"]["id"]
    assert second["items"][0]["id"] == in_group["post"]["id"]
    assert second["next_cursor"] is None


async def test_following_unknown_things_and_the_limit(make_env, admin_engine: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(follow_limit=1)
    _, shop = await _shop(env, admin_engine)
    _, other = await _shop(env, admin_engine)
    fan = await sign_in(env)
    r = await env.client.put(f"/v1/me/follows/shop/{fan['user']['id']}", headers=auth(fan))
    assert r.status_code == 404
    await _follow(env, fan, "shop", shop["id"])
    r = await env.client.put(f"/v1/me/follows/shop/{other['id']}", headers=auth(fan))
    assert r.status_code == 409 and r.json()["code"] == "social.follow_limit"


async def test_switched_off_the_feature_disappears_but_leaving_still_works(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(social_enabled=False)
    who = await sign_in(env)
    assert (await env.client.get("/v1/me/feed", headers=auth(who))).status_code == 404
    assert (await client_config(env.settings)).flags["feed"] is False
    assert (await _agree(env, who, []))["offers_enabled"] is False


# --- posting and moderation --------------------------------------------------------------------


async def test_only_verified_shops_post_and_only_their_managers(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env(posts_daily_limit=1)
    owner = await sign_in(env)
    shop = await shop_at(env, owner, lat=-1.95, lng=30.06)
    body = {"kind": "update", "body": OFFER, "lang": "en"}
    url = f"/v1/businesses/{shop['id']}/posts"
    r = await env.client.post(url, json=body, headers=headers(**auth(owner)))
    assert r.status_code == 409 and r.json()["code"] == "social.verification_required"
    await _verify(admin_engine, shop["id"])
    stranger = await sign_in(env)
    r = await env.client.post(url, json=body, headers=headers(**auth(stranger)))
    assert r.status_code == 404

    key = headers(**auth(owner))
    first = await env.client.post(url, json=body, headers=key)
    again = await env.client.post(url, json=body, headers=key)
    assert first.status_code == again.status_code == 201
    assert first.json()["post"]["id"] == again.json()["post"]["id"]
    r = await env.client.post(url, json=body, headers=headers(**auth(owner)))
    assert r.status_code == 429

    # Someone else's photo cannot be attached.
    theirs = await upload(env, stranger, purpose="post_photo", data=make_image((400, 400)))
    r = await env.client.post(
        url, json={**body, "photo_ids": [theirs["id"]]}, headers=headers(**auth(owner))
    )
    assert r.status_code == 422

    r = await env.client.delete(f"{url}/{first.json()['post']['id']}", headers=auth(owner))
    assert r.status_code == 204
    assert (await env.client.get(url, headers=auth(owner))).json()["items"] == []


async def test_reports_reach_staff_and_a_hidden_post_leaves_every_feed(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env()
    owner, shop = await _shop(env, admin_engine)
    fan = await sign_in(env)
    await _follow(env, fan, "shop", shop["id"])
    post = await _post(env, owner, shop)
    post_id = post["post"]["id"]
    for _ in range(2):
        r = await env.client.post(
            f"/v1/posts/{post_id}/reports", json={"reason": "scam"}, headers=auth(fan)
        )
        assert r.status_code == 204, r.text
    admin = await staff_sign_in(env, admin_engine, "admin")
    queue = (await env.client.get("/v1/admin/posts", headers=auth(admin))).json()
    item = next(i for i in queue if i["post"]["id"] == post_id)
    assert item["reasons"] == ["scam"]
    assert (await env.client.get("/v1/admin/posts", headers=auth(owner))).status_code == 403

    url = f"/v1/admin/posts/{post_id}"
    r = await env.client.post(url, json={"action": "hide"}, headers=auth(admin))
    assert r.status_code == 422
    r = await env.client.post(
        url, json={"action": "hide", "reason": "Misleading price"}, headers=auth(admin)
    )
    assert r.status_code == 204
    assert (await _feed(env, fan))["items"] == []
    own = (await env.client.get(f"/v1/businesses/{shop['id']}/posts", headers=auth(owner))).json()
    assert own["items"][0]["status"] == "hidden"
    assert own["items"][0]["hidden_reason"] == "Misleading price"

    # A hidden post stays in the staff queue, so the decision can be undone.
    queue = (await env.client.get("/v1/admin/posts", headers=auth(admin))).json()
    item = next(i for i in queue if i["post"]["id"] == post_id)
    assert (item["status"], item["reasons"]) == ("hidden", [])
    r = await env.client.post(url, json={"action": "restore"}, headers=auth(admin))
    assert r.status_code == 204
    assert [i["post"]["id"] for i in (await _feed(env, fan))["items"]] == [post_id]
    queue = (await env.client.get("/v1/admin/posts", headers=auth(admin))).json()
    assert all(i["post"]["id"] != post_id for i in queue)


# --- consent to offers ---------------------------------------------------------------------------


async def test_consent_is_separate_and_keeps_proof_that_cannot_be_rewritten(
    make_env, admin_engine: AsyncEngine, app_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    who = await sign_in(env)
    start = await env.client.get("/v1/me/marketing-consent?lang=rw", headers=auth(who))
    assert start.json()["lang"] == "en"  # Kinyarwanda words are not written yet
    assert not any(c["granted"] for c in start.json()["channels"])
    r = await env.client.put(
        "/v1/me/marketing-consent",
        json={"channels": ["sms"], "version": 99, "lang": "en"},
        headers=auth(who),
    )
    assert r.status_code == 409

    await _agree(env, who, ["sms", "whatsapp"])
    await _agree(env, who, ["sms", "whatsapp"])  # unchanged: no new rows
    after = await _agree(env, who, ["sms"])
    assert len(after["history"]) == 2
    assert {c["channel"]: c["granted"] for c in after["channels"]} == {
        "whatsapp": False,
        "sms": True,
    }
    assert after["history"][0]["source"] == "web_settings"  # no X-Client header
    prefs = await env.client.get("/v1/me/notification-preferences", headers=auth(who))
    assert prefs.json()["opted_in"] == []  # offers consent is not a repair-message opt-in

    for sql in (
        "UPDATE marketing_consents SET night_allowed = true WHERE revoked_at IS NULL",
        "UPDATE marketing_consents SET revoked_at = NULL WHERE revoked_at IS NOT NULL",
        "DELETE FROM marketing_consents",
    ):
        with pytest.raises(DBAPIError):
            async with app_engine.begin() as conn:
                await conn.execute(text(sql))


async def test_nobody_else_can_read_my_follows(
    make_env, admin_engine: AsyncEngine, app_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    _, shop = await _shop(env, admin_engine)
    fan = await sign_in(env)
    await _follow(env, fan, "shop", shop["id"])
    async with app_engine.connect() as conn:
        assert (await conn.execute(text("SELECT count(*) FROM follows"))).scalar_one() == 0


# --- promotions ----------------------------------------------------------------------------------


async def test_promotions_are_off_until_switched_on(make_env, admin_engine: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env()
    owner, shop = await _shop(env, admin_engine)
    fan = await sign_in(env)
    await _follow(env, fan, "shop", shop["id"])
    await _agree(env, fan, ["sms"])
    post = await _post(env, owner, shop)
    r = await _promote(env, owner, shop, post)
    assert r.status_code == 409 and r.json()["code"] == "social.sends_disabled"


async def test_nobody_gets_a_promotion_without_opting_in(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env(marketing_sends_enabled=True)
    owner, shop = await _shop(env, admin_engine)
    agreed, silent, muted = await sign_in(env), await sign_in(env), await sign_in(env)
    for who in (agreed, silent, muted):
        await _follow(env, who, "shop", shop["id"])
    # Repair-message opt-in is not consent to offers.
    await env.client.put(
        "/v1/me/notification-preferences",
        json={"opted_in": ["sms", "whatsapp"]},
        headers=auth(silent),
    )
    await _agree(env, agreed, ["sms"])
    await _agree(env, muted, ["sms"])
    await env.client.patch(
        f"/v1/me/follows/shop/{shop['id']}", json={"promos_muted": True}, headers=auth(muted)
    )
    update = await _post(env, owner, shop, kind="update")
    assert (await _promote(env, owner, shop, update)).json()["code"] == "social.not_an_offer"
    post = await _post(env, owner, shop)
    url = f"/v1/businesses/{shop['id']}/posts/{post['post']['id']}/promotion"
    preview = (await env.client.get(url, headers=auth(owner))).json()
    assert preview == {
        "audience": 5,  # "a few": a small count is never exact
        "followers": 3,
        "can_send": True,
        "blocker": None,
        "next_allowed_at": None,
    }

    worker = Worker(env)
    assert (await _promote(env, owner, shop, post)).status_code == 202
    await worker.drain()
    assert len(_mine(worker, agreed)) == 1
    assert _mine(worker, silent) == [] and _mine(worker, muted) == []
    sent = _mine(worker, agreed)[0]
    assert sent.variables["shop"] == shop["name"]
    assert sent.variables["link"].endswith(f"/{shop['slug']}#news")
    assert "/stop/m-" in sent.variables["stop_link"]

    assert (await _promote(env, owner, shop, post)).json()["code"] == "social.already_promoted"
    another = await _post(env, owner, shop)
    assert (await _promote(env, owner, shop, another)).json()["code"] == "social.too_soon"


def _kigali(hour: int, day: int = 3) -> datetime:
    return datetime(2027, 2, day, hour - 2, 0, tzinfo=UTC)


async def test_an_evening_offer_waits_for_morning_unless_night_was_agreed(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    clock.advance(_kigali(20) - clock.utcnow())
    env = await make_env(marketing_sends_enabled=True)
    owner, shop = await _shop(env, admin_engine)
    day_only, night_ok = await sign_in(env), await sign_in(env)
    for who, night in ((day_only, False), (night_ok, True)):
        await _follow(env, who, "shop", shop["id"])
        await _agree(env, who, ["sms"], night=night)
    post = await _post(env, owner, shop)
    worker = Worker(env)
    assert (await _promote(env, owner, shop, post)).status_code == 202
    await worker.drain()
    assert len(_mine(worker, night_ok)) == 1
    assert _mine(worker, day_only) == []

    clock.advance(_kigali(6, day=4) - clock.utcnow())
    await worker.drain()
    assert _mine(worker, day_only) == []
    clock.advance(timedelta(hours=1, minutes=1))
    await worker.drain()
    assert len(_mine(worker, day_only)) == 1


@pytest.mark.parametrize("how", ["link", "reply", "unfollow", "hidden"])
async def test_a_held_offer_is_dropped_after_a_stop(
    make_env, admin_engine: AsyncEngine, how: str
) -> None:  # type: ignore[no-untyped-def]
    clock.advance(_kigali(20) - clock.utcnow())
    env = await make_env(marketing_sends_enabled=True, sms_inbound_secret="s" * 32)
    owner, shop = await _shop(env, admin_engine)
    fan = await sign_in(env)
    await _follow(env, fan, "shop", shop["id"])
    await _agree(env, fan, ["sms"])
    await env.client.put(
        "/v1/me/notification-preferences",
        json={"opted_in": ["sms"], "quiet_start_min": 0, "quiet_end_min": 0},
        headers=auth(fan),
    )
    post = await _post(env, owner, shop)
    worker = Worker(env)
    await _promote(env, owner, shop, post)
    await worker.drain()
    assert _mine(worker, fan) == []

    if how == "link":
        hasher = worker.deps.notifications.hasher
        digest = hasher.digest("notify-phone", fan["phone"])
        token = f"m-{digest.hex()}-{hasher.digest('stop-offers', digest.hex()).hex()[:32]}"
        r = await env.client.post("/v1/public/notifications/stop", json={"token": token})
        assert r.status_code == 204, r.text
    elif how == "reply":
        r = await env.client.post(
            "/v1/webhooks/sms-inbound",
            content=f"from={fan['phone'].lstrip('+')}&id=x{fan['phone']}&text=Unsubscribe",
            headers={
                "X-Webhook-Secret": "s" * 32,
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        assert r.status_code == 200, r.text
    elif how == "unfollow":
        await env.client.delete(f"/v1/me/follows/shop/{shop['id']}", headers=auth(fan))
    else:
        admin = await staff_sign_in(env, admin_engine, "admin")
        await env.client.post(
            f"/v1/admin/posts/{post['post']['id']}",
            json={"action": "hide", "reason": "Wrong price"},
            headers=auth(admin),
        )
    await worker.drain()
    confirmations = [
        m for m in worker.sent if m.template_key == "promo.stopped" and m.recipient == fan["phone"]
    ]
    assert len(confirmations) == (1 if how in ("link", "reply") else 0)

    clock.advance(timedelta(hours=12))
    await worker.drain()
    assert _mine(worker, fan) == []
    assert [s for s, _ in await _log(admin_engine, post["post"]["id"])] == ["suppressed"]
    # Stopping offers never stops repair messages.
    async with admin_engine.connect() as conn:
        opted = await conn.execute(
            text(
                "SELECT count(*) FROM notification_opt_ins WHERE phone_hash = :h "
                "AND revoked_at IS NULL"
            ),
            {"h": worker.deps.notifications.hasher.digest("notify-phone", fan["phone"])},
        )
        assert opted.scalar_one() == 1


async def test_one_person_gets_a_limited_number_of_offers_a_day(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env(marketing_sends_enabled=True, marketing_daily_cap=1)
    fan = await sign_in(env)
    await _agree(env, fan, ["sms"])
    worker = Worker(env)
    posts = []
    for _ in range(2):
        owner, shop = await _shop(env, admin_engine)
        await _follow(env, fan, "shop", shop["id"])
        posts.append(await _post(env, owner, shop))
        await _promote(env, owner, shop, posts[-1])
        await worker.drain()
    assert len(_mine(worker, fan)) == 1
    assert await _log(admin_engine, posts[1]["post"]["id"]) == [("suppressed", "frequency_cap")]


@pytest.mark.parametrize(
    ("hour", "night", "sends_at"),
    [(7, False, 7), (18, False, 18), (19, False, 7), (2, False, 7), (23, True, 23)],
)
def test_the_legal_hours(hour: int, night: bool, sends_at: int) -> None:
    allowed = marketing.next_allowed(_kigali(hour), night_allowed=night, own=None)
    assert (allowed.hour + 2) % 24 == sends_at


# --- data rights and retention ------------------------------------------------------------------


async def test_old_posts_are_deleted(make_env, admin_engine: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env()
    owner, shop = await _shop(env, admin_engine)
    post = await _post(env, owner, shop)
    clock.advance(timedelta(days=400))
    await sweep(get_sessionmaker(), env.settings)
    async with admin_engine.connect() as conn:
        left = await conn.execute(
            text("SELECT count(*) FROM shop_posts WHERE id = :i"), {"i": post["post"]["id"]}
        )
        assert left.scalar_one() == 0


async def test_a_photo_another_post_still_shows_survives_the_sweep(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env()
    owner, shop = await _shop(env, admin_engine)
    photo = await upload(env, owner, purpose="post_photo", data=make_image((500, 500)))
    await _post(env, owner, shop, photo_ids=[photo["id"]])
    clock.advance(timedelta(days=300))
    owner = await sign_in(env, owner["phone"])
    newer = await _post(env, owner, shop, photo_ids=[photo["id"]])
    clock.advance(timedelta(days=100))
    await sweep(get_sessionmaker(), env.settings)
    public = await env.client.get(f"/v1/public/businesses/{shop['slug']}/posts")
    assert [p["id"] for p in public.json()["items"]] == [newer["post"]["id"]]
    assert public.json()["items"][0]["photos"]
