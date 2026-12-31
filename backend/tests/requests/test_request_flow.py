"""Sprint 4 exit: a guest describes a cracked screen and three shops are notified."""

import random
from datetime import timedelta

import pytest
from app.core import clock

from tests.conftest import auth, make_image, sign_in
from tests.s4 import Worker, at_daytime, guest, headers, opted_in_shop, request_body

pytestmark = pytest.mark.db


async def test_guest_request_reaches_three_shops_within_a_minute(make_env) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env(request_fanout_size=3, otp_ip_limit=100)
    # A spot of its own: the database is shared, and nearer leftover shops would take these places.
    lat, lng = -1.95 + random.uniform(-0.02, 0.02), 30.058 + random.uniform(-0.02, 0.02)
    shops = [
        await opted_in_shop(env, district="NYARUGENGE", lat=lat - i / 100_000, lng=lng)
        for i in range(3)
    ]
    token, phone = await guest(env)
    body = await request_body(env, district="NYARUGENGE", lat=lat, lng=lng, share_phone=True)
    start = clock.utcnow()

    r = await env.client.post(
        "/v1/requests", json=body, headers=headers(**{"X-Guest-Token": token})
    )
    assert r.status_code == 201, r.text
    created = r.json()
    assert created["status"] == "open"

    worker = Worker(env)
    await worker.drain()
    assert clock.utcnow() - start < timedelta(minutes=1)

    tracked = (await env.client.get(f"/v1/public/requests/track/{created['track_token']}")).json()
    assert tracked["status"] == "matched" and tracked["recipient_count"] == 3

    to_shops = [m for m in worker.sent if m.template_key == "request.new_for_shop"]
    assert len(to_shops) == 3
    assert all("/stop/" in m.variables["stop_link"] for m in to_shops)
    # nothing a person typed, and no customer number, goes to providers
    assert all(phone not in str(m.variables) for m in to_shops)
    assert [m.recipient for m in worker.sent if m.template_key == "request.received"] == [phone]

    mine = [s for s in shops if s[1]["id"] in {x["business_id"] for x in tracked["shops"]}]
    tokens, shop = mine[0]
    inbox = (
        await env.client.get(f"/v1/businesses/{shop['id']}/requests", headers=auth(tokens))
    ).json()
    assert [i["id"] for i in inbox["items"]] == [created["id"]]
    detail_url = f"/v1/businesses/{shop['id']}/requests/{created['id']}"
    detail = (await env.client.get(detail_url, headers=auth(tokens))).json()
    assert detail["my_status"] == "viewed"
    assert detail["customer_phone"] is None  # not until the shop says it can help

    yes = await env.client.post(
        f"{detail_url}/respond", json={"action": "interested"}, headers=auth(tokens)
    )
    assert yes.json()["customer_phone"] == phone
    await worker.drain()
    assert worker.sent[-1].template_key == "request.shop_interested"

    # re-running the worker sends nothing twice
    count = len(worker.sent)
    await worker.drain()
    assert len(worker.sent) == count

    # in-app for the shop owner
    feed = (await env.client.get("/v1/me/notifications", headers=auth(tokens))).json()
    assert feed["unread"] == 1 and feed["items"][0]["kind"] == "request.new"
    await env.client.post("/v1/me/notifications/read-all", headers=auth(tokens))
    feed = (await env.client.get("/v1/me/notifications", headers=auth(tokens))).json()
    assert feed["unread"] == 0

    cancelled = await env.client.post(f"/v1/public/requests/track/{created['track_token']}/cancel")
    assert cancelled.json()["status"] == "cancelled"
    hidden = (await env.client.get(detail_url, headers=auth(tokens))).json()
    assert hidden["customer_phone"] is None


async def test_other_shops_and_bad_tokens_see_nothing(make_env) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env(request_fanout_size=1, otp_ip_limit=100)
    await opted_in_shop(env, district="RUBAVU", lat=-1.68, lng=29.26)
    token, _ = await guest(env)
    body = await request_body(env, district="RUBAVU")
    r = await env.client.post(
        "/v1/requests", json=body, headers=headers(**{"X-Guest-Token": token})
    )
    assert r.status_code == 201, r.text
    await Worker(env).drain()

    outsider, shop = await opted_in_shop(env, district="RUSIZI", lat=-2.48, lng=28.9)
    url = f"/v1/businesses/{shop['id']}/requests/{r.json()['id']}"
    assert (await env.client.get(url, headers=auth(outsider))).status_code == 404
    bad = r.json()["track_token"][:-4] + "0000"
    assert (await env.client.get(f"/v1/public/requests/track/{bad}")).status_code == 404
    other = await sign_in(env)
    assert (
        await env.client.get(f"/v1/me/requests/{r.json()['id']}", headers=auth(other))
    ).status_code == 404


