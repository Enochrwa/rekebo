"""Sprint 6 exit: approved quote -> repair with evidence -> collected -> review, plus the rules
around it (gates, privacy, moderation, auto-close)."""

from datetime import timedelta

import pytest
from app.core import clock
from app.db.session import get_sessionmaker
from app.workers import sweeps

from tests.conftest import auth, make_image, sign_in, upload
from tests.quotes.helpers import idem, matched_request, send_quote
from tests.s3 import staff_sign_in

pytestmark = pytest.mark.db


async def approved_ticket(env):  # type: ignore[no-untyped-def]
    owners, token, phone, created, worker = await matched_request(env, shops=1)
    (tokens, shop) = owners[0]
    clock.advance(timedelta(minutes=5))
    await send_quote(env, tokens, shop, created["id"])
    await worker.drain()
    guest_h = {"X-Guest-Token": token}
    compare = (
        await env.client.get(f"/v1/public/requests/track/{created['track_token']}/quotes")
    ).json()
    pick = compare["quotes"][0]
    ok = await env.client.post(
        f"/v1/quotes/{pick['id']}/approve", headers={**guest_h, **idem(), "If-Match": pick["etag"]}
    )
    assert ok.status_code == 200, ok.text
    await worker.drain()
    mine = await env.client.get("/v1/me/tickets", headers=guest_h)
    assert mine.status_code == 200, mine.text
    (ticket,) = mine.json()["items"]
    return tokens, shop, guest_h, phone, worker, ticket


async def shop_move(env, tokens, shop, ticket_id, to, etag, **extra):  # type: ignore[no-untyped-def]
    return await env.client.post(
        f"/v1/businesses/{shop['id']}/tickets/{ticket_id}/transition",
        json={"to": to, **extra},
        headers={**auth(tokens), "If-Match": etag},
    )


async def shop_get(env, tokens, shop, ticket_id):  # type: ignore[no-untyped-def]
    r = await env.client.get(
        f"/v1/businesses/{shop['id']}/tickets/{ticket_id}", headers=auth(tokens)
    )
    assert r.status_code == 200, r.text
    return r


async def advance(env, tokens, shop, ticket_id, *steps):  # type: ignore[no-untyped-def]
    for to in steps:
        etag = (await shop_get(env, tokens, shop, ticket_id)).headers["ETag"]
        r = await shop_move(env, tokens, shop, ticket_id, to, etag)
        assert r.status_code == 200, (to, r.text)


