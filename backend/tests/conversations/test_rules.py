"""Access, idempotency, limits, routing, moderation and retention around conversations."""

from datetime import timedelta

import pytest
from app.core import clock
from app.db.session import get_sessionmaker
from app.workers import sweeps
from sqlalchemy import text

from tests.conftest import auth, make_image, sign_in, upload
from tests.conversations.helpers import SECRET, SMS_SECRET, Chat, chat_photo, open_chat, whatsapp
from tests.quotes.helpers import idem, send_quote
from tests.s3 import staff_sign_in
from tests.s4 import guest, headers, opted_in_shop, request_body

pytestmark = pytest.mark.db

SETTINGS = {
    "request_fanout_size": 500,
    "otp_ip_limit": 100,
    "whatsapp_app_secret": SECRET,
    "sms_inbound_secret": SMS_SECRET,
}


async def another_thread(chat: Chat) -> Chat:
    """A second request from the same customer phone to the same shop."""
    env = chat.env
    body = await request_body(env, district="RUBAVU", lat=-1.70, lng=29.26)
    r = await env.client.post("/v1/requests", json=body, headers=headers(**chat.guest))
    assert r.status_code == 201, r.text
    await chat.worker.drain()
    other = Chat(env, chat.tokens, chat.shop, chat.guest, chat.phone, r.json(), chat.worker)
    await send_quote(env, chat.tokens, chat.shop, r.json()["id"])
    started = await env.client.post(
        f"{chat.shop_url}", json={"request_id": r.json()["id"]}, headers=auth(chat.tokens)
    )
    assert started.status_code == 200, started.text
    other.id, other.code = started.json()["id"], started.json()["code"]
    return other


