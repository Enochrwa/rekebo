import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import (
    auth,
    create_shop,
    lookups,
    make_image,
    new_slug,
    set_plan,
    sign_in,
    upload,
)

pytestmark = pytest.mark.db


async def test_full_creation_and_public_page(make_env, admin_engine: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    lk = await lookups(env)
    logo = await upload(
        env,
        t,
        purpose="shop_logo",
        data=make_image((400, 400), "PNG", mode="RGBA", color=(0, 90, 80, 255)),
    )
    cover = await upload(env, t, purpose="shop_cover", data=make_image((2000, 1200), gps=True))
    photos = [
        await upload(env, t, purpose="shop_photo", data=make_image((900, 700), gps=True))
        for _ in range(2)
    ]
    slug = new_slug()
    shop = await create_shop(
        env,
        t,
        slug=slug.upper(),  # normalised to lower case
        description="Screens, batteries and charging ports. 5 years in Nyabugogo.",
        address_hint="Next to the Total station",
        whatsapp_phone="+250 788 123 456",
        category_ids=[lk["cats"][0]["id"], lk["cats"][0]["children"][0]["id"]],
        hours=[{"weekday": d, "opens": "08:00", "closes": "18:00"} for d in range(6)],
        logo_media_id=logo["id"],
        cover_media_id=cover["id"],
        photo_media_ids=[p["id"] for p in photos],
    )
    assert shop["slug"] == slug and shop["my_role"] == "owner" and shop["status"] == "active"
    assert (
        len(shop["public_code"]) == 12 and shop["verification_tier"] == "basic"
    )  # complete profile -> automatic Basic (S3)
    assert shop["contact_phone"] == "+250788123456" and shop["whatsapp_phone"] == "+250788123456"
    assert shop["location"] == {"lat": -1.9441, "lng": 30.0619}
    assert shop["area"]["name"] == "Gasabo" and shop["area"]["parent_name"] == "Umujyi wa Kigali"
    assert {c["slug"] for c in shop["categories"]} == {"phones", "smartphones"}
    assert len(shop["hours"]) == 6 and len(shop["photos"]) == 2
    assert shop["logo"]["variants"]["sq128"]["width"] == 128 and "og" in shop["cover"]["variants"]

    # Anonymous visitors get the public page.
    anon = await env.client.get(f"/v1/public/businesses/{slug}")
    assert anon.status_code == 200 and anon.headers["cache-control"].startswith("public")
    pub = anon.json()
    assert pub["name"] == "Mugisha Phone Repair" and pub["whatsapp_phone"] == "+250788123456"
    assert "id" not in pub and "created_by_user_id" not in pub and "plan_id" not in pub
    assert pub["cover"]["variants"]["og"]["width"] == 1200

    mine = (await env.client.get("/v1/me/businesses", headers=auth(t))).json()
    assert [(b["slug"], b["role"]) for b in mine] == [(slug, "owner")]
    async with admin_engine.connect() as conn:  # BYPASSRLS: the migrator is subject to FORCE RLS
        q = lambda sql: conn.execute(text(sql), {"i": shop["id"]})  # noqa: E731
        actions = (await q("SELECT action FROM audit_log WHERE entity_id = :i")).scalars().all()
        owner = (await q("SELECT role FROM memberships WHERE business_id = :i")).scalars().all()
    assert "business.created" in actions and owner == ["owner"]


@pytest.mark.parametrize(
    ("slug", "reason"),
    [
        ("ab", "slug.length"),
        ("a" * 33, "slug.length"),
        ("has space", "slug.format"),
        ("-lead", "slug.format"),
        ("trail-", "slug.format"),
        ("dou--ble", "slug.format"),
        ("caf\u00e9-shop", "slug.format"),
        ("under_score", "slug.format"),
        ("12345", "slug.numeric"),
        ("login", "slug.reserved"),
        ("account", "slug.reserved"),
        ("rekebo-kigali", "slug.reserved"),
        ("mtn", "slug.reserved"),
        ("api", "slug.reserved"),
        ("RW", "slug.length"),
        ("rwanda", "slug.reserved"),
    ],
)
async def test_slug_policy_is_enforced_on_create_and_slug_check(
    make_env, slug: str, reason: str
) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    chk = (await env.client.get("/v1/businesses/slug-check", params={"slug": slug})).json()
    assert chk["available"] is False and chk["reason"] == reason
    lk = await lookups(env)
    r = await env.client.post(
        "/v1/businesses",
        json={
            "name": "X Shop",
            "slug": slug,
            "admin_area_id": lk["district"]["id"],
            "category_ids": [lk["cats"][0]["id"]],
        },
        headers=auth(t),
    )
    if len(slug) < 3 or len(slug) > 32:
        assert r.status_code == 422  # schema-level length
    else:
        assert r.status_code == 422 and r.json()["errors"] == [{"field": "slug", "code": reason}]


async def test_slug_taken_and_concurrent_race(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    a, b = await sign_in(env), await sign_in(env)
    shop = await create_shop(env, a)
    chk = (
        await env.client.get("/v1/businesses/slug-check", params={"slug": shop["slug"].upper()})
    ).json()
    assert chk == {"slug": shop["slug"], "available": False, "reason": "slug.taken"}
    lk = await lookups(env)
    body = {
        "name": "Clone",
        "slug": shop["slug"],
        "admin_area_id": lk["district"]["id"],
        "category_ids": [lk["cats"][0]["id"]],
    }
    r = await env.client.post("/v1/businesses", json=body, headers=auth(b))
    assert r.status_code == 409 and r.json()["code"] == "business.slug_taken"

    contested = new_slug()
    users = [await sign_in(env) for _ in range(4)]
    results = await asyncio.gather(
        *[
            env.client.post("/v1/businesses", json={**body, "slug": contested}, headers=auth(u))
            for u in users
        ]
    )
    assert sorted(r.status_code for r in results) == [201, 409, 409, 409]
    assert (await env.client.get("/v1/businesses/slug-check", params={"slug": new_slug()})).json()[
        "available"
    ] is True


@pytest.mark.parametrize(
    ("over", "field", "code"),
    [
        ({"contact_phone": "12345"}, "contact_phone", "phone.invalid"),
        ({"whatsapp_phone": "not a phone"}, "whatsapp_phone", "phone.invalid"),
        ({"location": {"lat": 48.85, "lng": 2.35}}, "location", "location.out_of_country"),
        (
            {"location": {"lat": 30.06, "lng": -1.94}},
            "location",
            "location.out_of_country",
        ),  # lat/lng swapped
    ],
)
async def test_field_validation(make_env, over, field, code) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    lk = await lookups(env)
    r = await env.client.post(
        "/v1/businesses",
        json={
            "name": "Valid Name",
            "slug": new_slug(),
            "admin_area_id": lk["district"]["id"],
            "category_ids": [lk["cats"][0]["id"]],
            **over,
        },
        headers=auth(t),
    )
    assert r.status_code == 422 and {"field": field, "code": code} in r.json()["errors"]


async def test_area_and_category_must_exist(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    lk = await lookups(env)
    provinces = (await env.client.get("/v1/admin-areas", params={"level": "province"})).json()
    base = {"name": "Valid Name", "slug": new_slug()}
    cat = lk["cats"][0]["id"]
    r = await env.client.post(
        "/v1/businesses",
        json={**base, "admin_area_id": provinces[0]["id"], "category_ids": [cat]},
        headers=auth(t),
    )
    assert r.json()["errors"] == [{"field": "admin_area_id", "code": "admin_area.invalid"}]
    r = await env.client.post(
        "/v1/businesses",
        json={
            **base,
            "admin_area_id": lk["district"]["id"],
            "category_ids": ["00000000-0000-0000-0000-000000000000"],
        },
        headers=auth(t),
    )
    assert r.status_code == 422 and r.json()["code"] == "category.invalid"
    r = await env.client.post(
        "/v1/businesses",
        json={**base, "admin_area_id": lk["district"]["id"], "category_ids": []},
        headers=auth(t),
    )
    assert r.status_code == 422


async def test_media_must_be_yours_ready_and_the_right_purpose(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    a, b = await sign_in(env), await sign_in(env)
    lk = await lookups(env)
    body = {
        "name": "Valid Name",
        "admin_area_id": lk["district"]["id"],
        "category_ids": [lk["cats"][0]["id"]],
    }
    theirs = await upload(env, b, purpose="shop_logo", data=make_image((200, 200)))
    r = await env.client.post(
        "/v1/businesses",
        json={**body, "slug": new_slug(), "logo_media_id": theirs["id"]},
        headers=auth(a),
    )
    assert r.status_code == 422 and r.json()["code"] == "media.invalid_reference"
    pending = (
        await env.client.post(
            "/v1/media",
            json={"purpose": "shop_logo", "content_type": "image/jpeg", "size_bytes": 10},
            headers=auth(a),
        )
    ).json()
    r = await env.client.post(
        "/v1/businesses",
        json={**body, "slug": new_slug(), "logo_media_id": pending["id"]},
        headers=auth(a),
    )
    assert r.json()["code"] == "media.invalid_reference"
    photo = await upload(env, a, purpose="shop_photo", data=make_image((200, 200)))
    r = await env.client.post(
        "/v1/businesses",
        json={**body, "slug": new_slug(), "logo_media_id": photo["id"]},
        headers=auth(a),
    )
    assert (
        r.status_code == 422
        and {"field": "media", "code": "media.wrong_purpose"} in r.json()["errors"]
    )
    private = await upload(env, a, purpose="request_photo", data=make_image((200, 200)))
    r = await env.client.post(
        "/v1/businesses",
        json={**body, "slug": new_slug(), "photo_media_ids": [private["id"]]},
        headers=auth(a),
    )
    assert r.status_code == 422  # a customer's private photo can never become public shop media


async def test_idempotency_key_prevents_duplicate_shops(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    lk = await lookups(env)
    body = {
        "name": "Valid Name",
        "slug": new_slug(),
        "admin_area_id": lk["district"]["id"],
        "category_ids": [lk["cats"][0]["id"]],
    }
    h = {**auth(t), "Idempotency-Key": "create-shop-0001"}
    r1 = await env.client.post("/v1/businesses", json=body, headers=h)
    r2 = await env.client.post(
        "/v1/businesses", json=body, headers=h
    )  # the retry after a dropped connection
    assert r1.status_code == r2.status_code == 201 and r1.json()["id"] == r2.json()["id"]
    assert len((await env.client.get("/v1/me/businesses", headers=auth(t))).json()) == 1
    r3 = await env.client.post("/v1/businesses", json={**body, "name": "Other Name"}, headers=h)
    assert r3.status_code == 422 and r3.json()["code"] == "idempotency.key_reuse"


async def test_limits_per_account_and_per_plan(make_env, admin_engine: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(max_businesses_per_user=2)
    t = await sign_in(env)
    await create_shop(env, t)
    await create_shop(env, t)
    lk = await lookups(env)
    r = await env.client.post(
        "/v1/businesses",
        json={
            "name": "Third Shop",
            "slug": new_slug(),
            "admin_area_id": lk["district"]["id"],
            "category_ids": [lk["cats"][0]["id"]],
        },
        headers=auth(t),
    )
    assert r.status_code == 403 and r.json()["code"] == "business.limit_reached"

    # Pilot plan (the default) allows 7 gallery photos; the eventual FREE plan caps at 6.
    env2 = await make_env()
    t2 = await sign_in(env2)
    photos = [
        await upload(env2, t2, purpose="shop_photo", data=make_image((64, 64), color=(i, 5, 5)))
        for i in range(7)
    ]
    ids = [p["id"] for p in photos]
    shop = await create_shop(env2, t2, photo_media_ids=ids)
    assert len(shop["photos"]) == 7
    await set_plan(admin_engine, shop["id"], "free")
    r = await env2.client.patch(
        f"/v1/businesses/{shop['id']}", json={"photo_media_ids": ids}, headers=auth(t2)
    )
    assert r.status_code == 403 and r.json()["code"] == "entitlement.limit_reached"
    assert (r.json()["capability"], r.json()["limit"]) == ("shop.photos_max", 6)
    ok = await env2.client.patch(
        f"/v1/businesses/{shop['id']}", json={"photo_media_ids": ids[:6]}, headers=auth(t2)
    )
    assert ok.status_code == 200 and len(ok.json()["photos"]) == 6


async def test_update_permissions_and_semantics(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    owner = await sign_in(env)
    outsider = await sign_in(env)
    shop = await create_shop(env, owner, description="Old")
    url = f"/v1/businesses/{shop['id']}"
    r = await env.client.patch(
        url,
        json={
            "description": "New story",
            "name": "  Renamed Shop  ",
            "contact_phone": "0722 111 222",
        },
        headers=auth(owner),
    )
    assert r.status_code == 200
    assert (r.json()["description"], r.json()["name"], r.json()["contact_phone"]) == (
        "New story",
        "Renamed Shop",
        "+250722111222",
    )
    r = await env.client.patch(
        url, json={"location": None, "description": None}, headers=auth(owner)
    )
    assert r.json()["location"] is None and r.json()["description"] is None  # explicit null clears
    r = await env.client.patch(url, json={"name": "Only name"}, headers=auth(owner))
    assert r.json()["address_hint"] == shop["address_hint"]  # absent fields are untouched
    assert (
        await env.client.patch(url, json={"slug": "new-address"}, headers=auth(owner))
    ).status_code == 422  # immutable
    assert (
        await env.client.patch(url, json={"verification_tier": "trusted"}, headers=auth(owner))
    ).status_code == 422
    assert (
        await env.client.patch(url, json={"contact_phone": "123"}, headers=auth(owner))
    ).status_code == 422
    # tenancy: a stranger learns nothing, not even that the shop exists
    for method, path, kw in [
        ("GET", url, {}),
        ("PATCH", url, {"json": {"name": "Hacked"}}),
        ("PUT", url + "/hours", {"json": {"hours": []}}),
        ("GET", url + "/members", {}),
        ("GET", url + "/entitlements", {}),
    ]:
        r = await env.client.request(method, path, headers=auth(outsider), **kw)
        assert r.status_code == 404 and r.json()["code"] == "business.not_found", (method, path)
    assert (await env.client.get(url)).status_code == 401


async def test_hours_validation(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    shop = await create_shop(env, t)
    url = f"/v1/businesses/{shop['id']}/hours"
    ok = [
        {"weekday": 0, "opens": "08:00", "closes": "12:30"},
        {"weekday": 0, "opens": "14:00", "closes": "18:00"},
    ]  # lunch break
    assert (await env.client.put(url, json={"hours": ok}, headers=auth(t))).status_code == 204
    got = (await env.client.get(f"/v1/businesses/{shop['id']}", headers=auth(t))).json()["hours"]
    assert got == [
        {"weekday": 0, "opens": "08:00", "closes": "12:30"},
        {"weekday": 0, "opens": "14:00", "closes": "18:00"},
    ]
    overlap = [
        {"weekday": 1, "opens": "08:00", "closes": "13:00"},
        {"weekday": 1, "opens": "12:00", "closes": "18:00"},
    ]
    r = await env.client.put(url, json={"hours": overlap}, headers=auth(t))
    assert r.status_code == 422 and r.json()["errors"] == [
        {"field": "hours", "code": "hours.overlap"}
    ]
    assert (
        await env.client.put(
            url,
            json={"hours": [{"weekday": 7, "opens": "08:00", "closes": "09:00"}]},
            headers=auth(t),
        )
    ).status_code == 422
    assert (
        await env.client.put(
            url,
            json={"hours": [{"weekday": 0, "opens": "18:00", "closes": "08:00"}]},
            headers=auth(t),
        )
    ).status_code == 422
    assert (
        await env.client.put(url, json={"hours": []}, headers=auth(t))
    ).status_code == 204  # closed all week is legal


async def test_public_page_rules(make_env, admin_engine: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    shop = await create_shop(env, t)
    assert (await env.client.get("/v1/public/businesses/does-not-exist")).status_code == 404
    fr = (
        await env.client.get(f"/v1/public/businesses/{shop['slug']}", params={"lang": "fr"})
    ).json()
    en = (
        await env.client.get(f"/v1/public/businesses/{shop['slug']}", params={"lang": "en"})
    ).json()
    rw = (
        await env.client.get(f"/v1/public/businesses/{shop['slug']}", params={"lang": "rw"})
    ).json()
    assert (
        fr["categories"][0]["name"] == "T\u00e9l\u00e9phones et tablettes"
        and en["categories"][0]["name"] == "Phones & tablets"
    )
    assert (
        rw["categories"][0]["name"] == "Telefoni" and fr["area"]["parent_name"] == "Ville de Kigali"
    )
    async with admin_engine.begin() as conn:
        await conn.execute(
            text("UPDATE businesses SET status = 'suspended' WHERE id = :i"), {"i": shop["id"]}
        )
    assert (
        await env.client.get(f"/v1/public/businesses/{shop['slug']}")
    ).status_code == 404  # gone for the public…
    assert (await env.client.get(f"/v1/businesses/{shop['id']}", headers=auth(t))).json()[
        "status"
    ] == "suspended"  # …visible to its team
    assert (
        await env.client.get("/v1/businesses/slug-check", params={"slug": shop["slug"]})
    ).json()["available"] is False


async def test_lookups_are_public(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    d = (await env.client.get("/v1/admin-areas", params={"level": "district"})).json()
    assert len(d) == 30 and {"Gasabo", "Kicukiro", "Nyarugenge"} <= {a["name"] for a in d}
    p = (await env.client.get("/v1/admin-areas", params={"level": "province", "lang": "en"})).json()
    assert sorted(a["name"] for a in p) == [
        "City of Kigali",
        "Eastern Province",
        "Northern Province",
        "Southern Province",
        "Western Province",
    ]
    kigali = next(a for a in p if a["name"] == "City of Kigali")
    kids = (await env.client.get("/v1/admin-areas", params={"parent_id": kigali["id"]})).json()
    assert sorted(a["name"] for a in kids) == ["Gasabo", "Kicukiro", "Nyarugenge"]
    tree = (await env.client.get("/v1/categories", params={"lang": "fr"})).json()
    assert len(tree) == 6 and all(n["children"] for n in tree)
    assert (
        tree[0]["name"] == "T\u00e9l\u00e9phones et tablettes"
        and tree[0]["children"][0]["name"] == "Smartphones"
    )
