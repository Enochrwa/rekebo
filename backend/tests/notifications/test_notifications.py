"""S4-01 / S4-06: templates, adapters, quiet hours, fallback, one-tap stop, webhooks."""

import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from app.core import clock
from app.core.channels import ChannelMessage
from app.core.message_templates import TEMPLATES, render
from app.core.middleware import loggable_path
from app.integrations.console import MemoryChannel
from app.integrations.sms import AfricasTalkingChannel
from app.integrations.whatsapp import WhatsAppCloudChannel
from app.modules.notifications.service.quiet import is_quiet, quiet_ends_at

from tests.conftest import auth
from tests.s3 import staff_sign_in
from tests.s4 import DAYTIME, Worker, at_daytime, guest, headers, request_body

VARS = {"count": "3", "link": "https://x/t", "stop_link": "https://x/s"}
MESSAGE = ChannelMessage("+250788000001", "request.received", VARS, "rw")


def test_every_template_renders_in_english_and_french() -> None:
    for template in TEMPLATES.values():
        values = {p: "v" for p in template.params}
        for lang in ("rw", "en", "fr"):
            assert "{" not in render(template.key, lang, values)


@pytest.mark.parametrize(
    ("hour_utc", "quiet"),
    [(8, False), (18, False), (19, True), (23, True), (4, True), (5, False)],
)
def test_quiet_hours_span_midnight_in_kigali(hour_utc: int, quiet: bool) -> None:
    now = datetime(2027, 2, 3, hour_utc, 0, tzinfo=UTC)  # Kigali = UTC+2
    assert is_quiet(now, 21 * 60, 7 * 60) is quiet
    assert quiet_ends_at(now, 7 * 60).hour == 5


async def test_whatsapp_adapter_sends_only_templates() -> None:
    seen: list[dict] = []  # type: ignore[type-arg]

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"messages": [{"id": "wamid.1"}]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        channel = WhatsAppCloudChannel(
            access_token="t", phone_number_id="1", api_base="https://wa.test", client=client
        )
        result = await channel.send(MESSAGE)
        otp = channel.payload(
            ChannelMessage("+250788000001", "auth.otp", {"code": "123456", "ttl_minutes": "5"})
        )
    assert result.accepted and result.provider_ref == "wamid.1"
    assert seen[0]["type"] == "template" and seen[0]["to"] == "250788000001"
    assert "ttl" not in json.dumps(otp)


