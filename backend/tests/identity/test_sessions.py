import asyncio
from datetime import timedelta

import pytest
from app.core import clock
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import sign_in

pytestmark = pytest.mark.db


def bearer(tokens: dict) -> dict[str, str]:  # type: ignore[type-arg]
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def test_me_requires_a_valid_token(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    r = await env.client.get("/v1/me")
    assert r.status_code == 401 and r.json()["code"] == "auth.unauthorized"
    assert r.headers["www-authenticate"] == "Bearer"
    r = await env.client.get("/v1/me", headers={"Authorization": "Bearer nonsense"})
    assert r.json()["code"] == "auth.token_invalid"


async def test_me_returns_masked_phone_and_profile_update(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    me = (await env.client.get("/v1/me", headers=bearer(t))).json()
    assert me["identifiers"][0]["masked"] != t["phone"] and me["identifiers"][0]["verified"]
    r = await env.client.patch(
        "/v1/me", json={"display_name": "  Aline  ", "lang": "fr"}, headers=bearer(t)
    )
    assert r.json()["display_name"] == "Aline" and r.json()["lang"] == "fr"
    r = await env.client.patch("/v1/me", json={"display_name": None}, headers=bearer(t))
    assert r.json()["display_name"] is None
    r = await env.client.patch("/v1/me", json={"lang": "xx"}, headers=bearer(t))
    assert r.status_code == 422
    r = await env.client.patch("/v1/me", json={"is_admin": True}, headers=bearer(t))
    assert r.status_code == 422  # extra fields forbidden


async def test_access_token_expires(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    clock.advance(timedelta(seconds=env.settings.access_token_ttl_seconds + 5))
    # The JWT library validates exp against wall-clock time, so build an already-expired token.
    from app.core.security import JwtKeyring

    keyring: JwtKeyring = env.client._transport.app.state.identity.keyring  # type: ignore[attr-defined]
    expired, _ = keyring.issue_access_token(
        user_id=__import__("uuid").UUID(t["user"]["id"]),
        session_id=__import__("uuid").UUID(t["session_id"]),
        roles=frozenset(),
        ttl_seconds=1,
        now=clock.utcnow() - timedelta(hours=1),
    )
    r = await env.client.get("/v1/me", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401 and r.json()["code"] == "auth.token_expired"


async def test_refresh_rotates_and_old_token_is_dead(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    r = await env.client.post("/v1/auth/refresh", json={"refresh_token": t["refresh_token"]})
    assert r.status_code == 200
    new = r.json()
    assert new["refresh_token"] != t["refresh_token"] and new["session_id"] == t["session_id"]
    assert (await env.client.get("/v1/me", headers=bearer(new))).status_code == 200

    # Replaying the old token inside the grace window: benign race, family stays alive.
    r = await env.client.post("/v1/auth/refresh", json={"refresh_token": t["refresh_token"]})
    assert r.status_code == 409 and r.json()["code"] == "auth.refresh_in_flight"
    assert (await env.client.get("/v1/me", headers=bearer(new))).status_code == 200


async def test_reuse_after_grace_revokes_the_whole_family(make_env, migrated: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    new = (
        await env.client.post("/v1/auth/refresh", json={"refresh_token": t["refresh_token"]})
    ).json()
    clock.advance(timedelta(seconds=env.settings.refresh_reuse_grace_seconds + 1))
    r = await env.client.post("/v1/auth/refresh", json={"refresh_token": t["refresh_token"]})
    assert r.status_code == 401 and r.json()["code"] == "auth.refresh_reused"
    # The thief AND the legitimate holder are both out; access tokens die immediately too.
    r = await env.client.post("/v1/auth/refresh", json={"refresh_token": new["refresh_token"]})
    assert r.json()["code"] == "auth.session_revoked"
    r = await env.client.get("/v1/me", headers=bearer(new))
    assert r.json()["code"] == "auth.session_revoked"
    async with migrated.connect() as conn:  # revocation was committed despite the 401
        actions = (
            (
                await conn.execute(
                    text("SELECT action FROM audit_log WHERE entity_id = :s"),
                    {"s": t["session_id"]},
                )
            )
            .scalars()
            .all()
        )
    assert "auth.refresh_reuse_detected" in actions


async def test_concurrent_refresh_only_one_wins(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    results = await asyncio.gather(
        *[
            env.client.post("/v1/auth/refresh", json={"refresh_token": t["refresh_token"]})
            for _ in range(4)
        ]
    )
    codes = sorted(r.status_code for r in results)
    assert codes == [200, 409, 409, 409]


async def test_refresh_expires_after_ttl(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    clock.advance(timedelta(days=env.settings.refresh_token_ttl_days, seconds=1))
    r = await env.client.post("/v1/auth/refresh", json={"refresh_token": t["refresh_token"]})
    assert r.status_code == 401 and r.json()["code"] == "auth.session_expired"


async def test_refresh_requires_a_token(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    r = await env.client.post("/v1/auth/refresh")
    assert r.json()["code"] == "auth.refresh_missing"
    r = await env.client.post("/v1/auth/refresh", json={"refresh_token": "rk1_nope"})
    assert r.json()["code"] == "auth.refresh_invalid"


async def test_logout_revokes_immediately(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    assert (await env.client.post("/v1/auth/logout", headers=bearer(t))).status_code == 204
    assert (await env.client.get("/v1/me", headers=bearer(t))).json()["code"] == (
        "auth.session_revoked"
    )
    r = await env.client.post("/v1/auth/refresh", json={"refresh_token": t["refresh_token"]})
    assert r.json()["code"] == "auth.session_revoked"


async def test_logout_with_only_refresh_token(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    r = await env.client.post("/v1/auth/logout", json={"refresh_token": t["refresh_token"]})
    assert r.status_code == 204
    r = await env.client.post("/v1/auth/refresh", json={"refresh_token": t["refresh_token"]})
    assert r.status_code == 401


async def test_web_cookie_refresh_needs_csrf(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env, client_id="web/0.1.0")
    r = await env.client.post("/v1/auth/refresh")  # cookie present, header missing
    assert r.status_code == 403 and r.json()["code"] == "auth.csrf_failed"
    r = await env.client.post("/v1/auth/refresh", headers={"X-CSRF-Token": "wrong"})
    assert r.status_code == 403
    r = await env.client.post(
        "/v1/auth/refresh", headers={"X-CSRF-Token": t["csrf_token"], "X-Client": "web/0.1.0"}
    )
    assert r.status_code == 200 and r.json()["refresh_token"] is None and r.json()["csrf_token"]
    # logout clears cookies
    r = await env.client.post("/v1/auth/logout", headers={"X-CSRF-Token": r.json()["csrf_token"]})
    assert r.status_code == 204
    assert not [c for c in env.client.cookies.jar if c.name == "rekebo_rt" and c.value]


async def test_list_and_revoke_devices(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    a = await sign_in(env)
    # second device for the same user
    clock.advance(timedelta(seconds=31))
    await env.client.post("/v1/auth/otp/request", json={"phone": a["phone"]})
    b = (
        await env.client.post(
            "/v1/auth/otp/verify",
            json={
                "phone": a["phone"],
                "code": env.channel.last_code(),
                "device_label": "Tecno Spark",
            },
        )
    ).json()
    sessions = (await env.client.get("/v1/me/sessions", headers=bearer(a))).json()
    assert len(sessions) == 2
    assert [s["current"] for s in sessions].count(True) == 1
    assert {s["device_label"] for s in sessions} >= {"Tecno Spark"}

    r = await env.client.delete(f"/v1/me/sessions/{b['session_id']}", headers=bearer(a))
    assert r.status_code == 204
    assert (await env.client.get("/v1/me", headers=bearer(b))).status_code == 401
    r = await env.client.delete(f"/v1/me/sessions/{b['session_id']}", headers=bearer(a))
    assert r.status_code == 404

    # cannot touch another user's session
    other = await sign_in(env)
    r = await env.client.delete(f"/v1/me/sessions/{other['session_id']}", headers=bearer(a))
    assert r.status_code == 404
    assert (await env.client.get("/v1/me", headers=bearer(other))).status_code == 200


async def test_revoke_all_other_devices(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    a = await sign_in(env)
    for _ in range(2):
        clock.advance(timedelta(seconds=31))
        await env.client.post("/v1/auth/otp/request", json={"phone": a["phone"]})
        await env.client.post(
            "/v1/auth/otp/verify",
            json={"phone": a["phone"], "code": env.channel.last_code()},
        )
    r = await env.client.delete("/v1/me/sessions", headers=bearer(a))
    assert r.json() == {"revoked": 2}
    sessions = (await env.client.get("/v1/me/sessions", headers=bearer(a))).json()
    assert len(sessions) == 1 and sessions[0]["current"]


async def test_platform_role_gate(make_env, migrated: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    from app.api.deps import require_platform_role

    env = await make_env()
    t = await sign_in(env)
    assert t["user"]["roles"] == []
    app = env.client._transport.app  # type: ignore[attr-defined]
    if not any(getattr(r, "path", "") == "/_test/admin" for r in app.routes):

        @app.get(
            "/_test/admin",
            dependencies=[__import__("fastapi").Depends(require_platform_role("admin"))],
        )
        async def _admin() -> dict[str, bool]:
            return {"ok": True}

    assert (await env.client.get("/_test/admin", headers=bearer(t))).json()["code"] == (
        "auth.role_required"
    )
    async with migrated.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO roles_platform (id, user_id, role) "
                "VALUES (gen_random_uuid(), :u, 'admin')"
            ),
            {"u": t["user"]["id"]},
        )
    # Roles ride in the token: refresh to pick up the new claim.
    new = (
        await env.client.post("/v1/auth/refresh", json={"refresh_token": t["refresh_token"]})
    ).json()
    assert new["user"]["roles"] == ["admin"]
    assert (await env.client.get("/_test/admin", headers=bearer(new))).json() == {"ok": True}


async def test_suspended_user_is_locked_out(make_env, migrated: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    async with migrated.begin() as conn:
        await conn.execute(
            text("UPDATE users SET status='suspended' WHERE id = :u"), {"u": t["user"]["id"]}
        )
    assert (await env.client.get("/v1/me", headers=bearer(t))).status_code == 401
    r = await env.client.post("/v1/auth/refresh", json={"refresh_token": t["refresh_token"]})
    assert r.status_code == 403
    clock.advance(timedelta(seconds=31))
    await env.client.post("/v1/auth/otp/request", json={"phone": t["phone"]})
    r = await env.client.post(
        "/v1/auth/otp/verify", json={"phone": t["phone"], "code": env.channel.last_code()}
    )
    assert r.status_code == 403


async def test_csrf_endpoint_restores_token_after_reload(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    assert (await env.client.get("/v1/auth/csrf")).json() == {"csrf_token": None}
    t = await sign_in(env, client_id="web/0.1.0")
    r = await env.client.get("/v1/auth/csrf")
    assert r.json() == {"csrf_token": t["csrf_token"]} and r.headers["cache-control"] == "no-store"
    # a reloaded SPA (token lost from memory) can now refresh using only cookies + this token
    r2 = await env.client.post(
        "/v1/auth/refresh",
        headers={"X-CSRF-Token": r.json()["csrf_token"], "X-Client": "web/0.1.0"},
    )
    assert r2.status_code == 200