async def test_guest_requests_merge_into_the_account(make_env) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env(otp_ip_limit=100)
    token, phone = await guest(env)
    body = await request_body(env, district="BURERA", notify_channels=[])
    r = await env.client.post(
        "/v1/requests", json=body, headers=headers(**{"X-Guest-Token": token})
    )
    assert r.status_code == 201, r.text
    tokens = await sign_in(env, phone)
    mine = (await env.client.get("/v1/me/requests", headers=auth(tokens))).json()
    assert [i["id"] for i in mine["items"]] == [r.json()["id"]]


async def test_no_shop_means_unmatched_and_no_opt_in_means_silence(make_env) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env(otp_ip_limit=100)
    token, phone = await guest(env)
    body = await request_body(env, district="NYAGATARE", notify_channels=[])
    r = await env.client.post(
        "/v1/requests", json=body, headers=headers(**{"X-Guest-Token": token})
    )
    worker = Worker(env)
    await worker.drain()
    tracked = (await env.client.get(f"/v1/public/requests/track/{r.json()['track_token']}")).json()
    assert tracked["status"] == "unmatched"
    # The outbox is shared, so this worker may also send what earlier tests queued.
    # Judge only what belongs to this guest and this request.
    ours = (phone, r.json()["id"], r.json()["track_token"])
    assert [m for m in worker.sent if any(x in f"{m.recipient} {m.variables}" for x in ours)] == []


async def test_validation_idempotency_and_daily_limit(make_env) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env(request_daily_limit=2, otp_ip_limit=100)
    tokens = await sign_in(env)
    body = await request_body(env, district="GICUMBI")

    for bad in (
        {"accept_terms": False},
        {"fault_code": "not_cooling"},
        {"description": "short"},
        {"lat": -1.9},
    ):
        r = await env.client.post(
            "/v1/requests", json={**body, **bad}, headers=headers(**auth(tokens))
        )
        assert r.status_code == 422, (bad, r.text)

    same = headers(**auth(tokens))
    first = await env.client.post("/v1/requests", json=body, headers=same)
    again = await env.client.post("/v1/requests", json=body, headers=same)
    assert first.status_code == again.status_code == 201
    assert first.json()["id"] == again.json()["id"]
    assert (
        await env.client.post("/v1/requests", json=body, headers=headers(**auth(tokens)))
    ).status_code == 201
    limited = await env.client.post("/v1/requests", json=body, headers=headers(**auth(tokens)))
    assert limited.status_code == 429
    anonymous = await env.client.post("/v1/requests", json=body, headers=headers())
    assert anonymous.status_code == 401


async def test_guest_photo_is_private_and_shown_to_the_owner(make_env) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env(otp_ip_limit=100)
    token, _ = await guest(env)
    head = {"X-Guest-Token": token}
    data = make_image(gps=True)
    created = await env.client.post(
        "/v1/guest/media",
        json={"purpose": "request_photo", "content_type": "image/jpeg", "size_bytes": len(data)},
        headers=head,
    )
    assert created.status_code == 201, created.text
    target = created.json()["upload"]
    await env.client.put(target["url"], content=data, headers=target["headers"])
    done = await env.client.post(f"/v1/guest/media/{created.json()['id']}/complete", headers=head)
    assert done.status_code == 200, done.text

    body = await request_body(env, district="KARONGI", photo_media_ids=[created.json()["id"]])
    other, _ = await guest(env)
    stolen = await env.client.post(
        "/v1/requests", json=body, headers=headers(**{"X-Guest-Token": other})
    )
    assert stolen.status_code == 422
    ok = await env.client.post("/v1/requests", json=body, headers=headers(**head))
    assert ok.status_code == 201, ok.text
    assert len(ok.json()["photos"]) == 1

    no_shop_logo = await env.client.post(
        "/v1/guest/media",
        json={"purpose": "shop_logo", "content_type": "image/jpeg", "size_bytes": 100},
        headers=head,
    )
    assert no_shop_logo.status_code == 422


async def test_paused_shop_is_skipped(make_env) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env(otp_ip_limit=100, request_fanout_size=10)
    tokens, shop = await opted_in_shop(env, district="NGOMA", lat=-2.16, lng=30.54)
    r = await env.client.put(
        f"/v1/businesses/{shop['id']}/request-settings",
        json={"accepting": False},
        headers=auth(tokens),
    )
    assert r.status_code == 200, r.text
    token, _ = await guest(env)
    body = await request_body(env, district="NGOMA")
    await env.client.post("/v1/requests", json=body, headers=headers(**{"X-Guest-Token": token}))
    await Worker(env).drain()
    inbox = (
        await env.client.get(f"/v1/businesses/{shop['id']}/requests", headers=auth(tokens))
    ).json()
    assert inbox["items"] == [] and inbox["accepting"] is False


async def test_request_options_list_faults(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    options = (await env.client.get("/v1/public/request-options", params={"lang": "en"})).json()
    by_slug = {o["slug"]: o for o in options}
    assert "screen_broken" in by_slug["smartphones"]["faults"]
    assert by_slug["fridges"]["faults"][-1] == "other"
    assert "screens" not in by_slug  # parts are not repair requests
