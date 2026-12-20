"""Sprint 8 (S8-03): a dispute freezes the evidence, goes to a mediator, and ends in a recorded
outcome. Staff-only notes stay staff-only."""

from datetime import timedelta

import pytest
from app.core import clock
from app.db.session import get_sessionmaker
from app.workers import sweeps
from sqlalchemy import text

from tests.conftest import auth
from tests.s3 import staff_sign_in
from tests.tickets.test_journey import add_photo, advance, approved_ticket

pytestmark = pytest.mark.db

OPEN = {"reason": "not_repaired", "wanted": "redo", "description": "The screen still flickers."}


async def collected(env):  # type: ignore[no-untyped-def]
    tokens, shop, guest_h, phone, worker, ticket = await approved_ticket(env)
    tid = ticket["id"]
    await advance(env, tokens, shop, tid, "received", "diagnosed", "repaired", "tested")
    await add_photo(env, tokens, shop, tid)
    await advance(env, tokens, shop, tid, "ready")
    done = await env.client.post(f"/v1/me/tickets/{tid}/confirm-collection", headers=guest_h)
    assert done.status_code == 200, done.text
    await worker.drain()
    return tokens, shop, guest_h, phone, worker, ticket


async def test_customer_dispute_through_mediation_to_an_agreed_outcome(  # type: ignore[no-untyped-def]
    make_env, admin_engine
) -> None:
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    tokens, shop, guest_h, phone, worker, ticket = await collected(env)
    tid = ticket["id"]

    opened = await env.client.post(f"/v1/me/tickets/{tid}/dispute", json=OPEN, headers=guest_h)
    assert opened.status_code == 201, opened.text
    d = opened.json()
    did = d["id"]
    assert d["status"] == "open" and d["opened_by"] == "customer" and d["can_withdraw"]
    # the bundle froze the facts: the quote's hash, the photos by stage, the warranty terms
    b = d["bundle"]
    assert len(b["sha256"]) == 64 and len(b["quote_sha256"]) == 64
    assert b["ticket_status"] == "collected" and b["collection_basis"] == "customer"
    assert {"stage": "handover", "count": 1} in b["evidence"]
    assert b["attribution"] in ("platform", "shop_owned") and b["warranty_days"] >= 0
    assert phone not in opened.text

    # one open case per ticket
    twice = await env.client.post(f"/v1/me/tickets/{tid}/dispute", json=OPEN, headers=guest_h)
    assert twice.status_code == 409 and twice.json()["code"] == "dispute.already_open"
    # a shop reason is not a customer reason
    wrong = await env.client.post(
        f"/v1/me/tickets/{tid}/dispute", json={**OPEN, "reason": "abuse"}, headers=guest_h
    )
    assert wrong.status_code in (409, 422)

    # the shop is told, sees the case, and may answer; the opener may not answer their own case
    await worker.drain()
    base = f"/v1/businesses/{shop['id']}/disputes"
    listed = (await env.client.get(base, headers=auth(tokens))).json()
    assert [i["id"] for i in listed["items"]] == [did] and listed["items"][0]["needs_my_answer"]
    mine = await env.client.post(
        f"/v1/me/disputes/{did}/respond", json={"body": "I answer myself"}, headers=guest_h
    )
    assert mine.status_code == 409
    answered = await env.client.post(
        f"{base}/{did}/respond",
        json={"body": "We replaced the part; the flicker came from a water-damaged connector."},
        headers=auth(tokens),
    )
    assert answered.status_code == 200, answered.text
    assert answered.json()["status"] == "in_mediation"
    assert answered.json()["escalated_reason"] == "responded"

    # a mediator takes the case, writes a private note and a message to both
    staff = await staff_sign_in(env, admin_engine, "moderator")
    queue = (await env.client.get("/v1/admin/disputes", headers=auth(staff))).json()
    assert did in [i["id"] for i in queue["items"]]
    other = await staff_sign_in(env, admin_engine, "moderator")
    claimed = await env.client.post(f"/v1/admin/disputes/{did}/claim", headers=auth(staff))
    assert claimed.status_code == 200 and claimed.json()["mediator_is_me"] is True
    taken = await env.client.post(f"/v1/admin/disputes/{did}/claim", headers=auth(other))
    assert taken.status_code == 409
    not_mine = await env.client.post(
        f"/v1/admin/disputes/{did}/notes", json={"body": "internal"}, headers=auth(other)
    )
    assert not_mine.status_code == 403
    await env.client.post(
        f"/v1/admin/disputes/{did}/notes",
        json={"body": "Shop evidence looks solid; customer photo is blurry."},
        headers=auth(staff),
    )
    await env.client.post(
        f"/v1/admin/disputes/{did}/notes",
        json={"body": "Can both of you send a photo of the connector?", "to_parties": True},
        headers=auth(staff),
    )
    staff_view = (await env.client.get(f"/v1/admin/disputes/{did}", headers=auth(staff))).json()
    assert any(e["visibility"] == "staff" for e in staff_view["events"])
    for side_get, headers in (
        (f"/v1/me/disputes/{did}", guest_h),
        (f"{base}/{did}", auth(tokens)),
    ):
        seen = (await env.client.get(side_get, headers=headers)).json()
        assert not any(e["visibility"] == "staff" for e in seen["events"])
        assert "blurry" not in str(seen) and "photo of the connector" in str(seen)

    # a proposal needs both sides; one "no" sends it back to the mediator
    prop = await env.client.post(
        f"/v1/admin/disputes/{did}/propose",
        json={
            "outcome": "shared",
            "note": "Shop re-seats the connector free; customer pays parts.",
        },
        headers=auth(staff),
    )
    assert prop.status_code == 200 and prop.json()["status"] == "proposed"
    no = await env.client.post(
        f"/v1/me/disputes/{did}/proposal", json={"accept": False}, headers=guest_h
    )
    assert no.json()["status"] == "in_mediation"
    await env.client.post(
        f"/v1/admin/disputes/{did}/propose",
        json={"outcome": "shared", "note": "Shop re-seats the connector free of charge."},
        headers=auth(staff),
    )
    first = await env.client.post(
        f"/v1/me/disputes/{did}/proposal", json={"accept": True}, headers=guest_h
    )
    assert first.json()["status"] == "proposed" and not first.json()["can_answer_proposal"]
    last = await env.client.post(
        f"{base}/{did}/proposal", json={"accept": True}, headers=auth(tokens)
    )
    assert last.json()["status"] == "resolved" and last.json()["outcome"] == "agreed"

    # nothing moves after the outcome
    late = await env.client.post(
        f"/v1/me/disputes/{did}/messages", json={"body": "more"}, headers=guest_h
    )
    assert late.status_code == 409
    again = await env.client.post(f"/v1/me/tickets/{tid}/dispute", json=OPEN, headers=guest_h)
    assert again.status_code == 201  # a resolved case does not block a new one about a new fault

    # the case file is append-only for the app
    async with admin_engine.connect() as conn:
        grants = (
            (
                await conn.execute(
                    text(
                        "SELECT privilege_type FROM information_schema.role_table_grants "
                        "WHERE grantee = 'rekebo_app' AND table_name = 'dispute_events'"
                    )
                )
            )
            .scalars()
            .all()
        )
    assert "UPDATE" not in grants and "DELETE" not in grants


