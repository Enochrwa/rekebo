import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import auth, create_shop, sign_in
from tests.s3 import staff_sign_in

pytestmark = pytest.mark.db


async def test_permission_matrix_is_enforced(make_env, admin_engine: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    mod = await staff_sign_in(env, admin_engine, "moderator")
    agent = await staff_sign_in(env, admin_engine, "agent")
    admin = await staff_sign_in(env, admin_engine, "admin")
    user = await sign_in(env)
    gets = {
        "/v1/admin/stats": {"admin": 200, "moderator": 200, "agent": 403, "user": 403},
        "/v1/admin/audit": {"admin": 200, "moderator": 403, "agent": 403, "user": 403},
        "/v1/admin/users/roles": {"admin": 200, "moderator": 403, "agent": 403, "user": 403},
        "/v1/admin/qr-kits": {"admin": 200, "moderator": 403, "agent": 403, "user": 403},
        "/v1/admin/verification-queue": {"admin": 200, "moderator": 200, "agent": 403, "user": 403},
    }
    who = {"admin": admin, "moderator": mod, "agent": agent, "user": user}
    for url, expected in gets.items():
        for name, tok in who.items():
            r = await env.client.get(url, headers=auth(tok))
            assert r.status_code == expected[name], (url, name, r.text)
        assert (await env.client.get(url)).status_code == 401


async def test_role_management_and_stats(make_env, admin_engine: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    admin = await staff_sign_in(env, admin_engine, "admin")
    person = await sign_in(env)
    g = await env.client.post(
        "/v1/admin/users/roles",
        json={"phone": person["phone"], "role": "agent"},
        headers=auth(admin),
    )
    assert g.status_code == 200 and g.json()["changed"] is True
    again = await env.client.post(
        "/v1/admin/users/roles",
        json={"phone": person["phone"], "role": "agent"},
        headers=auth(admin),
    )
    assert again.json()["changed"] is False
    unknown = await env.client.post(
        "/v1/admin/users/roles",
        json={"phone": env.new_phone(), "role": "agent"},
        headers=auth(admin),
    )
    assert unknown.status_code == 404
    holders = (
        await env.client.get("/v1/admin/users/roles", params={"role": "agent"}, headers=auth(admin))
    ).json()
    uid = g.json()["user_id"]
    assert uid in [h["user_id"] for h in holders]
    r = await env.client.request(
        "DELETE",
        "/v1/admin/users/roles",
        json={"user_id": uid, "role": "agent"},
        headers=auth(admin),
    )
    assert r.status_code == 204
    me = await env.client.request(
        "DELETE",
        "/v1/admin/users/roles",
        json={
            "user_id": (await env.client.get("/v1/me", headers=auth(admin))).json()["id"],
            "role": "admin",
        },
        headers=auth(admin),
    )
    assert me.status_code == 409
    stats = (await env.client.get("/v1/admin/stats", headers=auth(admin))).json()
    assert stats["businesses_total"] >= 0 and set(stats["businesses_by_tier"]) == {
        "none",
        "basic",
        "verified",
        "trusted",
    }


async def test_moderation_removes_shop_from_search(make_env, admin_engine: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    owner = await sign_in(env)
    shop = await create_shop(env, owner, name="Quasar Gadgets")
    mod = await staff_sign_in(env, admin_engine, "moderator")
    assert shop["id"] in [
        s["id"]
        for s in (await env.client.get("/v1/public/search", params={"q": "quasar"})).json()["shops"]
    ]
    r = await env.client.post(
        f"/v1/admin/businesses/{shop['id']}/status",
        json={"status": "suspended", "reason": "complaints"},
        headers=auth(mod),
    )
    assert r.status_code == 200, r.text
    assert shop["id"] not in [
        s["id"]
        for s in (await env.client.get("/v1/public/search", params={"q": "quasar"})).json()["shops"]
    ]
    assert (await env.client.get(f"/v1/public/businesses/{shop['slug']}")).status_code == 404
    back = await env.client.post(
        f"/v1/admin/businesses/{shop['id']}/status",
        json={"status": "active", "reason": "resolved"},
        headers=auth(mod),
    )
    assert back.status_code == 200
    assert shop["id"] in [
        s["id"]
        for s in (await env.client.get("/v1/public/search", params={"q": "quasar"})).json()["shops"]
    ]