async def add_photo(env, tokens, shop, ticket_id, stage="handover"):  # type: ignore[no-untyped-def]
    media = await upload(env, tokens, purpose="evidence", data=make_image((800, 600), gps=True))
    r = await env.client.post(
        f"/v1/businesses/{shop['id']}/tickets/{ticket_id}/evidence",
        json={"stage": stage, "media_ids": [media["id"]]},
        headers=auth(tokens),
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_full_repair_with_evidence_collection_and_review(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    tokens, shop, guest_h, phone, worker, ticket = await approved_ticket(env)
    tid = ticket["id"]
    assert ticket["status"] == "quote_approved" and ticket["warranty"]["state"] == "pending"

    # the approval opened exactly one ticket for the shop, and only that shop sees it
    listed = await env.client.get(f"/v1/businesses/{shop['id']}/tickets", headers=auth(tokens))
    assert [t["id"] for t in listed.json()["items"]] == [tid]
    stranger = await sign_in(env)
    other = await env.client.get(f"/v1/businesses/{shop['id']}/tickets", headers=auth(stranger))
    assert other.status_code == 404

    # rules: the version header is required, steps cannot be skipped, ready needs a photo
    etag = (await shop_get(env, tokens, shop, tid)).headers["ETag"]
    no_header = await env.client.post(
        f"/v1/businesses/{shop['id']}/tickets/{tid}/transition",
        json={"to": "received"},
        headers=auth(tokens),
    )
    assert no_header.status_code == 428
    skip = await shop_move(env, tokens, shop, tid, "ready", etag)
    assert skip.status_code == 409 and skip.json()["code"] == "ticket.invalid_transition"
    await advance(env, tokens, shop, tid, "received", "diagnosed", "repaired", "tested")
    etag = (await shop_get(env, tokens, shop, tid)).headers["ETag"]
    nophoto = await shop_move(env, tokens, shop, tid, "ready", etag)
    assert nophoto.status_code == 422 and nophoto.json()["code"] == "ticket.evidence_required"
    await add_photo(env, tokens, shop, tid)
    await advance(env, tokens, shop, tid, "ready")

    # the customer sees the history and a signed (short-lived) evidence URL, never a shop secret
    seen = (await env.client.get(f"/v1/me/tickets/{tid}", headers=guest_h)).json()
    assert seen["status"] == "ready" and seen["can_confirm_collection"] is True
    assert next(e["to_status"] for e in seen["events"]) == "quote_approved"
    assert len(seen["evidence"]) == 1 and seen["evidence"][0]["variants"]
    assert seen["next_steps"] == [] and seen["technician_user_id"] is None

    # not collected yet -> no review, no warranty clock
    early = await env.client.post(
        "/v1/reviews", json={"ticket_id": tid, "rating": 5}, headers=guest_h
    )
    assert early.status_code == 409 and early.json()["code"] == "review.not_collected"

    # the shop hands over; that alone does not complete the ticket
    etag = (await shop_get(env, tokens, shop, tid)).headers["ETag"]
    handed = await env.client.post(
        f"/v1/businesses/{shop['id']}/tickets/{tid}/handover",
        headers={**auth(tokens), "If-Match": etag},
    )
    assert handed.status_code == 200 and handed.json()["status"] == "ready"
    cheat = await shop_move(env, tokens, shop, tid, "collected", handed.headers["ETag"])
    assert cheat.status_code in (409, 422)

    done = await env.client.post(f"/v1/me/tickets/{tid}/confirm-collection", headers=guest_h)
    assert done.status_code == 200, done.text
    body = done.json()
    assert body["status"] == "collected" and body["collection_basis"] == "customer"
    assert body["warranty"]["state"] == "active" and body["can_review"] is True
    again = await env.client.post(f"/v1/me/tickets/{tid}/confirm-collection", headers=guest_h)
    assert again.status_code == 200  # a retry after a lost answer

    # the warranty card: PNG and PDF, and the public page the QR opens (no personal data)
    png = await env.client.get(f"/v1/me/tickets/{tid}/warranty-card", headers=guest_h)
    assert png.status_code == 200 and png.content[:8] == b"\x89PNG\r\n\x1a\n"
    pdf = await env.client.get(f"/v1/me/tickets/{tid}/warranty-card?format=pdf", headers=guest_h)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    pub = await env.client.get(f"/v1/public/warranty/{ticket['public_code'].lower()}")
    assert pub.status_code == 200
    assert pub.json()["warranty"]["state"] == "active"
    assert phone not in pub.text and "customer" not in pub.text

    # review: once, with the gate rules; the shop replies once; the public sees it anonymously
    made = await env.client.post(
        "/v1/reviews",
        json={"ticket_id": tid, "rating": 5, "body": "Fixed the same day."},
        headers=guest_h,
    )
    assert made.status_code == 201, made.text
    dup = await env.client.post(
        "/v1/reviews", json={"ticket_id": tid, "rating": 1}, headers=guest_h
    )
    assert dup.status_code == 409
    review_id = made.json()["id"]
    reply = await env.client.post(
        f"/v1/businesses/{shop['id']}/reviews/{review_id}/reply",
        json={"text": "Thank you!"},
        headers=auth(tokens),
    )
    assert reply.status_code == 200
    twice = await env.client.post(
        f"/v1/businesses/{shop['id']}/reviews/{review_id}/reply",
        json={"text": "Edited"},
        headers=auth(tokens),
    )
    assert twice.status_code == 409
    public = (await env.client.get(f"/v1/public/businesses/{shop['slug']}/reviews")).json()
    assert public["summary"]["count"] == 1 and public["summary"]["average"] == 5.0
    assert public["items"][0]["reply_text"] == "Thank you!"
    assert "customer_ref" not in str(public) and public["items"][0]["ticket_id"] is None

    # report -> moderator hides -> the public count drops, the row stays
    reporter = await sign_in(env)
    rep = await env.client.post(
        "/v1/reports",
        json={"subject_type": "review", "subject_id": review_id, "reason": "spam"},
        headers=auth(reporter),
    )
    assert rep.status_code == 201, rep.text
    again_rep = await env.client.post(
        "/v1/reports",
        json={"subject_type": "review", "subject_id": review_id, "reason": "spam"},
        headers=auth(reporter),
    )
    assert again_rep.status_code == 409
    assert (
        await env.client.get("/v1/admin/reports", headers=auth(tokens))
    ).status_code == 403  # a shop never reads the queue
    mod = await staff_sign_in(env, admin_engine, "moderator")
    queue = (await env.client.get("/v1/admin/reports", headers=auth(mod))).json()
    assert queue["open_count"] == 1
    res = await env.client.post(
        f"/v1/admin/reports/{rep.json()['id']}/resolve",
        json={"action": "hide_review"},
        headers=auth(mod),
    )
    assert res.status_code == 200 and res.json()["status"] == "actioned"
    after = (await env.client.get(f"/v1/public/businesses/{shop['slug']}/reviews")).json()
    assert after["summary"]["count"] == 0 and after["items"] == []
    mine_shop = (
        await env.client.get(f"/v1/businesses/{shop['id']}/reviews", headers=auth(tokens))
    ).json()
    assert mine_shop["items"][0]["status"] == "hidden"

    # the customer was told about each stage by the channel they chose
    await worker.drain()
    keys = [m.template_key for m in worker.sent if m.recipient == phone]
    assert "ticket.received" in keys and "ticket.ready" in keys
    assert "ticket.confirm_collection" in keys


async def test_auto_close_never_opens_the_review_gate(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(
        request_fanout_size=500, otp_ip_limit=100, guest_session_ttl_seconds=30 * 86400
    )
    tokens, shop, guest_h, _, _, ticket = await approved_ticket(env)
    tid = ticket["id"]
    await advance(env, tokens, shop, tid, "received", "repaired", "tested")
    await add_photo(env, tokens, shop, tid)
    await advance(env, tokens, shop, tid, "ready")
    etag = (await shop_get(env, tokens, shop, tid)).headers["ETag"]
    await env.client.post(
        f"/v1/businesses/{shop['id']}/tickets/{tid}/handover",
        headers={**auth(tokens), "If-Match": etag},
    )
    await sweeps.sweep(get_sessionmaker())  # too early: nothing closes
    assert (await env.client.get(f"/v1/me/tickets/{tid}", headers=guest_h)).json()[
        "status"
    ] == "ready"
    clock.advance(timedelta(days=8))
    await sweeps.sweep(get_sessionmaker())
    closed = (await env.client.get(f"/v1/me/tickets/{tid}", headers=guest_h)).json()
    assert closed["status"] == "collected" and closed["collection_basis"] == "auto"
    assert closed["can_review"] is False and closed["review_blocker"] == "review.not_collected"
    refused = await env.client.post(
        "/v1/reviews", json={"ticket_id": tid, "rating": 5}, headers=guest_h
    )
    assert refused.status_code == 409


async def test_customer_cancel_only_before_the_shop_has_the_phone(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    _tokens, _shop, guest_h, _, worker, ticket = await approved_ticket(env)
    tid = ticket["id"]
    ok = await env.client.post(f"/v1/me/tickets/{tid}/cancel", headers=guest_h)
    assert ok.status_code == 200 and ok.json()["status"] == "cancelled"
    await (
        worker.drain()
    )  # the shop is told in-app, the customer is not messaged about their own act
    assert not [m for m in worker.sent if m.template_key == "ticket.cancelled"]


async def test_cancelled_after_receipt_requires_a_reason(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    tokens, shop, guest_h, _, _, ticket = await approved_ticket(env)
    tid = ticket["id"]
    await advance(env, tokens, shop, tid, "received")
    etag = (await shop_get(env, tokens, shop, tid)).headers["ETag"]
    no_reason = await shop_move(env, tokens, shop, tid, "cancelled", etag)
    assert no_reason.status_code == 422
    ok = await shop_move(env, tokens, shop, tid, "cancelled", etag, cancel_reason="cannot_repair")
    assert ok.status_code == 200
    late = await env.client.post(f"/v1/me/tickets/{tid}/cancel", headers=guest_h)
    assert late.status_code == 200  # already cancelled: same answer, no error


async def test_dashboard_insights_and_pilot_metrics(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    tokens, shop, guest_h, _, _, ticket = await approved_ticket(env)
    tid = ticket["id"]
    home = (
        await env.client.get(f"/v1/businesses/{shop['id']}/dashboard", headers=auth(tokens))
    ).json()
    assert home["active_repairs"] == 1 and home["ready_for_collection"] == 0
    await advance(env, tokens, shop, tid, "received", "repaired", "tested")
    await add_photo(env, tokens, shop, tid)
    await advance(env, tokens, shop, tid, "ready")
    await env.client.post(f"/v1/me/tickets/{tid}/confirm-collection", headers=guest_h)
    home = (
        await env.client.get(f"/v1/businesses/{shop['id']}/dashboard", headers=auth(tokens))
    ).json()
    assert home["active_repairs"] == 0 and home["by_status"]["collected"] == 1
    stats = (
        await env.client.get(f"/v1/businesses/{shop['id']}/insights?days=30", headers=auth(tokens))
    ).json()
    assert stats["repairs_completed"] == 1 and stats["quotes_approved"] == 1
    assert stats["approval_rate"] == 1.0 and stats["revenue_collected"] > 0
    assert stats["top_categories"][0]["count"] == 1
    admin = await staff_sign_in(env, admin_engine, "admin")
    pilot = (await env.client.get("/v1/admin/metrics/pilot", headers=auth(admin))).json()
    assert pilot["tickets"]["created"] >= 1 and pilot["evidence_coverage"] is not None
    denied = await env.client.get("/v1/admin/metrics/pilot", headers=auth(tokens))
    assert denied.status_code == 403


async def test_tracking_link_shows_the_ticket_read_only(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    owners, token, _, created, _worker = await matched_request(env, shops=1)
    (tokens, shop) = owners[0]
    clock.advance(timedelta(minutes=5))
    await send_quote(env, tokens, shop, created["id"])
    link = f"/v1/public/requests/track/{created['track_token']}"
    assert (await env.client.get(f"{link}/ticket")).status_code == 404  # nothing approved yet
    compare = (await env.client.get(f"{link}/quotes")).json()
    pick = compare["quotes"][0]
    await env.client.post(
        f"/v1/quotes/{pick['id']}/approve",
        headers={"X-Guest-Token": token, **idem(), "If-Match": pick["etag"]},
    )
    seen = await env.client.get(f"{link}/ticket")
    assert seen.status_code == 200 and seen.json()["status"] == "quote_approved"
    by_request = await env.client.get(
        f"/v1/me/requests/{created['id']}/ticket", headers={"X-Guest-Token": token}
    )
    assert by_request.status_code == 200 and by_request.json()["id"] == seen.json()["id"]
    # the link alone cannot act
    nope = await env.client.post(f"/v1/me/tickets/{seen.json()['id']}/cancel")
    assert nope.status_code == 401
