import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import auth, lookups, new_slug, sign_in
from tests.s3 import category_id, evidence, staff_sign_in

pytestmark = pytest.mark.db

PIN = {"lat": -1.9441, "lng": 30.0619}
CHECK = {
    k: True
    for k in (
        "signage_visible",
        "address_matches",
        "equipment_present",
        "owner_present",
        "open_for_business",
    )
}


async def _onboard(env, agent, owner_phone, **over):  # type: ignore[no-untyped-def]
    lk = await lookups(env)
    body = {
        "owner_phone": owner_phone,
        "business": {
            "name": "Kamana Electronics",
            "slug": new_slug(),
            "lang": "rw",
            "admin_area_id": lk["district"]["id"],
            "category_ids": [await category_id(env, "phones")],
            "contact_phone": "0788555111",
            "location": PIN,
            **over,
        },
    }
    return await env.client.post("/v1/agent/onboard-business", json=body, headers=auth(agent))


async def test_agent_onboards_verifies_assigns_kit_and_owner_claims(  # type: ignore[no-untyped-def]
    make_env, admin_engine: AsyncEngine
) -> None:
    env = await make_env()
    agent = await staff_sign_in(env, admin_engine, "agent")
    admin = await staff_sign_in(env, admin_engine, "admin")
    owner_phone = env.new_phone()

    # Only agents can use agent mode.
    plain = await sign_in(env)
    assert (await _onboard(env, plain, owner_phone)).status_code == 403

    r = await _onboard(env, agent, owner_phone)
    assert r.status_code == 201, r.text
    biz = r.json()
    bid = biz["business_id"]
    mine = (await env.client.get("/v1/agent/my-businesses", headers=auth(agent))).json()
    row = next(b for b in mine if b["business_id"] == bid)
    assert row["claim_status"] == "pending_claim" and row["tier"] == "none"
    assert owner_phone not in str(row)  # only a masked number is shown

    # The unclaimed shop is already findable.
    found = (await env.client.get("/v1/public/search", params={"q": "kamana"})).json()
    assert bid in [s["id"] for s in found["shops"]]

    # Another agent cannot touch it (404, no hint it exists).
    other = await staff_sign_in(env, admin_engine, "agent")
    assert (
        await env.client.get(f"/v1/agent/businesses/{bid}", headers=auth(other))
    ).status_code == 404

    # Failing visits are recorded and change nothing; a passing visit needs every rule.
    url = f"/v1/agent/businesses/{bid}/verify-premises"
    photos = await evidence(env, agent, 3)
    far = await env.client.post(
        url,
        json={
            "checklist": CHECK,
            "owner_consented": True,
            "visit_lat": -1.99,
            "visit_lng": 30.12,
            "photo_media_ids": photos,
        },
        headers=auth(agent),
    )
    assert far.status_code == 422 and "premises.too_far" in far.text
    no_consent = await env.client.post(
        url,
        json={
            "checklist": CHECK,
            "owner_consented": False,
            "visit_lat": PIN["lat"],
            "visit_lng": PIN["lng"],
            "photo_media_ids": photos,
        },
        headers=auth(agent),
    )
    assert no_consent.status_code == 422
    follow = await env.client.post(
        url,
        json={
            "checklist": {**CHECK, "owner_present": False},
            "owner_consented": True,
            "visit_lat": PIN["lat"],
            "visit_lng": PIN["lng"],
            "photo_media_ids": [],
            "result": "follow_up",
            "notes": "Owner away, come back Friday",
        },
        headers=auth(agent),
    )
    assert follow.status_code == 200 and follow.json()["verified"] is False
    ok = await env.client.post(
        url,
        json={
            "checklist": CHECK,
            "owner_consented": True,
            "visit_lat": PIN["lat"] + 0.0003,
            "visit_lng": PIN["lng"],
            "photo_media_ids": photos,
        },
        headers=auth(agent),
    )
    assert ok.status_code == 200 and ok.json()["verified"] is True, ok.text
    public = (await env.client.get(f"/v1/public/businesses/{biz['slug']}")).json()
    assert public["verification_tier"] == "verified"

    # The grant waits for an admin spot-check; revoking it drops the shop to basic.
    qa = (
        await env.client.get(
            "/v1/admin/verification-queue", params={"qa_pending": True}, headers=auth(admin)
        )
    ).json()
    item = next(i for i in qa["items"] if i["business_id"] == bid)
    assert item["source"] == "agent" and item["qa_state"] == "pending"
    q = await env.client.post(
        f"/v1/admin/verification-requests/{item['id']}/qa",
        json={"confirm": False, "reason": "photos_unclear"},
        headers=auth(admin),
    )
    assert q.status_code == 200 and q.json()["qa_state"] == "revoked"
    public = (await env.client.get(f"/v1/public/businesses/{biz['slug']}")).json()
    assert public["verification_tier"] == "basic"

    # QR kit: admin mints, agent hands one over, a scan resolves to the shop.
    kits = (
        await env.client.post(
            "/v1/admin/qr-kits", json={"count": 3, "batch": "t1"}, headers=auth(admin)
        )
    ).json()
    code = kits[0]["code"]
    assert len(code) == 8
    given = await env.client.post(
        f"/v1/agent/businesses/{bid}/qr-kit", json={"code": code}, headers=auth(agent)
    )
    assert given.status_code == 200 and given.json()["status"] == "assigned"
    reuse = await env.client.post(
        f"/v1/agent/businesses/{bid}/qr-kit", json={"code": code}, headers=auth(agent)
    )
    assert reuse.status_code == 409
    scan = await env.client.get(f"/v1/public/qr/{code.lower()}")
    assert scan.json() == {"slug": biz["slug"]}
    assert (await env.client.get("/v1/public/qr/ABCDEFGH")).status_code == 404

    # The owner signs in with the recorded number and claims the shop.
    owner = await sign_in(env, owner_phone)
    claims = (await env.client.get("/v1/me/claims", headers=auth(owner))).json()
    assert [c["business_id"] for c in claims] == [bid]
    stranger = await sign_in(env)
    assert (await env.client.get("/v1/me/claims", headers=auth(stranger))).json() == []
    assert (
        await env.client.post(f"/v1/me/claims/{claims[0]['id']}/accept", headers=auth(stranger))
    ).status_code == 404
    acc = await env.client.post(f"/v1/me/claims/{claims[0]['id']}/accept", headers=auth(owner))
    assert acc.status_code == 200, acc.text
    mybiz = (await env.client.get("/v1/me/businesses", headers=auth(owner))).json()
    assert bid in [b["id"] for b in mybiz]
    v = (await env.client.get(f"/v1/businesses/{bid}/verification", headers=auth(owner))).json()
    assert v["tier"] == "basic"
    assert (await env.client.get("/v1/me/claims", headers=auth(owner))).json() == []


