import json
from datetime import timedelta

import pytest
from app.core import clock
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import ConsentBody, sign_in

pytestmark = pytest.mark.db


async def test_request_is_202_and_code_is_sent(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    e164 = env.new_phone()
    national = "0" + e164[4:]  # accept the way Rwandans actually type it
    r = await env.client.post("/v1/auth/otp/request", json={"phone": national})
    assert r.status_code == 202
    assert r.json()["status"] == "accepted"
    msg = env.channel.sent[-1]
    assert msg.recipient == e164 and msg.template_key == "auth.otp"
    assert len(msg.variables["code"]) == 6


async def test_invalid_phone_is_422_problem(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    r = await env.client.post("/v1/auth/otp/request", json={"phone": "12345"})
    assert r.status_code == 422
    assert r.json()["errors"] == [{"field": "phone", "code": "phone.invalid"}]
    assert env.channel.sent == []


async def test_new_user_needs_consent_then_code_still_works(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    phone = env.new_phone()
    await env.client.post("/v1/auth/otp/request", json={"phone": phone})
    code = env.channel.last_code()
    r = await env.client.post("/v1/auth/otp/verify", json={"phone": phone, "code": code})
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "consent.required"
    assert {x["purpose"] for x in body["required"]} == {"terms", "privacy"}
    assert body["age_confirmation_required"] is True
    # The code was NOT burned: same code succeeds once consent is supplied.
    r = await env.client.post(
        "/v1/auth/otp/verify",
        json={"phone": phone, "code": code, "consents": ConsentBody, "age_confirmed": True},
    )
    assert r.status_code == 200
    out = r.json()
    assert out["is_new_user"] is True
    assert out["user"]["pending_consents"] == []
    assert out["refresh_token"].startswith("rk1_")
    assert out["token_type"] == "Bearer"
    assert r.headers["cache-control"] == "no-store"
    assert phone not in json.dumps(out)  # only the masked number is ever returned


async def test_existing_user_logs_in_without_consents(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    first = await sign_in(env)
    clock.advance(timedelta(seconds=31))  # resend cooldown
    await env.client.post("/v1/auth/otp/request", json={"phone": first["phone"]})
    r = await env.client.post(
        "/v1/auth/otp/verify", json={"phone": first["phone"], "code": env.channel.last_code()}
    )
    assert r.status_code == 200
    assert r.json()["is_new_user"] is False
    assert r.json()["user"]["id"] == first["user"]["id"]


async def test_wrong_code_counts_attempts_and_locks_challenge(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    phone = env.new_phone()
    await env.client.post("/v1/auth/otp/request", json={"phone": phone})
    good = env.channel.last_code()
    bad = "000000" if good != "000000" else "111111"
    remaining = []
    for _ in range(5):
        r = await env.client.post("/v1/auth/otp/verify", json={"phone": phone, "code": bad})
        assert r.status_code == 401 and r.json()["code"] == "otp.invalid"
        remaining.append(r.json()["attempts_remaining"])
    assert remaining == [4, 3, 2, 1, 0]  # counters persisted despite the error responses
    # Even the right code is now refused: the challenge is exhausted.
    r = await env.client.post(
        "/v1/auth/otp/verify",
        json={"phone": phone, "code": good, "consents": ConsentBody, "age_confirmed": True},
    )
    assert r.status_code == 401 and r.json()["code"] == "otp.expired"


async def test_code_expires(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    phone = env.new_phone()
    await env.client.post("/v1/auth/otp/request", json={"phone": phone})
    clock.advance(timedelta(seconds=env.settings.otp_ttl_seconds + 1))
    r = await env.client.post(
        "/v1/auth/otp/verify",
        json={
            "phone": phone,
            "code": env.channel.last_code(),
            "consents": ConsentBody,
            "age_confirmed": True,
        },
    )
    assert r.json()["code"] == "otp.expired"


async def test_verify_without_request_looks_like_expired(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    r = await env.client.post(
        "/v1/auth/otp/verify", json={"phone": env.new_phone(), "code": "123456"}
    )
    assert r.status_code == 401 and r.json()["code"] == "otp.expired"


async def test_newer_code_supersedes_older(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    phone = env.new_phone()
    await env.client.post("/v1/auth/otp/request", json={"phone": phone})
    old = env.channel.last_code()
    clock.advance(timedelta(seconds=31))
    await env.client.post("/v1/auth/otp/request", json={"phone": phone})
    new = env.channel.last_code()
    if old != new:
        r = await env.client.post("/v1/auth/otp/verify", json={"phone": phone, "code": old})
        assert r.json()["code"] == "otp.invalid"


async def test_code_is_hashed_at_rest(make_env, migrated: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    phone = env.new_phone()
    await env.client.post("/v1/auth/otp/request", json={"phone": phone})
    code = env.channel.last_code()
    async with migrated.connect() as conn:
        row = (
            await conn.execute(
                text("SELECT code_hash FROM otp_challenges WHERE identifier = :p"), {"p": phone}
            )
        ).one()
    assert len(row[0]) == 32 and code.encode() not in bytes(row[0])


# ---- throttles -------------------------------------------------------------------------------


async def test_resend_cooldown_then_phone_limit(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    phone = env.new_phone()
    assert (await env.client.post("/v1/auth/otp/request", json={"phone": phone})).status_code == 202
    r = await env.client.post("/v1/auth/otp/request", json={"phone": phone})
    assert r.status_code == 429 and r.json()["code"] == "otp.too_soon"
    assert int(r.headers["retry-after"]) >= 1
    for _ in range(2):
        clock.advance(timedelta(seconds=31))
        assert (
            await env.client.post("/v1/auth/otp/request", json={"phone": phone})
        ).status_code == 202
    clock.advance(timedelta(seconds=31))
    r = await env.client.post("/v1/auth/otp/request", json={"phone": phone})
    assert r.status_code == 429 and r.json()["code"] == "otp.phone_limited"  # 3 per 10 min
    clock.advance(timedelta(minutes=10))
    assert (await env.client.post("/v1/auth/otp/request", json={"phone": phone})).status_code == 202


async def test_ip_limit(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=3)
    for _ in range(3):
        r = await env.client.post("/v1/auth/otp/request", json={"phone": env.new_phone()})
        assert r.status_code == 202
    r = await env.client.post("/v1/auth/otp/request", json={"phone": env.new_phone()})
    assert r.status_code == 429 and r.json()["code"] == "otp.ip_limited"
    assert 0 < int(r.headers["retry-after"]) <= 3600


async def test_daily_budget_per_channel(make_env, migrated: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    async with migrated.connect() as conn:
        used = (
            await conn.execute(
                text(
                    "SELECT count(*) FROM otp_challenges WHERE channel='console' "
                    "AND created_at >= date_trunc('day', now())"
                )
            )
        ).scalar_one()
    env = await make_env(otp_daily_budget_per_channel=used + 1)
    assert (
        await env.client.post("/v1/auth/otp/request", json={"phone": env.new_phone()})
    ).status_code == 202
    r = await env.client.post("/v1/auth/otp/request", json={"phone": env.new_phone()})
    assert r.status_code == 429 and r.json()["code"] == "otp.budget_exhausted"


async def test_xff_ignored_without_trusted_proxy(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=2)
    for i in range(2):
        await env.client.post(
            "/v1/auth/otp/request",
            json={"phone": env.new_phone()},
            headers={"X-Forwarded-For": f"203.0.113.{i}"},
        )
    r = await env.client.post(
        "/v1/auth/otp/request",
        json={"phone": env.new_phone()},
        headers={"X-Forwarded-For": "203.0.113.99"},  # spoofing must not dodge the limit
    )
    assert r.status_code == 429


async def test_delivery_failure_is_503_and_not_counted(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    phone = env.new_phone()
    env.channel.fail = True
    r = await env.client.post("/v1/auth/otp/request", json={"phone": phone})
    assert r.status_code == 503 and r.json()["code"] == "otp.delivery_failed"
    env.channel.fail = False
    assert (await env.client.post("/v1/auth/otp/request", json={"phone": phone})).status_code == 202


# ---- idempotency -----------------------------------------------------------------------------


async def test_idempotent_request_replays_without_resending(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    phone = env.new_phone()
    h = {"Idempotency-Key": "key-0000-aaaa-1111"}
    r1 = await env.client.post("/v1/auth/otp/request", json={"phone": phone}, headers=h)
    r2 = await env.client.post("/v1/auth/otp/request", json={"phone": phone}, headers=h)
    assert r1.status_code == r2.status_code == 202 and r1.json() == r2.json()
    assert len(env.channel.sent) == 1  # no second SMS, no cooldown error
    r3 = await env.client.post("/v1/auth/otp/request", json={"phone": env.new_phone()}, headers=h)
    assert r3.status_code == 422 and r3.json()["code"] == "idempotency.key_reuse"
    bad = await env.client.post(
        "/v1/auth/otp/request", json={"phone": phone}, headers={"Idempotency-Key": "x"}
    )
    assert bad.status_code == 422 and bad.json()["code"] == "idempotency.key_invalid"


# ---- web cookie mode -------------------------------------------------------------------------


async def test_web_client_gets_httponly_cookie_and_csrf(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    out = await sign_in(env, client_id="web/0.1.0")
    assert out["refresh_token"] is None and out["csrf_token"]
    cookies = {c.name: c for c in env.client.cookies.jar}
    assert "rekebo_rt" in cookies and "rekebo_csrf" in cookies
    set_cookie = [
        h for h in (await _login_headers(env)).get_list("set-cookie") if h.startswith("rekebo_rt=")
    ]
    assert set_cookie and "HttpOnly" in set_cookie[0] and "SameSite=lax" in set_cookie[0]
    assert "Path=/v1/auth" in set_cookie[0]


async def _login_headers(env):  # type: ignore[no-untyped-def]
    phone = env.new_phone()
    await env.client.post("/v1/auth/otp/request", json={"phone": phone})
    r = await env.client.post(
        "/v1/auth/otp/verify",
        json={
            "phone": phone,
            "code": env.channel.last_code(),
            "consents": ConsentBody,
            "age_confirmed": True,
        },
        headers={"X-Client": "web/0.1.0"},
    )
    return r.headers


async def test_login_is_audited_without_pii(make_env, migrated: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    out = await sign_in(env)
    async with migrated.connect() as conn:
        rows = (
            await conn.execute(
                text("SELECT action, meta::text FROM audit_log WHERE entity_id = :u"),
                {"u": out["user"]["id"]},
            )
        ).all()
    assert any(a == "auth.register" for a, _ in rows)
    assert all(out["phone"] not in m for _, m in rows)
