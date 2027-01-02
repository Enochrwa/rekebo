"""Sprint 31 exit: nothing about a repair is public until its customer agrees, anyone can ask and
report, and a shop page counts a reader once."""

from datetime import timedelta

import pytest
from app.core import clock
from app.db.session import get_sessionmaker
from app.workers.sweeps import sweep
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import auth, sign_in
from tests.quotes.helpers import idem
from tests.s3 import staff_sign_in
from tests.tickets.test_journey import add_photo, advance, approved_ticket

pytestmark = pytest.mark.db


async def _finished_repair(make_env, admin: AsyncEngine):  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    owner, shop, _guest, phone, worker, ticket = await approved_ticket(env)
    await advance(env, owner, shop, ticket["id"], "received", "diagnosed", "repaired")
    await add_photo(env, owner, shop, ticket["id"], "received")
    await add_photo(env, owner, shop, ticket["id"], "repaired")
    await advance(env, owner, shop, ticket["id"], "tested", "ready")
    async with admin.begin() as conn:
        await conn.execute(
            text("UPDATE businesses SET verification_tier = 'verified' WHERE id = :i"),
            {"i": shop["id"]},
        )
    clock.advance(timedelta(minutes=2))
    customer = await sign_in(env, phone)  # the guest's repair follows them into the account
    await worker.drain()
    # Opening "my repairs" is what moves guest work onto the account.
    mine = await env.client.get("/v1/me/tickets", headers=auth(customer))
    assert mine.status_code == 200, mine.text
    return env, owner, shop, customer


async def _ask_to_publish(env, owner, shop, **over):  # type: ignore[no-untyped-def]
    r = await env.client.get(f"/v1/businesses/{shop['id']}/story-candidates", headers=auth(owner))
    assert r.status_code == 200, r.text
    (found,) = r.json()["items"]
    before, after = found["photos"]
    return await env.client.post(
        f"/v1/businesses/{shop['id']}/stories",
        json={
            "ticket_id": found["ticket_id"],
            "before_photo_id": before["id"],
            "after_photo_id": after["id"],
            "title": "Screen back to life",
            "body": "Cracked glass replaced and tested.",
            "lang": "en",
            **over,
        },
        headers={**auth(owner), **idem()},
    )


async def _consent(env, who, story, approve=True, content_hash=None):  # type: ignore[no-untyped-def]
    return await env.client.post(
        f"/v1/me/stories/{story['id']}/consent",
        json={
            "approve": approve,
            "version": story["consent_version"],
            "content_hash": content_hash or story["content_hash"],
            "lang": "en",
        },
        headers=auth(who),
    )