async def test_declined_claim_closes_the_shop(make_env, admin_engine: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    agent = await staff_sign_in(env, admin_engine, "agent")
    owner_phone = env.new_phone()
    r = await _onboard(env, agent, owner_phone, name="Nobody Asked Ltd")
    assert r.status_code == 201, r.text
    bid, slug = r.json()["business_id"], r.json()["slug"]
    owner = await sign_in(env, owner_phone)
    claim = (await env.client.get("/v1/me/claims", headers=auth(owner))).json()[0]
    d = await env.client.post(f"/v1/me/claims/{claim['id']}/decline", headers=auth(owner))
    assert d.status_code == 204
    assert (await env.client.get(f"/v1/public/businesses/{slug}")).status_code == 404
    found = (await env.client.get("/v1/public/search", params={"q": "nobody asked"})).json()
    assert bid not in [s["id"] for s in found["shops"]]
    taken = await env.client.get("/v1/businesses/slug-check", params={"slug": slug})
    assert taken.json()["available"] is False


async def test_daily_limit_and_bad_phone(make_env, admin_engine: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(agent_daily_onboard_limit=1)
    agent = await staff_sign_in(env, admin_engine, "agent")
    assert (await _onboard(env, agent, "12")).status_code == 422
    assert (await _onboard(env, agent, env.new_phone())).status_code == 201
    assert (await _onboard(env, agent, env.new_phone())).status_code == 429


async def test_agent_adds_listing_from_template(make_env, admin_engine: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    agent = await staff_sign_in(env, admin_engine, "agent")
    r = await _onboard(env, agent, env.new_phone())
    bid = r.json()["business_id"]
    tpls = (await env.client.get("/v1/catalog/templates", params={"lang": "en"})).json()
    tpl = next(t for t in tpls if not any(f["required"] for f in t["fields"]))
    made = await env.client.post(
        f"/v1/agent/businesses/{bid}/items/from-template",
        json={"template_id": tpl["id"], "price_min": 3000},
        headers=auth(agent),
    )
    assert made.status_code == 201, made.text
    other = await staff_sign_in(env, admin_engine, "agent")
    denied = await env.client.post(
        f"/v1/agent/businesses/{bid}/items/from-template",
        json={"template_id": tpl["id"]},
        headers=auth(other),
    )
    assert denied.status_code == 404
