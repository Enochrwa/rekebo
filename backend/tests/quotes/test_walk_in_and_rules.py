"""Walk-ins, account merge, plan limit, metrics, cancellation and expiry sweep."""

from datetime import timedelta

import pytest
from app.core import clock
from app.db.session import get_sessionmaker
from app.workers import sweeps
from sqlalchemy import text

from tests.conftest import auth, sign_in
from tests.quotes.helpers import idem, line, matched_request, quote_body, send_quote
from tests.s3 import category_id, staff_sign_in
from tests.s4 import at_daytime, guest, opted_in_shop

pytestmark = pytest.mark.db


async def _walk_in_body(env, phone, **over):  # type: ignore[no-untyped-def]
    return {
        "customer_phone": phone,
        "category_id": await category_id(env, "smartphones"),
        "description": "Customer at the counter: charging port is loose",
        "lines": [line("labour", 8000)],
        "warranty_days": 14,
        "turnaround_hours": 3,
        **over,
    }


async def test_walk_in_flow_and_customer_approval(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env(otp_ip_limit=100, request_fanout_size=500)
    tokens, shop = await opted_in_shop(env, district="RUBAVU", lat=-1.72, lng=29.27)
    phone = env.new_phone()
    r = await env.client.post(
        f"/v1/businesses/{shop['id']}/walk-ins",
        json=await _walk_in_body(env, phone),
        headers={**auth(tokens), **idem()},
    )
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["quote"]["status"] == "sent" and out["quote"]["walk_in"] is True
    assert out["track_url"] and "/track/" in out["track_url"]
    token = out["track_url"].rsplit("/track/", 1)[1]

    # the customer opens the QR, proves the phone with a code and approves
    view = (await env.client.get(f"/v1/public/requests/track/{token}/quotes")).json()
    assert len(view["quotes"]) == 1
    gtoken, _ = await guest(env, phone)
    quote = view["quotes"][0]
    ok = await env.client.post(
        f"/v1/quotes/{quote['id']}/approve",
        headers={"X-Guest-Token": gtoken, **idem(), "If-Match": quote["etag"]},
    )
    assert ok.status_code == 200, ok.text
    async with admin_engine.connect() as conn:
        row = (
            await conn.execute(
                text(
                    "SELECT attribution, attribution_basis FROM quote_snapshots WHERE quote_id=:q"
                ),
                {"q": quote["id"]},
            )
        ).one()
    assert tuple(row) == ("shop_owned", "walk_in")


async def test_guest_quotes_merge_into_the_account(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    owners, _, phone, created, _ = await matched_request(env, shops=1)
    tokens, shop = owners[0]
    sent = await send_quote(env, tokens, shop, created["id"])
    me = await sign_in(env, phone)
    r = await env.client.get(f"/v1/me/requests/{created['id']}/quotes", headers=auth(me))
    assert r.status_code == 200 and [q["id"] for q in r.json()["quotes"]] == [sent["id"]]
    ok = await env.client.post(
        f"/v1/quotes/{sent['id']}/approve",
        headers={**auth(me), **idem(), "If-Match": sent["etag"]},
    )
    assert ok.status_code == 200 and ok.json()["request_status"] == "approved"
    mine = (await env.client.get("/v1/me/requests", headers=auth(me))).json()["items"]
    row = next(i for i in mine if i["id"] == created["id"])
    assert row["quote_count"] == 1 and row["approved_quote_id"] == sent["id"]


async def test_plan_limit_is_a_capability(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    owners, _, _, created, _ = await matched_request(env, shops=1)
    tokens, shop = owners[0]
    async with admin_engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE plan_capabilities SET value = '0'::jsonb "
                "WHERE capability = 'quotes.monthly_limit' AND plan_id IN "
                "(SELECT id FROM plans WHERE code = 'pilot')"
            )
        )
    try:
        base = f"/v1/businesses/{shop['id']}/quotes"
        d = await env.client.post(
            base, json=quote_body(created["id"]), headers={**auth(tokens), **idem()}
        )
        r = await env.client.post(
            f"{base}/{d.json()['id']}/send",
            headers={**auth(tokens), **idem(), "If-Match": d.headers["ETag"]},
        )
        assert r.status_code == 403 and r.json()["code"] == "entitlement.limit_reached"
    finally:
        async with admin_engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE plan_capabilities SET value = '50'::jsonb "
                    "WHERE capability = 'quotes.monthly_limit' AND plan_id IN "
                    "(SELECT id FROM plans WHERE code = 'pilot')"
                )
            )


async def test_cancelling_the_request_withdraws_open_quotes(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    owners, _, _, created, worker = await matched_request(env, shops=1)
    tokens, shop = owners[0]
    sent = await send_quote(env, tokens, shop, created["id"])
    r = await env.client.post(f"/v1/public/requests/track/{created['track_token']}/cancel")
    assert r.status_code == 200
    await worker.drain()
    async with admin_engine.connect() as conn:
        status = (
            await conn.execute(text("SELECT status FROM quotes WHERE id=:q"), {"q": sent["id"]})
        ).scalar_one()
    assert status == "withdrawn"


async def test_sweep_expires_quotes_and_tells_the_shop(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    owners, _, _, created, worker = await matched_request(env, shops=1)
    tokens, shop = owners[0]
    sent = await send_quote(env, tokens, shop, created["id"], valid_days=1)
    clock.advance(timedelta(days=1, minutes=1))
    await sweeps.sweep(get_sessionmaker())
    await worker.drain()
    async with admin_engine.connect() as conn:
        status = (
            await conn.execute(text("SELECT status FROM quotes WHERE id=:q"), {"q": sent["id"]})
        ).scalar_one()
        kinds = (
            await conn.execute(text("SELECT kind FROM notifications WHERE kind='quote.expired'"))
        ).all()
    assert status == "expired" and kinds


async def test_quote_metrics_for_staff(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    owners, token, _, created, _ = await matched_request(env, shops=2)
    clock.advance(timedelta(minutes=12))
    sent = [await send_quote(env, t, s, created["id"]) for t, s in owners]
    await env.client.post(
        f"/v1/quotes/{sent[0]['id']}/approve",
        headers={"X-Guest-Token": token, **idem(), "If-Match": sent[0]["etag"]},
    )
    async with admin_engine.connect() as conn:
        seconds = (
            await conn.execute(
                text("SELECT min(sent_after_seconds) FROM quotes WHERE request_id = :r"),
                {"r": created["id"]},
            )
        ).scalar_one()
    assert seconds >= 12 * 60  # time to first quote is recorded per quote
    admin = await staff_sign_in(env, admin_engine, "admin")
    mod = await staff_sign_in(env, admin_engine, "moderator")
    agent = await staff_sign_in(env, admin_engine, "agent")
    assert (
        await env.client.get("/v1/admin/metrics/quotes", headers=auth(agent))
    ).status_code == 403
    for staff in (admin, mod):
        r = await env.client.get("/v1/admin/metrics/quotes", headers=auth(staff))
        assert r.status_code == 200, r.text
        m = r.json()
        assert m["quotes_sent"] >= 2 and m["requests_with_quote"] >= 1
        assert m["median_first_quote_seconds"] is not None  # shared DB: other tests count too
        assert m["by_status"]["approved"] >= 1 and m["acceptance_rate"] > 0
