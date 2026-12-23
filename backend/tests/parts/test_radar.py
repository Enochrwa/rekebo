"""Sprint 14 end to end: a shop becomes a supplier, lists parts, keeps them confirmed, and
another shop's technician finds them."""

from datetime import timedelta
from uuid import uuid4

import pytest
from app.core import clock
from app.db.session import get_sessionmaker
from app.workers import sweeps
from sqlalchemy import text

from tests.conftest import auth, sign_in
from tests.s3 import category_id, shop_at, staff_sign_in
from tests.s4 import at_daytime

pytestmark = pytest.mark.db


def key() -> dict[str, str]:
    return {"Idempotency-Key": uuid4().hex}


async def _model(env, q: str) -> dict:  # type: ignore[type-arg, no-untyped-def]
    r = await env.client.get("/v1/device-models", params={"q": q})
    assert r.status_code == 200, r.text
    return r.json()[0]  # type: ignore[no-any-return]


async def _part(env, **over: object) -> dict:  # type: ignore[type-arg, no-untyped-def]
    return {
        "category_id": await category_id(env, "screens"),
        "title": "Display assembly",
        "part_grade": "oem",
        "price": 18000,
        "stock_qty": 4,
        "warranty_days": 30,
        **over,
    }


async def _shop(env, lat: float = -1.95, lng: float = 30.06):  # type: ignore[no-untyped-def]
    tokens = await sign_in(env)
    return tokens, await shop_at(env, tokens, lat=lat, lng=lng)


async def _apply(env, tokens, shop):  # type: ignore[no-untyped-def]
    r = await env.client.put(
        f"/v1/businesses/{shop['id']}/supplier",
        json={"about": "Phone screens and batteries in Nyarugenge", "delivers": True},
        headers=auth(tokens),
    )
    assert r.status_code == 200, r.text
    return r.json()


async def _queue_row(env, admin, shop):  # type: ignore[no-untyped-def]
    cursor = None
    while True:
        r = await env.client.get(
            "/v1/admin/suppliers",
            params={"limit": 50, **({"cursor": cursor} if cursor else {})},
            headers=auth(admin),
        )
        assert r.status_code == 200, r.text
        for row in r.json()["items"]:
            if row["business_id"] == shop["id"]:
                return row
        cursor = r.json()["next_cursor"]
        assert cursor, "application not in the queue"


async def _decide(env, admin, row, action, reason=None):  # type: ignore[no-untyped-def]
    return await env.client.post(
        f"/v1/admin/suppliers/{row['id']}/decision",
        json={"action": action, "reason": reason},
        headers=auth(admin),
    )


async def _approved_supplier(env, admin, **where):  # type: ignore[no-untyped-def]
    tokens, shop = await _shop(env, **where)
    await _apply(env, tokens, shop)
    r = await _decide(env, admin, await _queue_row(env, admin, shop), "approve")
    assert r.status_code == 200, r.text
    return tokens, shop


async def _search(env, tokens, shop, **params):  # type: ignore[no-untyped-def]
    return await env.client.get(
        f"/v1/businesses/{shop['id']}/parts-search",
        params={"lang": "en", **params},
        headers=auth(tokens),
    )


async def _mine(found: dict, shop: dict) -> list[dict]:  # type: ignore[type-arg]
    """Results from one supplier (the database is shared by the whole test run)."""
    return [p for p in found["items"] if p["supplier"]["business_id"] == shop["id"]]


