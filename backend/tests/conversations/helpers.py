"""Sprint 6B test helpers: a quoted request, both sides of its chat, and provider webhooks."""

import hashlib
import hmac
import json
import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from app.core import clock

from tests.conftest import Env, auth
from tests.quotes.helpers import idem, matched_request, send_quote
from tests.s4 import Worker

SECRET = "test-whatsapp-secret"
SMS_SECRET = "test-sms-secret"


@dataclass
class Chat:
    env: Env
    tokens: dict[str, Any]
    shop: dict[str, Any]
    guest: dict[str, str]
    phone: str
    request: dict[str, Any]
    worker: Worker
    id: str = ""
    code: str = ""

    @property
    def shop_url(self) -> str:
        return f"/v1/businesses/{self.shop['id']}/conversations"

    async def customer_says(self, body: str | None = None, **extra: Any) -> Any:
        return await self.env.client.post(
            f"/v1/conversations/{self.id}/messages",
            json={"body": body, **extra},
            headers={**self.guest, **idem()},
        )

    async def shop_says(self, body: str | None = None, **extra: Any) -> Any:
        return await self.env.client.post(
            f"{self.shop_url}/{self.id}/messages",
            json={"body": body, **extra},
            headers={**auth(self.tokens), **idem()},
        )

    async def customer_thread(self) -> list[dict[str, Any]]:
        r = await self.env.client.get(f"/v1/conversations/{self.id}/messages", headers=self.guest)
        assert r.status_code == 200, r.text
        return list(reversed(r.json()["items"]))

    async def shop_thread(self) -> list[dict[str, Any]]:
        r = await self.env.client.get(
            f"{self.shop_url}/{self.id}/messages", headers=auth(self.tokens)
        )
        assert r.status_code == 200, r.text
        return list(reversed(r.json()["items"]))

    def sent(self, template: str) -> list[tuple[str, Any]]:
        """(provider ref, message) delivered to this chat's parties with this template. The
        worker drains the whole outbox, so other tests' messages may be in the channel too."""
        channel = self.worker.channels["console"]
        return [
            (f"mem-{n}", m)
            for n, m in enumerate(channel.sent, start=1)
            if m.template_key == template and m.recipient in (self.phone, self.tokens["phone"])
        ]


async def open_chat(env: Env) -> Chat:
    owners, token, phone, request, worker = await matched_request(env, shops=1)
    tokens, shop = owners[0]
    clock.advance(timedelta(minutes=5))
    await send_quote(env, tokens, shop, request["id"])
    await worker.drain()
    chat = Chat(env, tokens, shop, {"X-Guest-Token": token}, phone, request, worker)
    r = await env.client.post(
        "/v1/conversations",
        json={"request_id": request["id"], "business_id": shop["id"]},
        headers=chat.guest,
    )
    assert r.status_code == 200, r.text
    chat.id, chat.code = r.json()["id"], r.json()["code"]
    return chat


def wamid() -> str:
    return f"wamid.{uuid.uuid4().hex}"


async def whatsapp(
    env: Env,
    phone: str,
    text: str | None,
    *,
    reply_to: str | None = None,
    message_id: str | None = None,
    signature: str | None = None,
) -> Any:
    message: dict[str, Any] = {"from": phone.lstrip("+"), "id": message_id or wamid()}
    if text is None:
        message.update(type="audio", audio={"id": "x"})
    else:
        message.update(type="text", text={"body": text})
    if reply_to:
        message["context"] = {"id": reply_to}
    raw = json.dumps({"entry": [{"changes": [{"value": {"messages": [message]}}]}]}).encode()
    signed = "sha256=" + hmac.new(SECRET.encode(), raw, hashlib.sha256).hexdigest()
    return await env.client.post(
        "/v1/webhooks/whatsapp",
        content=raw,
        headers={"X-Hub-Signature-256": signature or signed},
    )


async def chat_photo(env: Env, headers: dict[str, str], data: bytes) -> dict:  # type: ignore[type-arg]
    """create -> PUT -> complete through the chat photo endpoints."""
    body = {"content_type": "image/jpeg", "size_bytes": len(data)}
    made = await env.client.post("/v1/conversations/photos", json=body, headers=headers)
    assert made.status_code == 201, made.text
    put = await env.client.put(made.json()["url"], content=data, headers=made.json()["headers"])
    assert put.status_code == 200, put.text
    url = f"/v1/conversations/photos/{made.json()['id']}/complete"
    done = await env.client.post(url, headers=headers)
    assert done.status_code == 200, done.text
    return done.json()  # type: ignore[no-any-return]