async def test_only_the_two_parties_reach_a_thread(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(**SETTINGS)
    chat = await open_chat(env)
    assert (await chat.customer_says("Hello")).status_code == 201
    url = f"/v1/conversations/{chat.id}/messages"

    assert (await env.client.get(url)).status_code == 401  # a link alone is not enough
    stranger_token, _ = await guest(env)
    stranger = {"X-Guest-Token": stranger_token}
    assert (await env.client.get(url, headers=stranger)).status_code == 404
    posted = await env.client.post(url, json={"body": "hi"}, headers={**stranger, **idem()})
    assert posted.status_code == 404
    opened = await env.client.post(
        "/v1/conversations",
        json={"request_id": chat.request["id"], "business_id": chat.shop["id"]},
        headers=stranger,
    )
    assert opened.status_code == 404

    other_tokens, other_shop = await opted_in_shop(env, district="RUBAVU", lat=-1.7, lng=29.26)
    for path in (f"{chat.shop_url}/{chat.id}", f"{chat.shop_url}/{chat.id}/messages"):
        assert (await env.client.get(path, headers=auth(other_tokens))).status_code == 404
    mine = f"/v1/businesses/{other_shop['id']}/conversations/{chat.id}"
    assert (await env.client.get(mine, headers=auth(other_tokens))).status_code == 404
    # a shop that never received the request cannot start a thread about it
    started = await env.client.post(
        f"/v1/businesses/{other_shop['id']}/conversations",
        json={"request_id": chat.request["id"]},
        headers=auth(other_tokens),
    )
    assert started.status_code == 404


async def test_send_is_idempotent_validated_and_read_state_is_per_side(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(**SETTINGS)
    chat = await open_chat(env)
    url = f"/v1/conversations/{chat.id}/messages"
    key = idem()
    first = await env.client.post(url, json={"body": "Once"}, headers={**chat.guest, **key})
    again = await env.client.post(url, json={"body": "Once"}, headers={**chat.guest, **key})
    assert first.status_code == again.status_code == 201
    assert first.json()["id"] == again.json()["id"]
    reused = await env.client.post(url, json={"body": "Twice"}, headers={**chat.guest, **key})
    assert reused.json()["code"] == "idempotency.key_reuse"
    missing = await env.client.post(url, json={"body": "x"}, headers=chat.guest)
    assert missing.status_code == 422
    assert (await chat.customer_says("   ")).status_code == 422
    assert (await chat.customer_says("x" * 1001)).status_code == 422
    assert (await chat.customer_says(quick_reply="nope")).status_code == 422

    quick = await chat.shop_says(quick_reply="part_tomorrow")
    assert quick.json()["quick_reply"] == "part_tomorrow"
    assert quick.json()["body"] == "Part arrives tomorrow"

    inbox = (await env.client.get(chat.shop_url, headers=auth(chat.tokens))).json()
    assert inbox["unread_total"] == 0, "answering settles what came before"
    mine = (await env.client.get("/v1/conversations", headers=chat.guest)).json()
    assert mine["unread_total"] == 1 and mine["items"][0]["last_sender"] == "shop"
    read = await env.client.post(
        f"/v1/conversations/{chat.id}/read", json={"seq": 99}, headers=chat.guest
    )
    assert read.status_code == 204
    left = (await env.client.get("/v1/conversations/unread", headers=chat.guest)).json()
    assert left == {"unread": 0, "threads": 0}

    await chat.customer_says("One more")
    unread = (await env.client.get(f"{chat.shop_url}/unread", headers=auth(chat.tokens))).json()
    assert unread == {"unread": 1, "threads": 1}
    waiting = await env.client.get(
        chat.shop_url, params={"needs_reply": True}, headers=auth(chat.tokens)
    )
    assert len(waiting.json()["items"]) == 1
    newer = await env.client.get(url, params={"after_seq": 2}, headers=chat.guest)
    assert [m["body"] for m in newer.json()["items"]] == ["One more"]
    page = (await env.client.get(url, params={"limit": 2}, headers=chat.guest)).json()
    older = await env.client.get(
        url, params={"limit": 2, "cursor": page["next_cursor"]}, headers=chat.guest
    )
    assert [m["seq"] for m in page["items"]] == [3, 2]
    assert [m["seq"] for m in older.json()["items"]] == [1]


async def test_limits_hold(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(**SETTINGS, message_unanswered_limit=2, message_thread_limit=4)
    chat = await open_chat(env)
    assert (await chat.customer_says("1")).status_code == 201
    assert (await chat.customer_says("2")).status_code == 201
    third = await chat.customer_says("3")
    assert third.status_code == 429 and third.json()["code"] == "conversation.wait_for_reply"
    assert (await chat.shop_says("answer")).status_code == 201
    assert (await chat.customer_says("3")).status_code == 201
    assert (await chat.customer_says("4")).status_code == 201
    assert (await chat.shop_says("answer")).status_code == 201
    fifth = await chat.customer_says("5")
    assert fifth.json()["code"] == "conversation.slow_down" and "retry-after" in fifth.headers


async def test_whatsapp_never_guesses_between_two_threads(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(**SETTINGS)
    chat = await open_chat(env)
    second = await another_thread(chat)
    await chat.customer_says("first thread")
    await second.customer_says("second thread")
    await chat.worker.drain()
    owner = chat.tokens["phone"]

    await whatsapp(env, owner, "which one?")
    assert len(await chat.customer_thread()) == 1 and len(await second.customer_thread()) == 1
    hints = [m for m in env.channel.sent if m.template_key == "message.hint"]
    assert len(hints) == 1 and hints[0].recipient == owner and "#code" in (hints[0].text or "")

    await whatsapp(env, owner, f"#{second.code.lower()}: this one")
    assert (await second.customer_thread())[-1]["body"] == "this one"

    await whatsapp(env, owner, None, reply_to=chat.sent("message.new_for_shop")[0][0])
    assert len(await chat.customer_thread()) == 1
    assert "Only text" in [m for m in env.channel.sent if m.template_key == "message.hint"][-1].text


async def test_strangers_and_bad_signatures_change_nothing(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(**SETTINGS)
    chat = await open_chat(env)
    await chat.customer_says("hello")
    await chat.worker.drain()
    ref = chat.sent("message.new_for_shop")[0][0]
    stranger = env.new_phone()
    before = len(env.channel.sent)
    # quoting somebody else's message id, or typing their code, proves nothing
    await whatsapp(env, stranger, "let me in", reply_to=ref)
    await whatsapp(env, stranger, f"#{chat.code} let me in")
    assert len(await chat.customer_thread()) == 1 and len(env.channel.sent) == before
    bad = await whatsapp(env, chat.tokens["phone"], "x", reply_to=ref, signature="sha256=00")
    assert bad.status_code == 403
    stop = await whatsapp(env, chat.tokens["phone"], "STOP", reply_to=ref)
    assert stop.status_code == 200
    assert len(await chat.customer_thread()) == 1, "a stop word is never posted into a thread"
    async with admin_engine.connect() as conn:
        rows = await conn.execute(
            text("SELECT count(*) FROM inbound_messages i WHERE i::text LIKE '%let me in%'")
        )
        assert rows.scalar_one() == 0


async def test_customer_replies_by_sms(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(**SETTINGS)
    chat = await open_chat(env)
    await chat.shop_says("Your screen arrived")
    await chat.worker.drain()
    form = {"from": chat.phone, "id": f"ATXid_{chat.code}", "text": "Great"}
    wrong = await env.client.post("/v1/webhooks/sms-inbound?secret=nope", data=form)
    assert wrong.status_code == 403
    ok = await env.client.post(f"/v1/webhooks/sms-inbound?secret={SMS_SECRET}", data=form)
    assert ok.status_code == 200, ok.text
    last = (await chat.shop_thread())[-1]
    assert (last["sender"], last["via"], last["body"]) == ("customer", "sms", "Great")


async def test_report_moderate_and_audit(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(**SETTINGS)
    chat = await open_chat(env)
    rude = (await chat.shop_says("something rude")).json()
    staff = await staff_sign_in(env, admin_engine, "moderator")
    report_url = f"/v1/conversations/{chat.id}/messages/{rude['id']}/report"
    done = await env.client.post(report_url, json={"reason": "abuse"}, headers=chat.guest)
    assert done.status_code == 201, done.text
    twice = await env.client.post(report_url, json={"reason": "abuse"}, headers=chat.guest)
    assert twice.json()["code"] == "report.already_sent"
    own = (await chat.customer_says("mine")).json()
    mine = await env.client.post(
        f"/v1/conversations/{chat.id}/messages/{own['id']}/report",
        json={"reason": "spam"},
        headers=chat.guest,
    )
    assert mine.status_code == 422

    queue = (await env.client.get("/v1/admin/message-reports", headers=auth(staff))).json()
    report = next(r for r in queue["items"] if r["message_id"] == rude["id"])
    # The older queue never shows, or acts on, a message report.
    older = (await env.client.get("/v1/admin/reports", headers=auth(staff))).json()
    assert report["id"] not in [r["id"] for r in older["items"]]
    wrong = await env.client.post(
        f"/v1/admin/reports/{report['id']}/resolve",
        json={"action": "dismiss"},
        headers=auth(staff),
    )
    assert wrong.status_code == 404
    seen = await env.client.get(
        f"/v1/admin/message-reports/{report['id']}/conversation", headers=auth(staff)
    )
    assert seen.status_code == 200, seen.text
    assert [(m["body"], m["reported"]) for m in seen.json()["messages"]] == [
        ("something rude", True),
        ("mine", False),
    ]
    assert chat.phone not in seen.text and chat.tokens["phone"] not in seen.text
    resolved = await env.client.post(
        f"/v1/admin/message-reports/{report['id']}/resolve",
        json={"action": "hide_message"},
        headers=auth(staff),
    )
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["outcome"] == "message_hidden"
    hidden = (await chat.customer_thread())[0]
    assert hidden["hidden"] is True and hidden["body"] is None
    closed = await env.client.get(
        f"/v1/admin/message-reports/{report['id']}/conversation", headers=auth(staff)
    )
    assert closed.status_code == 404, "a handled report closes the thread to staff again"
    async with admin_engine.connect() as conn:
        audited = await conn.execute(
            text(
                "SELECT count(*) FROM audit_log WHERE action = 'conversation.moderation_view' "
                "AND entity_id = :c"
            ),
            {"c": chat.id},
        )
        assert audited.scalar_one() == 1


async def test_threads_close_with_the_request(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(**SETTINGS)
    chat = await open_chat(env)
    await chat.customer_says("hello")
    cancelled = await env.client.post(
        f"/v1/public/requests/track/{chat.request['track_token']}/cancel", headers=idem()
    )
    assert cancelled.status_code in (200, 204), cancelled.text
    for said in (await chat.customer_says("still?"), await chat.shop_says("no")):
        assert said.status_code == 409 and said.json()["code"] == "conversation.closed"
    thread = (await env.client.get(f"/v1/conversations/{chat.id}", headers=chat.guest)).json()
    assert thread["can_write"] is False and thread["closed_reason"] == "request_closed"
    assert len(await chat.customer_thread()) == 1, "history stays readable"


async def test_signing_in_keeps_the_guest_thread(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(**SETTINGS)
    chat = await open_chat(env)
    await chat.customer_says("as a guest")
    clock.advance(timedelta(seconds=61))
    account = await sign_in(env, chat.phone)
    mine = await env.client.get("/v1/conversations", headers=auth(account))
    assert [c["id"] for c in mine.json()["items"]] == [chat.id]
    sent = await env.client.post(
        f"/v1/conversations/{chat.id}/messages",
        json={"body": "signed in"},
        headers={**auth(account), **idem()},
    )
    assert sent.status_code == 201, sent.text


async def test_photos_must_be_the_senders_own(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(**SETTINGS)
    chat = await open_chat(env)
    photo = await chat_photo(env, auth(chat.tokens), make_image((900, 600)))
    stolen = await chat.customer_says(photo_media_ids=[photo["id"]])
    assert stolen.status_code == 422 and stolen.json()["code"] == "media.not_usable"
    wrong = await upload(env, chat.tokens, purpose="evidence", data=make_image((900, 600)))
    assert (await chat.shop_says(photo_media_ids=[wrong["id"]])).status_code == 422
    sent = await chat.shop_says(photo_media_ids=[photo["id"]])
    assert sent.status_code == 201, sent.text
    (seen,) = (await chat.customer_thread())[0]["photos"]
    assert seen["id"] == photo["id"] and set(seen["variants"]) == {"w480", "w1600"}


async def test_shop_saved_replies(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(**SETTINGS)
    chat = await open_chat(env)
    url = f"{chat.shop_url}/saved-replies"
    made = await env.client.post(url, json={"body": "Open until 6pm"}, headers=auth(chat.tokens))
    assert made.status_code == 201, made.text
    listed = await env.client.get(
        f"{chat.shop_url}/quick-replies", params={"lang": "fr"}, headers=auth(chat.tokens)
    )
    assert listed.json()["saved"] == [made.json()]
    assert {"key": "on_my_way", "text": "Je suis en route"} in listed.json()["built_in"]
    for n in range(9):
        await env.client.post(url, json={"body": f"reply {n}"}, headers=auth(chat.tokens))
    full = await env.client.post(url, json={"body": "one more"}, headers=auth(chat.tokens))
    assert full.json()["code"] == "conversation.saved_replies_full"
    gone = await env.client.delete(f"{url}/{made.json()['id']}", headers=auth(chat.tokens))
    assert gone.status_code == 204


async def test_relay_needs_the_setting_and_an_open_window(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(**SETTINGS, whatsapp_relay_message_text=True)
    chat = await open_chat(env)
    chat.worker.deps.notifications.settings.whatsapp_relay_message_text = True
    await chat.customer_says("words one")
    await chat.worker.drain()
    ref, first = chat.sent("message.new_for_shop")[-1]
    assert first.text is None, "no window yet: the approved template"
    await whatsapp(env, chat.tokens["phone"], "reply opens the window", reply_to=ref)
    await chat.customer_says("words two")
    await chat.worker.drain()
    assert chat.sent("message.new_for_shop")[-1][1].text == f"#{chat.code}: words two"


async def test_a_held_alert_is_dropped_once_read(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(**SETTINGS)
    chat = await open_chat(env)
    clock.advance(timedelta(hours=13))  # 23:00 in Kigali: quiet hours
    guest_token, _ = await guest(env, chat.phone)
    chat.guest = {"X-Guest-Token": guest_token}
    chat.tokens = await sign_in(env, chat.tokens["phone"])
    assert (await chat.shop_says("late news")).status_code == 201
    await chat.worker.drain()
    assert chat.sent("message.new_for_customer") == []
    token, _ = await guest(env, chat.phone)
    chat.guest = {"X-Guest-Token": token}
    read = await env.client.post(
        f"/v1/conversations/{chat.id}/read", json={"seq": 1}, headers=chat.guest
    )
    assert read.status_code == 204, read.text
    clock.advance(timedelta(hours=8, minutes=30))
    await chat.worker.drain()
    assert chat.sent("message.new_for_customer") == []
    async with admin_engine.connect() as conn:
        reason = await conn.execute(
            text(
                "SELECT reason FROM notification_log WHERE template_key = 'message.new_for_customer' "
                "AND subject = :s"
            ),
            {"s": f"conv:{chat.id}:customer"},
        )
        assert reason.scalars().all() == ["already_read"]


async def test_old_words_and_photos_are_erased_unless_reported(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(**SETTINGS)
    chat = await open_chat(env)
    photo = await chat_photo(env, auth(chat.tokens), make_image((900, 600)))
    await chat.shop_says("old words", photo_media_ids=[photo["id"]])
    clock.advance(timedelta(days=731))
    await sweeps.sweep(get_sessionmaker(), env.settings)
    token, _ = await guest(env, chat.phone)
    chat.guest = {"X-Guest-Token": token}
    (message,) = await chat.customer_thread()
    assert message["removed"] is True and message["body"] is None and message["photos"] == []


async def test_chat_photos_stay_out_of_the_upload_api(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(**SETTINGS)
    chat = await open_chat(env)
    photo = await chat_photo(env, auth(chat.tokens), make_image((900, 600)))
    assert set(photo["variants"]) == {"w480", "w1600"}
    seen = await env.client.get(f"/v1/media/{photo['id']}", headers=auth(chat.tokens))
    assert seen.status_code == 404
    done = await env.client.post(f"/v1/media/{photo['id']}/complete", headers=auth(chat.tokens))
    assert done.status_code == 404
    old = await env.client.post(
        "/v1/media",
        json={"purpose": "message_photo", "content_type": "image/jpeg", "size_bytes": 10},
        headers=auth(chat.tokens),
    )
    assert old.status_code == 422
    stranger = await env.client.post(
        "/v1/conversations/photos", json={"content_type": "image/jpeg", "size_bytes": 10}
    )
    assert stranger.status_code == 401
    guest = await chat_photo(env, chat.guest, make_image((600, 600)))
    sent = await env.client.post(
        f"/v1/conversations/{chat.id}/messages",
        json={"photo_media_ids": [guest["id"]]},
        headers={**chat.guest, "Idempotency-Key": "guest-photo-1234"},
    )
    assert sent.status_code == 201, sent.text
