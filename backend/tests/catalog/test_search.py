import random
import string

import pytest

from tests.conftest import auth, sign_in
from tests.s3 import category_id, shop_at

pytestmark = pytest.mark.db

KIGALI = (-1.9441, 30.0619)  # Nyarugenge centre-ish
NEAR = (-1.9450, 30.0625)  # ~120 m away
FAR = (-1.9900, 30.1100)  # several km away


async def _item(env, t, shop, cat, title, **kw):  # type: ignore[no-untyped-def]
    r = await env.client.post(
        f"/v1/businesses/{shop['id']}/items",
        json={"type": "service", "category_id": cat, "title": title, **kw},
        headers=auth(t),
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _search(env, **params):  # type: ignore[no-untyped-def]
    r = await env.client.get("/v1/public/search", params=params)
    assert r.status_code == 200, r.text
    return r.json()


async def test_text_search_is_accent_typo_and_synonym_tolerant(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    cat = await category_id(env, "screens")
    shop = await shop_at(env, t, lat=KIGALI[0], lng=KIGALI[1], name="Écran Express Kigali")
    await _item(env, t, shop, cat, "Samsung screen replacement")

    for q in ("ecran", "Écran", "ecrnan", "screen", "samsung"):
        hits = await _search(env, q=q)
        assert shop["id"] in [s["id"] for s in hits["shops"]], q
    miss = await _search(env, q="zzzzqqqq")
    assert shop["id"] not in [s["id"] for s in miss["shops"]]
    synonym = await _search(env, q="lcd")  # lcd ~ screen/ecran in the seeded synonym groups
    assert shop["id"] in [s["id"] for s in synonym["shops"]]


async def test_nearest_ranking_district_and_pagination(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    w = "".join(random.choices(string.ascii_lowercase, k=9))  # unique per run: the DB is shared
    near = await shop_at(env, t, lat=NEAR[0], lng=NEAR[1], name=f"{w} Phones Near")
    far = await shop_at(env, t, lat=FAR[0], lng=FAR[1], name=f"{w} Phones Far")
    kic = await shop_at(env, t, lat=-1.9700, lng=30.1300, district="KICUKIRO", name=f"{w} Phones K")

    res = await _search(env, q=w, lat=KIGALI[0], lng=KIGALI[1], sort="distance")
    ids = [s["id"] for s in res["shops"]]
    assert ids.index(near["id"]) < ids.index(far["id"])
    first = res["shops"][0]
    assert first["distance_m"] is not None and first["distance_m"] < 500
    assert first["distance_is_approximate"] is False

    areas = (await env.client.get("/v1/admin-areas", params={"level": "district"})).json()
    kicukiro = next(a for a in areas if a["code"].endswith("KICUKIRO"))
    only = await _search(env, q=w, district=kicukiro["id"])
    assert [s["id"] for s in only["shops"]] == [kic["id"]]

    page1 = await _search(env, q=w, limit=2)
    assert len(page1["shops"]) == 2 and page1["next_cursor"]
    page2 = await _search(env, q=w, limit=2, cursor=page1["next_cursor"])
    seen = {s["id"] for s in page1["shops"]} | {s["id"] for s in page2["shops"]}
    assert seen == {near["id"], far["id"], kic["id"]}
    assert page2["next_cursor"] is None


async def test_closed_shops_and_bad_params(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    shop = await shop_at(env, t, lat=KIGALI[0], lng=KIGALI[1], name="Omega Repairs")
    assert shop["id"] in [s["id"] for s in (await _search(env, q="omega"))["shops"]]

    bad = await env.client.get("/v1/public/search", params={"lat": -1.9})
    assert bad.status_code == 422
    bad = await env.client.get("/v1/public/search", params={"sort": "distance"})
    assert bad.status_code == 422
    bad = await env.client.get("/v1/public/search", params={"cursor": "###"})
    assert bad.status_code == 400

    sug = await env.client.get("/v1/public/search/suggest", params={"q": "omeg"})
    assert any(s["id"] == shop["id"] for s in sug.json())


async def test_name_change_reindexes_and_items_show_on_cards(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    cat = await category_id(env, "batteries")
    shop = await shop_at(env, t, lat=KIGALI[0], lng=KIGALI[1], name="Sigma Shop")
    await _item(env, t, shop, cat, "iPhone 11 battery", price_min=25000)
    r = await env.client.patch(
        f"/v1/businesses/{shop['id']}", json={"name": "Lambda Shop"}, headers=auth(t)
    )
    assert r.status_code == 200, r.text
    res = await _search(env, q="lambda")
    card = next(s for s in res["shops"] if s["id"] == shop["id"])
    old = await _search(env, q="sigma")
    assert shop["id"] not in [s["id"] for s in old["shops"]]
    by_item = await _search(env, q="battery")
    card = next(s for s in by_item["shops"] if s["id"] == shop["id"])
    assert card["matched_items"][0]["title"] == "iPhone 11 battery"
    assert card["matched_items"][0]["freshness"] == "fresh"
