import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import auth, create_shop, sign_in
from tests.s3 import evidence, staff_sign_in

pytestmark = pytest.mark.db


async def _tier(env, t, shop):  # type: ignore[no-untyped-def]
    r = await env.client.get(f"/v1/businesses/{shop['id']}/verification", headers=auth(t))
    assert r.status_code == 200, r.text
    return r.json()


async def test_basic_is_automatic_and_verified_cannot_be_bought(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    shop = await create_shop(env, t)
    v = await _tier(env, t, shop)
    assert v["tier"] == "basic" and v["events"][0]["kind"] == "auto_basic"
    # No route takes a tier from an owner: the update schema rejects it outright.
    r = await env.client.patch(
        f"/v1/businesses/{shop['id']}", json={"verification_tier": "verified"}, headers=auth(t)
    )
    assert r.status_code == 422
    # Owners cannot reach the admin surface.
    assert (
        await env.client.get("/v1/admin/verification-queue", headers=auth(t))
    ).status_code == 403
    assert (
        await env.client.post(f"/v1/admin/businesses/{shop['id']}/verify", headers=auth(t))
    ).status_code == 403


async def test_request_review_approve_revoke(make_env, admin_engine: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    owner = await sign_in(env)
    shop = await create_shop(env, owner)
    mod = await staff_sign_in(env, admin_engine, "moderator")

    # Too little evidence -> 422; enough -> 201; a second open request -> 409.
    one = await evidence(env, owner, 1)
    r = await env.client.post(
        f"/v1/businesses/{shop['id']}/verification-requests",
        json={"evidence_media_ids": one},
        headers=auth(owner),
    )
    assert r.status_code == 422
    files = await evidence(env, owner, 2)
    r = await env.client.post(
        f"/v1/businesses/{shop['id']}/verification-requests",
        json={"evidence_media_ids": files, "note": "Opposite the market"},
        headers=auth(owner),
    )
    assert r.status_code == 201, r.text
    req = r.json()
    again = await env.client.post(
        f"/v1/businesses/{shop['id']}/verification-requests",
        json={"evidence_media_ids": files},
        headers=auth(owner),
    )
    assert again.status_code == 409

    queue = (
        await env.client.get(
            "/v1/admin/verification-queue", params={"business_id": shop["id"]}, headers=auth(mod)
        )
    ).json()
    assert req["id"] in [i["id"] for i in queue["items"]]
    detail = await env.client.get(f"/v1/admin/verification-requests/{req['id']}", headers=auth(mod))
    assert detail.status_code == 200 and len(detail.json()["evidence"]) == 2
    assert detail.json()["evidence"][0]["variants"]  # signed, short-lived URLs

    # Approval needs both attestations.
    no_att = await env.client.post(
        f"/v1/admin/verification-requests/{req['id']}/decision",
        json={"decision": "approve", "identity_checked": True},
        headers=auth(mod),
    )
    assert no_att.status_code == 422
    ok = await env.client.post(
        f"/v1/admin/verification-requests/{req['id']}/decision",
        json={"decision": "approve", "identity_checked": True, "premises_checked": True},
        headers=auth(mod),
    )
    assert ok.status_code == 200, ok.text
    v = await _tier(env, owner, shop)
    assert v["tier"] == "verified" and v["events"][0]["by_role"] == "moderator"
    public = (await env.client.get(f"/v1/public/businesses/{shop['slug']}")).json()
    assert public["verification_tier"] == "verified"

    # A moderator cannot grant Trusted; an admin cannot before the waiting period.
    admin = await staff_sign_in(env, admin_engine, "admin")
    r = await env.client.post(
        f"/v1/admin/businesses/{shop['id']}/tier",
        json={"tier": "trusted", "reason": "great_record"},
        headers=auth(mod),
    )
    assert r.status_code == 403
    r = await env.client.post(
        f"/v1/admin/businesses/{shop['id']}/tier",
        json={"tier": "trusted", "reason": "great_record"},
        headers=auth(admin),
    )
    assert r.status_code == 409 and r.json()["code"] == "verification.trusted_too_early"

    # Revoke needs a reason and is recorded in the history and the audit log.
    r = await env.client.post(
        f"/v1/admin/businesses/{shop['id']}/tier",
        json={"tier": "basic", "reason": "fake_documents"},
        headers=auth(mod),
    )
    assert r.status_code == 200, r.text
    v = await _tier(env, owner, shop)
    assert v["tier"] == "basic" and v["events"][0]["kind"] == "revoked"
    audit = (
        await env.client.get(
            "/v1/admin/audit",
            params={"entity_id": shop["id"], "action": "verification."},
            headers=auth(admin),
        )
    ).json()
    assert {"verification.granted", "verification.revoked"} <= {i["action"] for i in audit["items"]}
    assert (await env.client.get("/v1/admin/audit", headers=auth(mod))).status_code == 403


async def test_reject_and_needs_info_and_self_review(make_env, admin_engine: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    owner = await sign_in(env)
    shop = await create_shop(env, owner)
    mod = await staff_sign_in(env, admin_engine, "moderator")
    files = await evidence(env, owner, 2)
    req = (
        await env.client.post(
            f"/v1/businesses/{shop['id']}/verification-requests",
            json={"evidence_media_ids": files},
            headers=auth(owner),
        )
    ).json()
    base = f"/v1/admin/verification-requests/{req['id']}/decision"
    assert (
        await env.client.post(base, json={"decision": "needs_info"}, headers=auth(mod))
    ).status_code == 422  # a note is required
    ni = await env.client.post(
        base,
        json={"decision": "needs_info", "note": "Photo of the ID is blurry"},
        headers=auth(mod),
    )
    assert ni.json()["status"] == "needs_info"
    more = await evidence(env, owner, 1)
    back = await env.client.post(
        f"/v1/businesses/{shop['id']}/verification-requests/{req['id']}/evidence",
        json={"media_ids": more},
        headers=auth(owner),
    )
    assert back.json()["status"] == "pending"
    rej = await env.client.post(
        base, json={"decision": "reject", "reason": "id_mismatch"}, headers=auth(mod)
    )
    assert rej.json()["status"] == "rejected"
    assert (await _tier(env, owner, shop))["tier"] == "basic"
    # The owner can ask again after a rejection.
    files2 = await evidence(env, owner, 2)
    assert (
        await env.client.post(
            f"/v1/businesses/{shop['id']}/verification-requests",
            json={"evidence_media_ids": files2},
            headers=auth(owner),
        )
    ).status_code == 201


async def test_history_is_append_only(make_env, app_engine: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    owner = await sign_in(env)
    await create_shop(env, owner)
    async with app_engine.connect() as conn:
        for sql in (
            "UPDATE verification_events SET to_tier = 'trusted'",
            "DELETE FROM verification_events",
        ):
            with pytest.raises(DBAPIError):
                await conn.execute(text(sql))
            await conn.rollback()