async def test_unanswered_case_escalates_and_stale_proposal_closes(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    _tokens, _shop, guest_h, _phone, _worker, ticket = await collected(env)
    did = (
        await env.client.post(f"/v1/me/tickets/{ticket['id']}/dispute", json=OPEN, headers=guest_h)
    ).json()["id"]
    clock.advance(timedelta(days=4))
    await sweeps.sweep(get_sessionmaker())
    staff = await staff_sign_in(env, admin_engine, "moderator")
    seen = (await env.client.get(f"/v1/admin/disputes/{did}", headers=auth(staff))).json()
    assert seen["status"] == "in_mediation" and seen["escalated_reason"] == "no_response"
    assert any(e["actor_kind"] == "system" and e["kind"] == "escalated" for e in seen["events"])

    await env.client.post(f"/v1/admin/disputes/{did}/claim", headers=auth(staff))
    await env.client.post(
        f"/v1/admin/disputes/{did}/propose",
        json={"outcome": "customer_favoured", "note": "The shop should redo the repair."},
        headers=auth(staff),
    )
    clock.advance(timedelta(days=15))
    await sweeps.sweep(get_sessionmaker())
    staff = await staff_sign_in(env, admin_engine, "moderator")  # the old token has expired
    closed = (await env.client.get(f"/v1/admin/disputes/{did}", headers=auth(staff))).json()
    assert closed["status"] == "resolved" and closed["outcome"] == "no_response"
    metrics = await env.client.get("/v1/admin/metrics/disputes", headers=auth(staff))
    assert metrics.status_code == 200 and metrics.json()["opened"] >= 1


async def test_rules_for_who_can_open_when_and_withdraw(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    tokens, shop, guest_h, _phone, _worker, ticket = await approved_ticket(env)
    tid = ticket["id"]
    # approved but not yet received: nothing to dispute yet
    early = await env.client.post(f"/v1/me/tickets/{tid}/dispute", json=OPEN, headers=guest_h)
    assert early.status_code == 409 and early.json()["code"] == "dispute.not_eligible"
    await advance(env, tokens, shop, tid, "received", "diagnosed", "repaired", "tested")
    await add_photo(env, tokens, shop, tid)
    await advance(env, tokens, shop, tid, "ready")
    # the shop can open one when the customer does not collect, with a shop reason only
    wrong = await env.client.post(
        f"/v1/businesses/{shop['id']}/tickets/{tid}/dispute", json=OPEN, headers=auth(tokens)
    )
    assert wrong.status_code == 422 and wrong.json()["code"] == "dispute.reason_invalid"
    opened = await env.client.post(
        f"/v1/businesses/{shop['id']}/tickets/{tid}/dispute",
        json={
            "reason": "not_collected",
            "wanted": "collect",
            "description": "Ready for two weeks.",
        },
        headers=auth(tokens),
    )
    assert opened.status_code == 201, opened.text
    did = opened.json()["id"]
    # here the *customer* answers, and only the opener may withdraw
    nope = await env.client.post(
        f"/v1/businesses/{shop['id']}/disputes/{did}/withdraw", headers=auth(tokens)
    )
    assert nope.json()["status"] == "withdrawn" and nope.json()["outcome"] == "withdrawn"
    # a stranger shop and a stranger customer cannot see it
    stranger = await env.client.get(f"/v1/me/disputes/{did}", headers={"X-Guest-Token": "x"})
    assert stranger.status_code in (401, 403, 404)
