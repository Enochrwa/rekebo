"""S11-02: staff second factor (TOTP, recovery codes, step-up, lockout, admin reset)."""

import base64

import pytest
from app.core import clock, totp
from sqlalchemy import text

from tests.conftest import auth, sign_in

pytestmark = pytest.mark.db


async def _staff(make_env, admin_engine, role="admin"):  # type: ignore[no-untyped-def]
    env = await make_env(mfa_enforce_staff=True)
    tokens = await sign_in(env)
    async with admin_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO roles_platform (id, user_id, role) VALUES (gen_random_uuid(), :u, :r)"
            ),
            {"u": tokens["user"]["id"], "r": role},
        )
    # roles are read when a token is issued: refresh to get a token that carries them
    return env, tokens


async def _relogin(env, phone):  # type: ignore[no-untyped-def]
    clock.advance(__import__("datetime").timedelta(minutes=11))  # OTP throttle window
    return await sign_in(env, phone)


def _code(secret: str) -> str:
    return totp.code_for_step(secret, totp.step_at(clock.utcnow().timestamp()))


async def _enrol(env, tokens):  # type: ignore[no-untyped-def]
    r = await env.client.post("/v1/me/mfa/enrol", headers=auth(tokens))
    assert r.status_code == 200, r.text
    secret = r.json()["secret"]
    assert r.json()["otpauth_uri"].startswith("otpauth://totp/")
    used = _code(secret)
    c = await env.client.post("/v1/me/mfa/enrol/confirm", json={"code": used}, headers=auth(tokens))
    assert c.status_code == 200, c.text
    out = c.json()
    out["used_code"] = used
    return secret, out