async def test_story_needs_consent_and_can_be_withdrawn(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env, owner, shop, customer = await _finished_repair(make_env, admin_engine)

    bad = await _ask_to_publish(env, owner, shop, body="Call me on 0788 123 456")
    assert bad.status_code == 422 and bad.json()["code"] == "community.personal_data"

    r = await _ask_to_publish(env, owner, shop)
    assert r.status_code == 201, r.text
    story = r.json()
    assert story["status"] == "awaiting_consent"
    theirs = f"/v1/public/businesses/{shop['slug']}/stories"
    assert (await env.client.get(theirs)).json()["items"] == []
    assert (await env.client.get(f"/v1/public/stories/{story['id']}")).status_code == 404

    stranger = await sign_in(env)
    assert (await _consent(env, stranger, story)).status_code == 404
    assert (await _consent(env, owner, story)).status_code == 404
    assert (await _consent(env, customer, story, content_hash="0" * 64)).status_code == 409

    ok = await _consent(env, customer, story)
    assert ok.status_code == 200, ok.text
    (public,) = (await env.client.get(theirs)).json()["items"]
    assert public["shop"]["slug"] == shop["slug"]
    assert "/m/" in public["before"]["url"] and public["before"]["url"] != public["after"]["url"]
    everyone = (await env.client.get("/v1/public/stories?limit=30")).json()["items"]
    assert story["id"] in [x["id"] for x in everyone]
    copies = [public[side]["url"].split("/m/")[1].split("/")[0] for side in ("before", "after")]
    picture = await env.client.get(f"/v1/public/share-cards/story/{story['id']}?lang=en")
    assert picture.headers["content-type"] == "image/jpeg" and picture.content[:2] == b"\xff\xd8"

    gone = await env.client.delete(f"/v1/me/stories/{story['id']}/consent", headers=auth(customer))
    assert gone.status_code == 204
    assert (await env.client.get(theirs)).json()["items"] == []
    async with admin_engine.connect() as conn:
        left = await conn.scalar(
            text("SELECT count(*) FROM media_assets WHERE id::text = ANY(:ids)"), {"ids": copies}
        )
    assert left == 0


async def test_questions_answers_marks_views_reports_and_blocks(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env, owner, shop, customer = await _finished_repair(make_env, admin_engine)
    story = (await _ask_to_publish(env, owner, shop)).json()
    assert (await _consent(env, customer, story)).status_code == 200
    about = f"story/{story['id']}"
    asker = await sign_in(env)

    async def seen(who=None):  # type: ignore[no-untyped-def]
        headers = auth(who) if who else {}
        r = await env.client.get(f"/v1/public/community/{about}", headers=headers)
        assert r.status_code == 200, r.text
        return r.json()

    asked = await env.client.post(
        f"/v1/community/{about}/questions",
        json={"body": "How long does the glass last?"},
        headers={**auth(asker), **idem()},
    )
    assert asked.status_code == 201, asked.text
    q = asked.json()["id"]
    answered = await env.client.put(
        f"/v1/businesses/{shop['id']}/questions/{q}/answer",
        json={"body": "We give 90 days of warranty."},
        headers=auth(owner),
    )
    assert answered.status_code == 204, answered.text
    (shown,) = (await seen())["questions"]
    assert shown["answer"]["body"].startswith("We give") and shown["mine"] is False
    assert set(shown) == {"id", "body", "created_at", "mine", "answer"}  # no author

    for kind in ("helpful", "helpful", "saved"):  # repeating changes nothing
        r = await env.client.put(f"/v1/me/marks/{kind}/{about}", headers=auth(asker))
        assert r.status_code == 204, r.text
    mine = await seen(asker)
    assert mine["helpful"] == 1 and mine["helpful_by_me"] and mine["saved_by_me"]
    saved = (await env.client.get("/v1/me/saved", headers=auth(asker))).json()["items"]
    assert [x["title"] for x in saved] == ["Screen back to life"]

    for _ in range(3):
        pixel = await env.client.get(f"/v1/public/views/{about}", headers={"User-Agent": "a"})
        assert pixel.headers["content-type"] == "image/gif"
    own = await env.client.get(f"/v1/businesses/{shop['id']}/stories", headers=auth(owner))
    assert own.json()["items"][0]["views"] == 1

    reporter = await sign_in(env)
    filed = await env.client.post(
        "/v1/community/reports",
        json={"target_kind": "question", "target_id": q, "reason": "spam"},
        headers=auth(reporter),
    )
    assert filed.status_code == 201 and filed.json()["acknowledged_at"]
    notices = (await env.client.get("/v1/me/notifications", headers=auth(reporter))).json()
    assert "community.report_received" in [n["kind"] for n in notices["items"]]

    block = await env.client.post(f"/v1/me/blocks/{q}", headers=auth(reporter))
    assert block.status_code == 204
    assert (await seen(reporter))["questions"] == []
    assert len((await seen())["questions"]) == 1

    assert (
        await env.client.post(f"/v1/businesses/{shop['id']}/blocks/{q}", headers=auth(owner))
    ).status_code == 204
    refused = await env.client.post(
        f"/v1/community/{about}/questions",
        json={"body": "And the battery?"},
        headers={**auth(asker), **idem()},
    )
    assert refused.json()["code"] == "community.cannot_ask"

    staff = await staff_sign_in(env, admin_engine, "moderator")
    queue = await env.client.get("/v1/admin/community", headers=auth(staff))
    assert queue.status_code == 200, queue.text
    assert [i["target_kind"] for i in queue.json()["items"] if i["target_id"] == q] == ["question"]
    hidden = await env.client.post(
        f"/v1/admin/community/question/{q}",
        json={"action": "hide", "reason": "Advertising"},
        headers=auth(staff),
    )
    assert hidden.status_code == 204, hidden.text
    assert (await seen())["questions"] == []

    clock.advance(timedelta(days=100))
    await sweep(get_sessionmaker(), env.settings)
    async with admin_engine.connect() as conn:
        left = await conn.scalar(text("SELECT count(*) FROM qa_questions WHERE id = :i"), {"i": q})
    assert left == 0


async def test_shop_summary_and_story_categories(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env, owner, shop, customer = await _finished_repair(make_env, admin_engine)
    story = (await _ask_to_publish(env, owner, shop)).json()
    summary = f"/v1/businesses/{shop['id']}/community-summary"

    waiting = (await env.client.get(summary, headers=auth(owner))).json()
    assert waiting["awaiting_consent"] == 1 and waiting["published_stories"] == 0
    assert (await env.client.get(summary, headers=auth(customer))).status_code in (403, 404)

    assert (await _consent(env, customer, story)).status_code == 200
    asked = await env.client.post(
        f"/v1/community/story/{story['id']}/questions",
        json={"body": "Do you fix tablets as well?"},
        headers={**auth(customer), **idem()},
    )
    assert asked.status_code == 201, asked.text
    after = (await env.client.get(summary, headers=auth(owner))).json()
    assert after["published_stories"] == 1 and after["unanswered"] == 1
    assert after["awaiting_consent"] == 0

    kinds = (await env.client.get("/v1/public/story-categories?lang=en")).json()["items"]
    assert kinds and all(k["name"] for k in kinds)
    found = []
    for kind in kinds:
        page = await env.client.get(f"/v1/public/stories?limit=30&category_id={kind['id']}")
        found += [x["id"] for x in page.json()["items"]]
    assert story["id"] in found
    none = await env.client.get(f"/v1/public/stories?category_id={shop['id']}")
    assert none.json()["items"] == []