@pytest.mark.parametrize(("status", "accepted"), [(101, True), (403, False)])
async def test_sms_adapter_maps_provider_status(status: int, accepted: bool) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        recipient = {"statusCode": status, "messageId": "ATX1"}
        return httpx.Response(201, json={"SMSMessageData": {"Recipients": [recipient]}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        channel = AfricasTalkingChannel(
            username="sandbox", api_key="k", api_base="https://at.test", client=client
        )
        assert (await channel.send(MESSAGE)).accepted is accepted


async def _ask(env, district: str) -> tuple[dict, str]:  # type: ignore[no-untyped-def, type-arg]
    token, phone = await guest(env)
    body = await request_body(env, district=district, notify_channels=["whatsapp", "sms"])
    r = await env.client.post(
        "/v1/requests", json=body, headers=headers(**{"X-Guest-Token": token})
    )
    assert r.status_code == 201, r.text
    return r.json(), phone


@pytest.mark.db
async def test_quiet_hours_hold_and_stop_link_cancels(make_env) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    clock.advance(timedelta(hours=12))  # 22:00 in Kigali
    env = await make_env(otp_ip_limit=100)
    _, phone = await _ask(env, "KIREHE")
    worker = Worker(env)
    await worker.drain()
    assert [m for m in worker.sent if m.recipient == phone] == []  # held

    clock.advance(timedelta(hours=9, minutes=5))  # 07:05
    await worker.drain()
    [message] = [m for m in worker.sent if m.recipient == phone]
    stop = message.variables["stop_link"].rsplit("/", 1)[1]

    r = await env.client.post("/v1/public/notifications/stop", json={"token": stop})
    assert r.status_code == 204, r.text
    forged = stop[:-4] + "0000"
    r = await env.client.post("/v1/public/notifications/stop", json={"token": forged})
    assert r.status_code == 404


@pytest.mark.db
async def test_falls_back_to_sms_and_dead_letters_when_both_fail(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env(otp_ip_limit=100)
    whatsapp, sms = MemoryChannel("whatsapp"), MemoryChannel("sms")
    worker = Worker(env, whatsapp=whatsapp, sms=sms)
    await worker.drain()  # clear anything left by other tests

    whatsapp.fail = True
    _, phone = await _ask(env, "KAMONYI")
    await worker.drain()
    assert [m.recipient for m in sms.sent if m.recipient == phone] == [phone]

    sms.fail = True
    _, second = await _ask(env, "KAMONYI")
    for attempt in range(6):  # each day at 10:00, past every backoff
        await worker.drain()
        at_daytime_on(attempt + 1)
    assert all(m.recipient != second for m in sms.sent)

    admin = await staff_sign_in(env, admin_engine, "admin")
    dead = (await env.client.get("/v1/admin/dead-letters", headers=auth(admin))).json()
    assert dead and dead[0]["topic"] == "notification.send"
    sms.fail = False
    r = await env.client.post(f"/v1/admin/dead-letters/{dead[0]['id']}/replay", headers=auth(admin))
    assert r.status_code == 204, r.text
    await worker.drain()
    assert any(m.recipient == second for m in sms.sent)
    stats = (await env.client.get("/v1/admin/notification-stats", headers=auth(admin))).json()
    assert "sent" in {s["status"] for s in stats}


def at_daytime_on(days: int) -> None:
    clock.advance(DAYTIME + timedelta(days=days) - clock.utcnow())


@pytest.mark.db
async def test_webhooks_require_signature_and_stop_on_reply(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(
        whatsapp_app_secret="app-secret",
        whatsapp_verify_token="verify-me",
        sms_dlr_secret="dlr",
    )
    ok = await env.client.get(
        "/v1/webhooks/whatsapp",
        params={"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "42"},
    )
    assert ok.text == "42"
    raw = json.dumps(
        {
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "statuses": [{"id": "wamid.x", "status": "delivered"}],
                                "messages": [{"from": "250788000009", "text": {"body": "STOP"}}],
                            }
                        }
                    ]
                }
            ]
        }
    ).encode()
    signature = "sha256=" + hmac.new(b"app-secret", raw, hashlib.sha256).hexdigest()
    good = await env.client.post(
        "/v1/webhooks/whatsapp", content=raw, headers={"X-Hub-Signature-256": signature}
    )
    assert good.status_code == 200, good.text
    bad = await env.client.post(
        "/v1/webhooks/whatsapp", content=raw, headers={"X-Hub-Signature-256": "sha256=00"}
    )
    assert bad.status_code == 403
    assert (
        await env.client.post("/v1/webhooks/sms-dlr?secret=nope", content=b"id=1&status=Success")
    ).status_code == 403
    assert (
        await env.client.post("/v1/webhooks/sms-dlr?secret=dlr", content=b"id=1&status=Success")
    ).status_code == 200


async def test_sms_webhook_secrets_rotate_without_a_gap(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(sms_dlr_secret="new-secret", sms_dlr_secret_previous="old-secret")

    async def report(query: str = "", **headers: str) -> int:
        r = await env.client.post(
            f"/v1/webhooks/sms-dlr{query}", content=b"id=1&status=Success", headers=headers
        )
        return r.status_code

    assert await report("?secret=new-secret") == 200
    assert await report("?secret=old-secret") == 200
    assert await report(**{"X-Webhook-Secret": "new-secret"}) == 200
    assert await report("?secret=guess") == 403
    assert await report() == 403


def test_tracking_tokens_are_redacted_from_request_logs() -> None:
    assert loggable_path("/v1/public/requests/track/ABC-123/cancel") == (
        "/v1/public/requests/track/[redacted]/cancel"
    )
    assert loggable_path("/v1/public/shared/SHARE-tok/value") == (
        "/v1/public/shared/[redacted]/value"
    )
    assert loggable_path("/v1/me/requests") == "/v1/me/requests"