def test_totp_matches_rfc6238_vector() -> None:
    secret = base64.b32encode(b"12345678901234567890").decode()  # RFC 6238 test key
    assert totp.code_for_step(secret, 59 // 30) == "287082"
    assert totp.verify(secret, "287082", now=59) == 1
    assert totp.verify(secret, "287082", now=59, after_step=1) is None  # replay
    assert totp.verify(secret, "000000", now=59) is None
    assert totp.verify(secret, "12345", now=59) is None


async def test_staff_routes_need_enrolment_then_verification(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env, t = await _staff(make_env, admin_engine)
    t = await _relogin(env, t["phone"])
    assert (await env.client.get("/v1/admin/stats", headers=auth(t))).json()["code"] == (
        "mfa.enrolment_required"
    )
    secret, done = await _enrol(env, t)
    assert len(done["recovery_codes"]) == 10 and done["status"]["verified"] is True
    assert (await env.client.get("/v1/admin/stats", headers=auth(t))).status_code == 200

    # a new device must step up
    t2 = await _relogin(env, t["phone"])
    denied = await env.client.get("/v1/admin/stats", headers=auth(t2))
    assert denied.status_code == 403 and denied.json()["code"] == "mfa.step_up_required"
    ok = await env.client.post("/v1/me/mfa/verify", json={"code": _code(secret)}, headers=auth(t2))
    assert ok.status_code == 200 and ok.json()["status"]["verified"] is True
    assert (await env.client.get("/v1/admin/stats", headers=auth(t2))).status_code == 200


async def test_code_cannot_be_replayed_and_wrong_codes_lock(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env, t = await _staff(make_env, admin_engine)
    t = await _relogin(env, t["phone"])
    secret, done = await _enrol(env, t)
    t2 = await _relogin(env, t["phone"])
    replay = await env.client.post(
        "/v1/me/mfa/verify", json={"code": done["used_code"]}, headers=auth(t2)
    )
    assert replay.status_code == 401 and replay.json()["code"] == "mfa.code_invalid"
    for _ in range(3):
        r = await env.client.post("/v1/me/mfa/verify", json={"code": "000000"}, headers=auth(t2))
        assert r.status_code == 401
    locked = await env.client.post("/v1/me/mfa/verify", json={"code": "000000"}, headers=auth(t2))
    assert locked.status_code == 401  # the fifth failure arms the lock
    again = await env.client.post(
        "/v1/me/mfa/verify", json={"code": _code(secret)}, headers=auth(t2)
    )
    assert again.status_code == 429 and again.json()["code"] == "mfa.locked"
    assert again.headers["retry-after"]


async def test_recovery_code_works_once(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env, t = await _staff(make_env, admin_engine)
    t = await _relogin(env, t["phone"])
    _, done = await _enrol(env, t)
    code = done["recovery_codes"][0]
    t2 = await _relogin(env, t["phone"])
    r = await env.client.post("/v1/me/mfa/verify", json={"recovery_code": code}, headers=auth(t2))
    assert r.status_code == 200 and r.json()["recovery_codes_left"] == 9
    t3 = await _relogin(env, t["phone"])
    r = await env.client.post("/v1/me/mfa/verify", json={"recovery_code": code}, headers=auth(t3))
    assert r.status_code == 401
    both = await env.client.post(
        "/v1/me/mfa/verify", json={"code": "123456", "recovery_code": code}, headers=auth(t3)
    )
    assert both.status_code == 422


async def test_staff_cannot_disable_but_others_can(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env, t = await _staff(make_env, admin_engine)
    t = await _relogin(env, t["phone"])
    secret, _ = await _enrol(env, t)
    clock.advance(__import__("datetime").timedelta(seconds=31))
    r = await env.client.request(
        "DELETE", "/v1/me/mfa", json={"code": _code(secret)}, headers=auth(t)
    )
    assert r.status_code == 403 and r.json()["code"] == "mfa.required_for_role"

    shop = await sign_in(env)  # an ordinary person
    secret, _ = await _enrol(env, shop)
    exp = await env.client.post("/v1/me/data-export", headers=auth(shop))
    assert exp.status_code == 202  # fresh from enrolment
    other = await _relogin(env, shop["phone"])
    blocked = await env.client.post("/v1/me/data-export", headers=auth(other))
    assert blocked.json()["code"] == "mfa.step_up_required"
    clock.advance(__import__("datetime").timedelta(seconds=31))
    off = await env.client.request(
        "DELETE", "/v1/me/mfa", json={"code": _code(secret)}, headers=auth(shop)
    )
    assert off.status_code == 204
    assert (await env.client.get("/v1/me/mfa", headers=auth(shop))).json()["enrolled"] is False


async def test_admin_reset_clears_colleague_and_is_audited(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env, boss = await _staff(make_env, admin_engine)
    boss = await _relogin(env, boss["phone"])
    await _enrol(env, boss)
    env2 = env
    mod = await sign_in(env2)
    async with admin_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO roles_platform (id, user_id, role) VALUES (gen_random_uuid(), :u, 'moderator')"
            ),
            {"u": mod["user"]["id"]},
        )
    mod = await _relogin(env2, mod["phone"])
    await _enrol(env2, mod)
    self_reset = await env.client.post(
        f"/v1/admin/users/{boss['user']['id']}/mfa/reset",
        json={"reason": "test"},
        headers=auth(boss),
    )
    assert self_reset.json()["code"] == "mfa.cannot_reset_self"
    denied = await env.client.post(
        f"/v1/admin/users/{boss['user']['id']}/mfa/reset",
        json={"reason": "test"},
        headers=auth(mod),
    )
    assert denied.status_code == 403
    ok = await env.client.post(
        f"/v1/admin/users/{mod['user']['id']}/mfa/reset",
        json={"reason": "lost phone"},
        headers=auth(boss),
    )
    assert ok.status_code == 204
    state = await env.client.get("/v1/me/mfa", headers=auth(mod))
    assert state.json()["enrolled"] is False and state.json()["verified"] is False
    async with admin_engine.connect() as conn:
        n = (
            await conn.execute(
                text("SELECT count(*) FROM audit_log WHERE action = 'mfa.admin_reset'")
            )
        ).scalar_one()
    assert n >= 1


async def test_enforcement_is_off_by_default_in_tests(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    async with admin_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO roles_platform (id, user_id, role) VALUES (gen_random_uuid(), :u, 'admin')"
            ),
            {"u": t["user"]["id"]},
        )
    t = await _relogin(env, t["phone"])
    assert (await env.client.get("/v1/admin/stats", headers=auth(t))).status_code == 200