async def test_onboarding_listing_and_search(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env(otp_ip_limit=100)
    admin = await staff_sign_in(env, admin_engine, "admin")
    supplier, sshop = await _shop(env)
    base = f"/v1/businesses/{sshop['id']}"
    tech, tshop = await _shop(env, lat=-1.9, lng=30.1)

    none = await env.client.get(f"{base}/supplier", headers=auth(supplier))
    assert none.json()["status"] == "none"
    early = await env.client.post(
        f"{base}/parts", json=await _part(env), headers={**auth(supplier), **key()}
    )
    assert early.json()["code"] == "supplier.not_registered"

    assert (await _apply(env, supplier, sshop))["status"] == "pending"
    model = await _model(env, "Galaxy A14")
    body = await _part(env, model_ids=[model["id"]], sku="A14-LCD")
    once = {**auth(supplier), **key()}
    made = await env.client.post(f"{base}/parts", json=body, headers=once)
    assert made.status_code == 201, made.text
    assert made.json()["freshness"] == "fresh"
    assert made.json()["models"][0]["name"] == "Samsung Galaxy A14"
    again = await env.client.post(f"{base}/parts", json=body, headers=once)
    assert again.json()["id"] == made.json()["id"]
    dupe = await env.client.post(f"{base}/parts", json=body, headers={**auth(supplier), **key()})
    assert dupe.json()["code"] == "parts.sku_taken"

    # A pending supplier is invisible.
    hidden = await _search(env, tech, tshop, model_id=model["id"])
    assert hidden.status_code == 200, hidden.text
    assert await _mine(hidden.json(), sshop) == []

    row = await _queue_row(env, admin, sshop)
    assert (await _decide(env, admin, row, "reject")).json()["code"] == "supplier.reason_required"
    ok = await _decide(env, admin, row, "approve")
    assert ok.json()["status"] == "approved", ok.text
    assert (await _decide(env, admin, row, "approve")).json()["code"] == "supplier.wrong_state"

    found = (await _search(env, tech, tshop, model_id=model["id"])).json()
    (hit,) = await _mine(found, sshop)
    assert hit["price"] == 18000 and hit["part_grade"] == "oem" and hit["reported"] == 0
    assert hit["supplier"]["contact_phone"] and hit["supplier"]["delivers"] is True
    assert 4000 < hit["supplier"]["distance_m"] < 9000
    assert "sku" not in hit
    by_text = (await _search(env, tech, tshop, q="galaxy a14", sort="price")).json()
    assert await _mine(by_text, sshop)
    wrong_grade = (await _search(env, tech, tshop, model_id=model["id"], grade="used")).json()
    assert await _mine(wrong_grade, sshop) == []
    # A supplier never sees their own listing in the radar.
    own = (await _search(env, supplier, sshop, model_id=model["id"])).json()
    assert await _mine(own, sshop) == []
    assert (await _search(env, tech, tshop)).json()["code"] == "parts.search_needs_target"

    # Strangers and cashiers-only routes: a non-member gets 404.
    stranger = await sign_in(env)
    assert (await _search(env, stranger, tshop, q="screen")).status_code == 404
    assert (await env.client.get(f"{base}/parts", headers=auth(stranger))).status_code == 404
    refused = await env.client.get("/v1/admin/suppliers", headers=auth(stranger))
    assert refused.status_code == 403


async def test_freshness_reports_confirm_and_reminders(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env(otp_ip_limit=100)
    admin = await staff_sign_in(env, admin_engine, "admin")
    supplier, sshop = await _approved_supplier(env, admin)
    tech, tshop = await _shop(env)
    base = f"/v1/businesses/{sshop['id']}"
    model = await _model(env, "Tecno Spark 10")
    made = await env.client.post(
        f"{base}/parts",
        json=await _part(env, model_ids=[model["id"]]),
        headers={**auth(supplier), **key()},
    )
    part_id = made.json()["id"]

    report = f"/v1/businesses/{tshop['id']}/parts-search/{part_id}/report"
    for _ in range(2):  # repeating a report changes nothing
        r = await env.client.post(report, json={"reason": "out_of_stock"}, headers=auth(tech))
        assert r.status_code == 204, r.text
    (hit,) = await _mine((await _search(env, tech, tshop, model_id=model["id"])).json(), sshop)
    assert hit["reported"] == 1
    listed = (await env.client.get(f"{base}/parts", headers=auth(supplier))).json()["items"]
    assert listed[0]["reports"] == ["out_of_stock"]
    bulk = await env.client.post(f"{base}/parts/confirm-all", headers=auth(supplier))
    assert bulk.json() == {"confirmed": 0}  # a reported part needs its own look

    fixed = await env.client.post(
        f"{base}/parts/{part_id}/confirm", json={"stock_qty": 0}, headers=auth(supplier)
    )
    assert fixed.json()["reports"] == [] and fixed.json()["stock_qty"] == 0, fixed.text
    gone = (await _search(env, tech, tshop, model_id=model["id"])).json()
    assert await _mine(gone, sshop) == []
    with_empty = await _search(env, tech, tshop, model_id=model["id"], in_stock=False)
    assert await _mine(with_empty.json(), sshop)

    clock.advance(timedelta(days=15))
    await sweeps.sweep(get_sessionmaker(), env.settings)
    await sweeps.sweep(get_sessionmaker(), env.settings)  # once a week, not once a sweep
    supplier = await sign_in(env, supplier["phone"])
    notes = (await env.client.get("/v1/me/notifications", headers=auth(supplier))).json()
    due = [n for n in notes["items"] if n["kind"] == "parts.confirm_due"]
    assert len(due) == 1 and due[0]["params"]["count"] == 1, notes
    assert any(n["kind"] == "parts.reported" for n in notes["items"])
    assert any(n["kind"] == "supplier.approved" for n in notes["items"])

    clock.advance(timedelta(days=80))  # 95 days unconfirmed: no longer shown to anyone
    tech = await sign_in(env, tech["phone"])
    old = await _search(env, tech, tshop, model_id=model["id"], in_stock=False)
    assert await _mine(old.json(), sshop) == []


async def test_import_demand_suspension_and_limits(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env(otp_ip_limit=100)
    admin = await staff_sign_in(env, admin_engine, "admin")
    supplier, sshop = await _approved_supplier(env, admin)
    tech, tshop = await _shop(env)
    base = f"/v1/businesses/{sshop['id']}"
    model = await _model(env, "Itel A70")

    # Nobody stocks it yet: the search is remembered as unmet demand, once per day.
    for _ in range(2):
        r = await _search(env, tech, tshop, model_id=model["id"])
        assert r.status_code == 200, r.text
    wanted = await env.client.get(f"{base}/parts-demand", headers=auth(supplier))
    assert wanted.status_code == 200, wanted.text
    (row,) = [d for d in wanted.json() if d["model"]["id"] == model["id"]]
    assert row["shops"] >= 1
    denied = await env.client.get(f"/v1/businesses/{tshop['id']}/parts-demand", headers=auth(tech))
    assert denied.json()["code"] == "supplier.not_approved"

    rows = [
        await _part(env, title="Battery A", sku="IT-1", model_ids=[model["id"]]),
        await _part(env, title="Battery B", sku="IT-2", model_ids=[model["id"]], price=9000),
    ]
    bad = await env.client.post(
        f"{base}/parts/import",
        json={"rows": [rows[0], {**rows[1], "sku": "it-1"}]},
        headers={**auth(supplier), **key()},
    )
    assert bad.json()["code"] == "parts.sku_taken" and bad.json()["row"] == 1, bad.text
    assert (await env.client.get(f"{base}/parts", headers=auth(supplier))).json()["items"] == []

    first = await env.client.post(
        f"{base}/parts/import", json={"rows": rows}, headers={**auth(supplier), **key()}
    )
    assert first.json() == {"created": 2, "updated": 0}, first.text
    second = await env.client.post(
        f"{base}/parts/import",
        json={"rows": [{**rows[0], "price": 17000}]},
        headers={**auth(supplier), **key()},
    )
    assert second.json() == {"created": 0, "updated": 1}, second.text

    page = (
        await env.client.get(f"{base}/parts", params={"limit": 1}, headers=auth(supplier))
    ).json()
    rest = (
        await env.client.get(
            f"{base}/parts",
            params={"limit": 1, "cursor": page["next_cursor"]},
            headers=auth(supplier),
        )
    ).json()
    assert page["items"][0]["id"] != rest["items"][0]["id"] and rest["next_cursor"] is None

    cheap = await _search(env, tech, tshop, model_id=model["id"], sort="price", limit=1)
    nxt = await _search(
        env, tech, tshop, model_id=model["id"], sort="price", limit=1,
        cursor=cheap.json()["next_cursor"],
    )  # fmt: skip
    assert cheap.json()["items"][0]["price"] <= nxt.json()["items"][0]["price"]

    part_id = page["items"][0]["id"]
    # Another shop cannot touch this list, even by guessing ids.
    thief = await env.client.delete(
        f"/v1/businesses/{tshop['id']}/parts/{part_id}", headers=auth(tech)
    )
    assert thief.json()["code"] == "supplier.not_registered"
    removed = await env.client.delete(f"{base}/parts/{part_id}", headers=auth(supplier))
    assert removed.status_code == 204

    row = next(
        s
        for s in (
            await env.client.get(
                "/v1/admin/suppliers",
                params={"status": "approved", "limit": 50},
                headers=auth(admin),
            )
        ).json()["items"]
        if s["business_id"] == sshop["id"]
    )
    stopped = await _decide(env, admin, row, "suspend", "policy")
    assert stopped.json()["status"] == "suspended", stopped.text
    after = (await _search(env, tech, tshop, model_id=model["id"])).json()
    assert await _mine(after, sshop) == []
    assert (await _apply(env, supplier, sshop))["status"] == "suspended"

    async with admin_engine.begin() as conn:  # the hourly ceiling on searches
        await conn.execute(
            text("UPDATE part_search_usage SET searches = 120 WHERE business_id = :b"),
            {"b": tshop["id"]},
        )
    limited = await _search(env, tech, tshop, model_id=model["id"])
    assert limited.status_code == 429, limited.text
