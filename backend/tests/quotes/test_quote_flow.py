"""Sprint 5 exit: request -> 3 quotes -> approve, and the approved quote is immutable."""

import pytest
from app.core import clock
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import auth
from tests.quotes.helpers import idem, matched_request, quote_body, send_quote

pytestmark = pytest.mark.db


async def test_request_three_quotes_approve(make_env, admin_engine, app_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    owners, token, phone, created, worker = await matched_request(env)
    rid = created["id"]
    guest_h = {"X-Guest-Token": token}

    clock.advance(__import__("datetime").timedelta(minutes=5))
    prices = [30000, 20000, 45000]
    sent = []
    for (tokens, shop), part in zip(owners, prices, strict=True):
        sent.append(
            await send_quote(
                env,
                tokens,
                shop,
                rid,
                total_part=part,
                warranty_days=30 + 30 * len(sent),
                turnaround_hours=24 - 6 * len(sent),
            )
        )
    await worker.drain()
    got = [m for m in worker.sent if m.template_key == "quote.received" and m.recipient == phone]
    assert len(got) == 3, [(m.recipient, m.variables) for m in got]

    # the customer compares
    r = await env.client.get(f"/v1/public/requests/track/{created['track_token']}/quotes")
    assert r.status_code == 200, r.text
    compare = r.json()
    assert len(compare["quotes"]) == 3 and compare["approved_quote_id"] is None
    cheapest = min(compare["quotes"], key=lambda q: q["total_amount"])
    assert "lowest_price" in cheapest["badges"]
    assert any("longest_warranty" in q["badges"] for q in compare["quotes"])
    assert all(q["part_quality"]["grade"] == "oem" for q in compare["quotes"])

    pick = compare["quotes"][1]
    # approving without the version they saw is refused; so is a stale one
    no_match = await env.client.post(
        f"/v1/quotes/{pick['id']}/approve", headers={**guest_h, **idem()}
    )
    assert no_match.status_code == 428
    stale = await env.client.post(
        f"/v1/quotes/{pick['id']}/approve", headers={**guest_h, **idem(), "If-Match": '"hdead"'}
    )
    assert stale.status_code == 412

    key = idem()
    ok = await env.client.post(
        f"/v1/quotes/{pick['id']}/approve", headers={**guest_h, **key, "If-Match": pick["etag"]}
    )
    assert ok.status_code == 200, ok.text
    done = ok.json()
    assert done["approved_quote_id"] == pick["id"] and done["request_status"] == "approved"
    states = sorted(q["status"] for q in done["quotes"])
    assert states == ["approved", "not_chosen", "not_chosen"]
    assert next(q for q in done["quotes"] if q["id"] == pick["id"])["snapshot"]["sha256"]

    # replay with the same key is the same answer, a second approval of another quote is refused
    again = await env.client.post(
        f"/v1/quotes/{pick['id']}/approve", headers={**guest_h, **key, "If-Match": pick["etag"]}
    )
    assert again.status_code == 200 and again.json()["approved_quote_id"] == pick["id"]
    other = next(q for q in done["quotes"] if q["id"] != pick["id"])
    refused = await env.client.post(
        f"/v1/quotes/{other['id']}/approve",
        headers={**guest_h, **idem(), "If-Match": other["etag"]},
    )
    assert refused.status_code == 409

    await worker.drain()
    keys = [m.template_key for m in worker.sent]
    assert "quote.approved_for_shop" in keys
    assert any(
        m.template_key == "quote.approved_for_customer" and m.recipient == phone
        for m in worker.sent
    )

    await _assert_immutable(admin_engine, app_engine, pick["id"])


async def _assert_immutable(
    admin_engine: AsyncEngine, app_engine: AsyncEngine, quote_id: str
) -> None:
    attempts = [
        "UPDATE quotes SET total_amount = 1 WHERE id = :q",
        "UPDATE quotes SET status = 'sent' WHERE id = :q",
        "UPDATE quote_lines SET unit_amount = 1, amount = 1 WHERE quote_id = :q",
        "DELETE FROM quote_lines WHERE quote_id = :q",
        "UPDATE quote_snapshots SET attribution = 'shop_owned' WHERE quote_id = :q",
        "DELETE FROM quote_snapshots WHERE quote_id = :q",
        "TRUNCATE quote_snapshots",
    ]
    for engine in (admin_engine, app_engine):
        for sql in attempts:
            with pytest.raises(DBAPIError):
                async with engine.begin() as conn:
                    await conn.execute(
                        text("SELECT set_config('app.platform_roles','system',true)")
                    )
                    await conn.execute(text(sql), {"q": quote_id} if ":q" in sql else {})


async def test_snapshot_records_attribution(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    owners, token, _, created, _ = await matched_request(env, shops=1)
    tokens, shop = owners[0]
    sent = await send_quote(env, tokens, shop, created["id"])
    r = await env.client.post(
        f"/v1/quotes/{sent['id']}/approve",
        headers={"X-Guest-Token": token, **idem(), "If-Match": sent["etag"]},
    )
    assert r.status_code == 200, r.text
    async with admin_engine.connect() as conn:
        row = (
            await conn.execute(
                text(
                    "SELECT attribution, attribution_basis, body FROM quote_snapshots "
                    "WHERE quote_id = :q"
                ),
                {"q": sent["id"]},
            )
        ).one()
    assert (row[0], row[1]) == ("platform", "rekebo_request")
    assert row[2]["shop"]["id"] == shop["id"] and "phone" not in str(row[2])


async def test_etag_and_idempotency_on_shop_endpoints(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    owners, _, _, created, _ = await matched_request(env, shops=1)
    tokens, shop = owners[0]
    base = f"/v1/businesses/{shop['id']}/quotes"
    key = idem()
    first = await env.client.post(
        base, json=quote_body(created["id"]), headers={**auth(tokens), **key}
    )
    assert first.status_code == 201
    replay = await env.client.post(
        base, json=quote_body(created["id"]), headers={**auth(tokens), **key}
    )
    assert replay.status_code == 201 and replay.json()["id"] == first.json()["id"]
    twin = await env.client.post(
        base, json=quote_body(created["id"]), headers={**auth(tokens), **idem()}
    )
    assert twin.status_code == 409 and twin.json()["code"] == "quote.draft_exists"

    url = f"{base}/{first.json()['id']}"
    body = quote_body(created["id"], total_part=99000)
    del body["request_id"]
    assert (await env.client.put(url, json=body, headers=auth(tokens))).status_code == 428
    edited = await env.client.put(
        url, json=body, headers={**auth(tokens), "If-Match": first.headers["ETag"]}
    )
    assert edited.status_code == 200 and edited.json()["total_amount"] == 104000
    stale = await env.client.put(
        url, json=body, headers={**auth(tokens), "If-Match": first.headers["ETag"]}
    )
    assert stale.status_code == 412

    sent = await env.client.post(
        f"{url}/send", headers={**auth(tokens), **idem(), "If-Match": edited.headers["ETag"]}
    )
    assert sent.status_code == 200 and sent.json()["status"] == "sent"
    locked = await env.client.put(
        url, json=body, headers={**auth(tokens), "If-Match": sent.headers["ETag"]}
    )
    assert locked.status_code == 409 and locked.json()["code"] == "quote.not_editable"


async def test_revision_supersedes_only_when_sent(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    owners, token, _, created, _ = await matched_request(env, shops=1)
    tokens, shop = owners[0]
    first = await send_quote(env, tokens, shop, created["id"])
    base = f"/v1/businesses/{shop['id']}/quotes"
    rev = await env.client.post(f"{base}/{first['id']}/revise", headers={**auth(tokens), **idem()})
    assert rev.status_code == 201 and rev.json()["status"] == "draft"
    # until the revision is sent the customer still sees, and may approve, the first quote
    view = (
        await env.client.get(f"/v1/public/requests/track/{created['track_token']}/quotes")
    ).json()
    assert [q["id"] for q in view["quotes"]] == [first["id"]]
    await env.client.post(
        f"{base}/{rev.json()['id']}/send",
        headers={**auth(tokens), **idem(), "If-Match": rev.headers["ETag"]},
    )
    view = (
        await env.client.get(f"/v1/public/requests/track/{created['track_token']}/quotes")
    ).json()
    assert [q["id"] for q in view["quotes"]] == [rev.json()["id"]]
    late = await env.client.post(
        f"/v1/quotes/{first['id']}/approve",
        headers={"X-Guest-Token": token, **idem(), "If-Match": first["etag"]},
    )
    assert late.status_code == 409 and late.json()["code"] == "quote.superseded"


async def test_expired_quote_cannot_be_approved(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100, guest_session_ttl_seconds=10**7)
    owners, token, _, created, _ = await matched_request(env, shops=1)
    tokens, shop = owners[0]
    sent = await send_quote(env, tokens, shop, created["id"], valid_days=1)
    clock.advance(__import__("datetime").timedelta(days=2))
    r = await env.client.post(
        f"/v1/quotes/{sent['id']}/approve",
        headers={"X-Guest-Token": token, **idem(), "If-Match": sent["etag"]},
    )
    assert r.status_code == 409 and r.json()["code"] == "quote.expired", r.text
    async with admin_engine.connect() as conn:  # the refusal still recorded the expiry
        status = (
            await conn.execute(text("SELECT status FROM quotes WHERE id = :q"), {"q": sent["id"]})
        ).scalar_one()
    assert status == "expired"


async def test_quote_privacy_between_shops_and_customers(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    owners, _, _, created, _ = await matched_request(env, shops=2)
    (ta, a), (tb, b) = owners
    draft = await env.client.post(
        f"/v1/businesses/{a['id']}/quotes",
        json=quote_body(created["id"]),
        headers={**auth(ta), **idem()},
    )
    assert draft.status_code == 201
    # another shop cannot read it, even knowing the id
    spy = await env.client.get(
        f"/v1/businesses/{b['id']}/quotes/{draft.json()['id']}", headers=auth(tb)
    )
    assert spy.status_code == 404
    # and the customer does not see drafts
    view = (
        await env.client.get(f"/v1/public/requests/track/{created['track_token']}/quotes")
    ).json()
    assert view["quotes"] == []
    # a shop that was not sent the request cannot quote it
    stranger = await env.client.post(
        f"/v1/businesses/{b['id']}/quotes",
        json=quote_body("00000000-0000-7000-8000-000000000000"),
        headers={**auth(tb), **idem()},
    )
    assert stranger.status_code == 404
