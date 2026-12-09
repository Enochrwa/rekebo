import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import auth, create_shop, set_plan, sign_in

pytestmark = pytest.mark.db


async def _invite(env, owner, shop, phone, role="technician"):  # type: ignore[no-untyped-def]
    return await env.client.post(
        f"/v1/businesses/{shop['id']}/invitations",
        json={"phone": phone, "role": role},
        headers=auth(owner),
    )


async def _join(env, owner, shop, role="technician"):  # type: ignore[no-untyped-def]
    """Invite a brand-new phone, sign them in, accept. Returns their tokens."""
    phone = env.new_phone()
    assert (await _invite(env, owner, shop, phone, role)).status_code == 201
    member = await sign_in(env, phone)
    inv = (await env.client.get("/v1/me/invitations", headers=auth(member))).json()
    assert len(inv) == 1
    r = await env.client.post(f"/v1/invitations/{inv[0]['id']}/accept", headers=auth(member))
    assert r.status_code == 200 and r.json() == {"business_id": shop["id"]}
    return member


async def test_invite_by_phone_then_accept(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    owner = await sign_in(env)
    shop = await create_shop(env, owner)
    phone = env.new_phone()
    r = await _invite(env, owner, shop, phone, "technician")
    assert (
        r.status_code == 201
        and r.json()["phone_masked"] != phone
        and r.json()["role"] == "technician"
    )
    pending = (
        await env.client.get(f"/v1/businesses/{shop['id']}/invitations", headers=auth(owner))
    ).json()
    assert len(pending) == 1

    stranger = await sign_in(env)  # someone else cannot see or use it
    assert (await env.client.get("/v1/me/invitations", headers=auth(stranger))).json() == []
    assert (
        await env.client.post(f"/v1/invitations/{r.json()['id']}/accept", headers=auth(stranger))
    ).status_code == 404

    member = await sign_in(env, phone)  # the invitee signs in with the invited number
    inbox = (await env.client.get("/v1/me/invitations", headers=auth(member))).json()
    assert [(i["business_name"], i["business_slug"], i["role"]) for i in inbox] == [
        (shop["name"], shop["slug"], "technician")
    ]
    assert (
        await env.client.post(f"/v1/invitations/{inbox[0]['id']}/accept", headers=auth(member))
    ).status_code == 200
    assert (
        await env.client.post(f"/v1/invitations/{inbox[0]['id']}/accept", headers=auth(member))
    ).status_code == 404  # used

    mine = (await env.client.get("/v1/me/businesses", headers=auth(member))).json()
    assert [(b["slug"], b["role"]) for b in mine] == [(shop["slug"], "technician")]
    view = (await env.client.get(f"/v1/businesses/{shop['id']}", headers=auth(member))).json()
    assert view["my_role"] == "technician"
    team = (
        await env.client.get(f"/v1/businesses/{shop['id']}/members", headers=auth(owner))
    ).json()
    assert sorted((m["role"], m["is_me"]) for m in team) == [("owner", True), ("technician", False)]
    assert all(m["phone_masked"] and phone not in str(m) for m in team)
    assert (
        await env.client.get(f"/v1/businesses/{shop['id']}/invitations", headers=auth(owner))
    ).json() == []


async def test_invite_validation_and_duplicates(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    owner = await sign_in(env)
    shop = await create_shop(env, owner)
    assert (await _invite(env, owner, shop, "123")).status_code == 422
    assert (
        await _invite(env, owner, shop, env.new_phone(), "owner")
    ).status_code == 422  # not an invitable role
    phone = env.new_phone()
    assert (await _invite(env, owner, shop, phone)).status_code == 201
    r = await _invite(env, owner, shop, phone)
    assert r.status_code == 409 and r.json()["code"] == "business.invitation_exists"


async def test_decline_and_revoke_and_expiry(make_env, admin_engine: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    owner = await sign_in(env)
    shop = await create_shop(env, owner)
    p1, p2, p3 = env.new_phone(), env.new_phone(), env.new_phone()
    # (free plan = 3 seats, so at most two invitations are pending at once — one at a time here)
    i1 = (await _invite(env, owner, shop, p1)).json()
    u1 = await sign_in(env, p1)
    assert (
        await env.client.post(f"/v1/invitations/{i1['id']}/decline", headers=auth(u1))
    ).status_code == 204
    assert (await env.client.get("/v1/me/invitations", headers=auth(u1))).json() == []
    assert (
        await env.client.post(f"/v1/invitations/{i1['id']}/accept", headers=auth(u1))
    ).status_code == 404

    i2 = (await _invite(env, owner, shop, p2)).json()
    assert (
        await env.client.delete(
            f"/v1/businesses/{shop['id']}/invitations/{i2['id']}", headers=auth(owner)
        )
    ).status_code == 204
    u2 = await sign_in(env, p2)
    assert (
        await env.client.post(f"/v1/invitations/{i2['id']}/accept", headers=auth(u2))
    ).status_code == 404  # revoked

    i3 = (await _invite(env, owner, shop, p3)).json()
    u3 = await sign_in(env, p3)
    async with admin_engine.begin() as conn:
        await conn.execute(
            text("UPDATE invitations SET expires_at = now() - interval '1 day' WHERE id = :i"),
            {"i": i3["id"]},
        )
    assert (await env.client.get("/v1/me/invitations", headers=auth(u3))).json() == []
    r = await env.client.post(f"/v1/invitations/{i3['id']}/accept", headers=auth(u3))
    assert r.status_code == 410 and r.json()["code"] == "invitation.expired"


async def test_seat_limit_counts_members_and_pending_invitations(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()  # the eventual FREE plan: staff.members_max = 3 (owner + 2)
    owner = await sign_in(env)
    shop = await create_shop(env, owner)
    await set_plan(admin_engine, shop["id"], "free")
    await _join(env, owner, shop)
    first_pending = (await _invite(env, owner, shop, env.new_phone(), "cashier")).json()
    r = await _invite(env, owner, shop, env.new_phone(), "cashier")
    assert r.status_code == 403 and r.json()["code"] == "entitlement.limit_reached"
    assert (r.json()["capability"], r.json()["limit"]) == ("staff.members_max", 3)
    ent = (
        await env.client.get(f"/v1/businesses/{shop['id']}/entitlements", headers=auth(owner))
    ).json()
    assert (
        ent["plan_code"] == "free"
        and ent["usage"]["staff.members"] == 3
        and ent["capabilities"]["staff.members_max"] == 3
    )
    await env.client.delete(
        f"/v1/businesses/{shop['id']}/invitations/{first_pending['id']}", headers=auth(owner)
    )
    assert (
        await _invite(env, owner, shop, env.new_phone(), "cashier")
    ).status_code == 201  # seat freed


async def test_role_permissions(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    owner = await sign_in(env)
    shop = await create_shop(env, owner)
    manager = await _join(env, owner, shop, "manager")
    tech = await _join(env, owner, shop, "technician")
    base = f"/v1/businesses/{shop['id']}"
    # technician: read-only
    assert (
        await env.client.patch(base, json={"name": "Hijacked"}, headers=auth(tech))
    ).status_code == 403
    assert (
        await env.client.put(base + "/hours", json={"hours": []}, headers=auth(tech))
    ).status_code == 403
    assert (await _invite(env, tech, shop, env.new_phone(), "cashier")).status_code == 403
    assert (await env.client.get(base + "/members", headers=auth(tech))).status_code == 200
    # manager: can edit and invite staff, cannot invite managers or change roles
    assert (
        await env.client.patch(base, json={"description": "by manager"}, headers=auth(manager))
    ).status_code == 200
    r = await _invite(env, manager, shop, env.new_phone(), "manager")
    assert r.status_code == 403 and r.json()["code"] == "business.role_required"
    members = (await env.client.get(base + "/members", headers=auth(owner))).json()
    tech_id = next(m["user_id"] for m in members if m["role"] == "technician")
    owner_id = next(m["user_id"] for m in members if m["role"] == "owner")
    manager_id = next(m["user_id"] for m in members if m["role"] == "manager")
    assert (
        await env.client.patch(
            f"{base}/members/{tech_id}", json={"role": "manager"}, headers=auth(manager)
        )
    ).status_code == 403
    assert (
        await env.client.delete(f"{base}/members/{owner_id}", headers=auth(manager))
    ).status_code == 403
    assert (
        await env.client.delete(f"{base}/members/{manager_id}", headers=auth(tech))
    ).status_code == 403
    # owner promotes; manager may then remove technicians/cashiers but never other managers
    assert (
        await env.client.patch(
            f"{base}/members/{tech_id}", json={"role": "cashier"}, headers=auth(owner)
        )
    ).status_code == 204
    assert (
        await env.client.delete(f"{base}/members/{tech_id}", headers=auth(manager))
    ).status_code == 204
    assert (
        await env.client.get(base, headers=auth(tech))
    ).status_code == 404  # removed = locked out at once
    assert (
        await env.client.delete(f"{base}/members/{tech_id}", headers=auth(owner))
    ).status_code == 404


async def test_a_shop_always_keeps_an_owner(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    owner = await sign_in(env)
    shop = await create_shop(env, owner)
    base = f"/v1/businesses/{shop['id']}"
    me = next(
        m["user_id"]
        for m in (await env.client.get(base + "/members", headers=auth(owner))).json()
        if m["is_me"]
    )
    r = await env.client.delete(f"{base}/members/{me}", headers=auth(owner))
    assert r.status_code == 409 and r.json()["code"] == "business.last_owner"
    r = await env.client.patch(
        f"{base}/members/{me}", json={"role": "manager"}, headers=auth(owner)
    )
    assert r.status_code == 409 and r.json()["code"] == "business.last_owner"
    second = await _join(env, owner, shop, "manager")
    second_id = next(
        m["user_id"]
        for m in (await env.client.get(base + "/members", headers=auth(owner))).json()
        if m["role"] == "manager"
    )
    assert (
        await env.client.patch(
            f"{base}/members/{second_id}", json={"role": "owner"}, headers=auth(owner)
        )
    ).status_code == 204
    assert (
        await env.client.delete(f"{base}/members/{me}", headers=auth(owner))
    ).status_code == 204  # now allowed: leave
    assert (await env.client.get(base, headers=auth(owner))).status_code == 404
    assert (await env.client.get(base, headers=auth(second))).json()["my_role"] == "owner"


async def test_members_can_leave_and_a_new_phone_owner_isolated(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    owner = await sign_in(env)
    shop = await create_shop(env, owner)
    tech = await _join(env, owner, shop)
    base = f"/v1/businesses/{shop['id']}"
    me = (await env.client.get(base + "/members", headers=auth(tech))).json()
    my_id = next(m["user_id"] for m in me if m["is_me"])
    assert (
        await env.client.delete(f"{base}/members/{my_id}", headers=auth(tech))
    ).status_code == 204
    assert (await env.client.get(base, headers=auth(tech))).status_code == 404
    assert (await env.client.get("/v1/me/businesses", headers=auth(tech))).json() == []


async def test_inviting_an_existing_member_is_refused(make_env, admin_engine: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    owner = await sign_in(env)
    shop = await create_shop(env, owner)
    member_phone = env.new_phone()
    assert (await _invite(env, owner, shop, member_phone)).status_code == 201
    member = await sign_in(env, member_phone)
    inv = (await env.client.get("/v1/me/invitations", headers=auth(member))).json()[0]
    await env.client.post(f"/v1/invitations/{inv['id']}/accept", headers=auth(member))
    r = await _invite(env, owner, shop, member_phone)
    assert r.status_code == 409 and r.json()["code"] == "business.already_member"
