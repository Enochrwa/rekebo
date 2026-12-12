import json

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import auth, create_shop, sign_in, upload

pytestmark = pytest.mark.db


async def _leaf_category(env):  # type: ignore[no-untyped-def]
    cats = (await env.client.get("/v1/categories", params={"lang": "en"})).json()

    def leaves(nodes):  # type: ignore[no-untyped-def]
        for n in nodes:
            if n["children"]:
                yield from leaves(n["children"])
            else:
                yield n

    return next(iter(leaves(cats)))


async def _setup(make_env):  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    shop = await create_shop(env, t)
    return env, t, shop, await _leaf_category(env)


def _url(shop: dict, suffix: str = "") -> str:  # type: ignore[type-arg]
    return f"/v1/businesses/{shop['id']}/items{suffix}"


async def test_create_edit_confirm_archive(make_env) -> None:  # type: ignore[no-untyped-def]
    env, t, shop, cat = await _setup(make_env)
    photo = await upload(env, t, purpose="shop_photo")
    r = await env.client.post(
        _url(shop),
        json={
            "type": "service",
            "category_id": cat["id"],
            "title": "  Screen   replacement ",
            "price_min": 15000,
            "price_max": 40000,
            "photo_media_ids": [photo["id"]],
        },
        headers=auth(t),
    )
    assert r.status_code == 201, r.text
    item = r.json()
    assert item["title"] == "Screen replacement"
    assert item["freshness"] == "fresh"
    assert item["lang"] == shop["lang"]
    assert len(item["photos"]) == 1

    p = await env.client.patch(
        _url(shop, f"/{item['id']}"), json={"price_max": 10000}, headers=auth(t)
    )
    assert p.status_code == 422  # max below min
    p = await env.client.patch(
        _url(shop, f"/{item['id']}"),
        json={"price_max": 50000, "title": "Screen fix"},
        headers=auth(t),
    )
    assert p.status_code == 200 and p.json()["price_max"] == 50000

    c = await env.client.post(_url(shop, f"/{item['id']}/confirm"), headers=auth(t))
    assert c.status_code == 200

    pub = await env.client.get(f"/v1/public/businesses/{shop['slug']}/items")
    assert [i["title"] for i in pub.json()["items"]] == ["Screen fix"]
    assert "stock" not in pub.json()["items"][0]

    d = await env.client.delete(_url(shop, f"/{item['id']}"), headers=auth(t))
    assert d.status_code == 204
    pub = await env.client.get(f"/v1/public/businesses/{shop['slug']}/items")
    assert pub.json()["items"] == []
    mine = await env.client.get(_url(shop, f"/{item['id']}"), headers=auth(t))
    assert mine.json()["status"] == "archived"
    again = await env.client.patch(
        _url(shop, f"/{item['id']}"), json={"title": "Nope"}, headers=auth(t)
    )
    assert again.status_code == 409


async def test_service_rules_and_stock(make_env) -> None:  # type: ignore[no-untyped-def]
    env, t, shop, cat = await _setup(make_env)
    bad = await env.client.post(
        _url(shop),
        json={"type": "service", "category_id": cat["id"], "title": "Fix", "stock": 3},
        headers=auth(t),
    )
    assert bad.status_code == 422
    ok = await env.client.post(
        _url(shop),
        json={
            "type": "part",
            "category_id": cat["id"],
            "title": "iPhone 11 battery",
            "grade": "new",
            "stock": 0,
        },
        headers=auth(t),
    )
    assert ok.status_code == 201
    pub = await env.client.get(f"/v1/public/businesses/{shop['slug']}/items")
    assert pub.json()["items"][0]["in_stock"] is False
    s = await env.client.put(
        _url(shop, f"/{ok.json()['id']}/stock"), json={"stock": 4}, headers=auth(t)
    )
    assert s.json()["stock"] == 4


async def test_plan_limit_and_pagination(make_env, admin_engine: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    env, t, shop, cat = await _setup(make_env)
    where = (
        "WHERE capability = 'catalog.items_max' "
        "AND plan_id = (SELECT plan_id FROM businesses WHERE id = :b)"
    )
    async with admin_engine.begin() as conn:  # the plan row is shared: put it back afterwards
        old = (
            await conn.execute(
                text(f"SELECT value FROM plan_capabilities {where}"), {"b": shop["id"]}
            )
        ).scalar_one()
        await conn.execute(
            text(f"UPDATE plan_capabilities SET value = to_jsonb(3) {where}"), {"b": shop["id"]}
        )
    try:
        await _fill_and_page(env, t, shop, cat)
    finally:
        async with admin_engine.begin() as conn:
            await conn.execute(
                text(f"UPDATE plan_capabilities SET value = CAST(:v AS jsonb) {where}"),
                {"b": shop["id"], "v": json.dumps(old)},
            )


async def _fill_and_page(env, t, shop, cat) -> None:  # type: ignore[no-untyped-def]
    for n in range(3):
        r = await env.client.post(
            _url(shop),
            json={"type": "service", "category_id": cat["id"], "title": f"Service {n}"},
            headers=auth(t),
        )
        assert r.status_code == 201, r.text
    over = await env.client.post(
        _url(shop),
        json={"type": "service", "category_id": cat["id"], "title": "One too many"},
        headers=auth(t),
    )
    assert over.status_code in (402, 403, 409), over.text
    page1 = (await env.client.get(_url(shop), params={"limit": 2}, headers=auth(t))).json()
    assert len(page1["items"]) == 2 and page1["next_cursor"]
    page2 = (
        await env.client.get(
            _url(shop), params={"limit": 2, "cursor": page1["next_cursor"]}, headers=auth(t)
        )
    ).json()
    assert len(page2["items"]) == 1 and page2["next_cursor"] is None


async def test_template_listing(make_env) -> None:  # type: ignore[no-untyped-def]
    env, t, shop, _ = await _setup(make_env)
    tpls = (await env.client.get("/v1/catalog/templates", params={"lang": "en"})).json()
    assert len(tpls) >= 10
    tpl = next(x for x in tpls if any(f["required"] for f in x["fields"]))
    missing = await env.client.post(
        _url(shop, "/from-template"), json={"template_id": tpl["id"]}, headers=auth(t)
    )
    assert missing.status_code == 422
    answers = {}
    for f in tpl["fields"]:
        if f["required"]:
            answers[f["key"]] = f["options"][0] if f["kind"] == "select" else "Samsung A12"
    r = await env.client.post(
        _url(shop, "/from-template"),
        json={"template_id": tpl["id"], "answers": answers, "price_min": 5000},
        headers=auth(t),
    )
    assert r.status_code == 201, r.text
    assert "{" not in r.json()["title"] and r.json()["template_id"] == tpl["id"]


async def test_only_members_and_owner_role(make_env) -> None:  # type: ignore[no-untyped-def]
    env, _t, shop, cat = await _setup(make_env)
    stranger = await sign_in(env)
    r = await env.client.get(_url(shop), headers=auth(stranger))
    assert r.status_code == 404
    r = await env.client.post(
        _url(shop),
        json={"type": "service", "category_id": cat["id"], "title": "Sneaky"},
        headers=auth(stranger),
    )
    assert r.status_code == 404
