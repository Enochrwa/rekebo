"""Sprint 6B exit: a question under a quote on the web, answered from WhatsApp, neither phone
number shown, and a blocked sender can no longer write."""

import json

import pytest
from sqlalchemy import text

from tests.conftest import auth
from tests.conversations.helpers import SECRET, open_chat, wamid, whatsapp

pytestmark = pytest.mark.db

SETTINGS = {"request_fanout_size": 500, "otp_ip_limit": 100, "whatsapp_app_secret": SECRET}


async def test_web_question_whatsapp_answer_no_numbers_then_block(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(**SETTINGS)
    chat = await open_chat(env)

    asked = await chat.customer_says("Does the price include the new glass?")
    assert asked.status_code == 201, asked.text
    await chat.worker.drain()
    ((ref, alert),) = chat.sent("message.new_for_shop")
    assert alert.recipient == chat.tokens["phone"] and alert.text is None
    assert "glass" not in json.dumps(dict(alert.variables))
    assert alert.variables["code"] == chat.code

    # the owner answers by swiping "reply" on that WhatsApp message
    answer_id = wamid()
    done = await whatsapp(
        env, chat.tokens["phone"], "Yes, glass is included", reply_to=ref, message_id=answer_id
    )
    assert done.status_code == 200, done.text
    # a provider retry of the same message adds nothing
    assert (
        await whatsapp(
            env, chat.tokens["phone"], "Yes, glass is included", reply_to=ref, message_id=answer_id
        )
    ).status_code == 200

    thread = await chat.customer_thread()
    assert [(m["sender"], m["via"], m["body"]) for m in thread] == [
        ("customer", "app", "Does the price include the new glass?"),
        ("shop", "whatsapp", "Yes, glass is included"),
    ]

    # neither side ever receives the other's number
    for url, headers in (
        ("/v1/conversations", chat.guest),
        (f"/v1/conversations/{chat.id}", chat.guest),
        (f"/v1/conversations/{chat.id}/messages", chat.guest),
    ):
        body = (await env.client.get(url, headers=headers)).text
        assert chat.tokens["phone"] not in body and chat.tokens["phone"][1:] not in body
    for url in (chat.shop_url, f"{chat.shop_url}/{chat.id}/messages"):
        body = (await env.client.get(url, headers=auth(chat.tokens))).text
        assert chat.phone not in body and chat.phone[1:] not in body

    await chat.worker.drain()
    ((_, to_customer),) = chat.sent("message.new_for_customer")
    assert to_customer.recipient == chat.phone
    assert to_customer.variables["link"].endswith(f"?chat={chat.shop['id']}")

    # the customer blocks the shop: neither the app nor WhatsApp gets through any more
    blocked = await env.client.put(f"/v1/conversations/{chat.id}/block", headers=chat.guest)
    assert blocked.status_code == 204
    refused = await chat.shop_says("Still there?")
    assert refused.status_code == 403 and refused.json()["code"] == "conversation.closed_to_you"
    assert (await whatsapp(env, chat.tokens["phone"], "Hello?", reply_to=ref)).status_code == 200
    assert len(await chat.customer_thread()) == 2
    own = await chat.customer_says("I blocked you")
    assert own.json()["code"] == "conversation.you_blocked"
    await env.client.delete(f"/v1/conversations/{chat.id}/block", headers=chat.guest)
    assert (await chat.shop_says("Thank you")).status_code == 201

    # the words live in the conversation tables and nowhere else
    async with admin_engine.connect() as conn:
        for table in ("outbox", "notification_log", "notifications", "audit_log"):
            dump = (
                await conn.execute(
                    text(f"SELECT coalesce(string_agg(t::text, ' '), '') FROM {table} t")
                )
            ).scalar_one()
            assert "new glass" not in dump and "glass is included" not in dump, table
