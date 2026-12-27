"""Sprint 19: graded used-device listings, from draft to a verified sale."""

import uuid
from datetime import timedelta

import pytest
from app.core import clock
from app.core.config import get_settings
from app.core.security import Hasher
from app.db.rls import system_context
from app.db.session import get_sessionmaker
from app.modules.privacy import service as privacy
from app.workers import marketplace as flows
from sqlalchemy import text

from tests.conftest import auth, make_image, sign_in, upload
from tests.s3 import category_id, shop_at, staff_sign_in
from tests.s4 import at_daytime

pytestmark = pytest.mark.db

GOOD = {
    "powers_on": True,
    "screen": "flawless",
    "body": "light_marks",
    "battery": "good",
    "functions": "all_work",
}


def key() -> dict[str, str]:
    return {"Idempotency-Key": uuid.uuid4().hex}


async def _shop(env):  # type: ignore[no-untyped-def]
    tokens = await sign_in(env)
    phones = await category_id(env, "smartphones")
    shop = await shop_at(env, tokens, lat=-1.944, lng=30.062, category_ids=[phones])
    return tokens, shop


async def _photos(env, tokens, n=2):  # type: ignore[no-untyped-def]
    return [
        (await upload(env, tokens, purpose="listing_photo", data=make_image((900, 700), gps=True)))[
            "id"
        ]
        for _ in range(n)
    ]


async def _body(env, tokens, **over):  # type: ignore[no-untyped-def]
    body = {
        "category_id": await category_id(env, "smartphones"),
        "title": "Used phone, 64 GB",
        "price": 90000,
        "declared_grade": "b",
        "checks": GOOD,
        "warranty_days": 30,
        **over,
    }
    if "photo_ids" not in body:
        body["photo_ids"] = await _photos(env, tokens)
    return body


async def _create(env, tokens, shop, **over):  # type: ignore[no-untyped-def]
    return await env.client.post(
        f"/v1/businesses/{shop['id']}/listings?lang=en",
        json=await _body(env, tokens, **over),
        headers={**auth(tokens), **key()},
    )


async def _act(env, tokens, shop, listing_id, verb, **kwargs):  # type: ignore[no-untyped-def]
    return await env.client.post(
        f"/v1/businesses/{shop['id']}/listings/{listing_id}/{verb}",
        headers=auth(tokens),
        **kwargs,
    )


async def _published(env, tokens, shop, **over):  # type: ignore[no-untyped-def]
    made = await _create(env, tokens, shop, **over)
    assert made.status_code == 201, made.text
    out = await _act(env, tokens, shop, made.json()["id"], "publish")
    assert out.status_code == 200, out.text
    return out.json()


async def _public_ids(env, **params):  # type: ignore[no-untyped-def]
    r = await env.client.get("/v1/public/listings", params={"limit": 40, **params})
    assert r.status_code == 200, r.text
    return [i["id"] for i in r.json()["items"]]


async def test_grades_drafts_and_what_buyers_see(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=100)
    tokens, shop = await _shop(env)

    high = await _create(env, tokens, shop, declared_grade="a")
    assert high.status_code == 422 and high.json()["code"] == "listing.grade_too_high"
    assert high.json()["supported_grade"] == "b"
    bare = await _create(env, tokens, shop, declared_grade="d")
    assert bare.json()["code"] == "listing.defects_required"

    thin = (await _create(env, tokens, shop, photo_ids=[])).json()
    assert thin["status"] == "draft"
    assert thin["id"] not in await _public_ids(env)
    early = await _act(env, tokens, shop, thin["id"], "publish")
    assert early.json()["code"] == "listing.photos_required"

    listing = await _published(env, tokens, shop)
    assert listing["id"] in await _public_ids(env, grade=["b"], max_price=90000)
    assert listing["id"] not in await _public_ids(env, grade=["a"])
    assert listing["id"] not in await _public_ids(env, inspected_only=True)
    assert listing["id"] in await _public_ids(env, q="64 gb")
    assert listing["id"] not in await _public_ids(env, q="%")

    seen = (await env.client.get(f"/v1/public/listings/{listing['id']}?lang=en")).json()
    assert seen["declared"]["truth_label"] == "reported" and seen["inspected"] is None
    assert seen["shop"]["slug"] == shop["slug"] and len(seen["photos"]) == 2
    assert not {"status", "reports", "device_id"} & set(seen)


async def test_only_verified_shops_inspect_and_an_edit_voids_it(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=100)
    tokens, shop = await _shop(env)
    listing = await _published(env, tokens, shop)
    found = {**GOOD, "battery": "weak"}

    refused = await _act(env, tokens, shop, listing["id"], "inspection", json=found)
    assert refused.json()["code"] == "listing.verification_required"
    async with admin_engine.begin() as conn:
        await conn.execute(
            text("UPDATE businesses SET verification_tier = 'verified' WHERE id = :i"),
            {"i": shop["id"]},
        )
    done = await _act(env, tokens, shop, listing["id"], "inspection", json=found)
    assert done.status_code == 200, done.text
    assert done.json()["declared"]["grade"] == "b"
    assert done.json()["inspected"]["grade"] == "c"
    # The inspection decides the grade buyers filter on.
    assert listing["id"] in await _public_ids(env, grade=["c"])
    assert listing["id"] not in await _public_ids(env, grade=["b"])

    body = await _body(env, tokens, price=80000, photo_ids=[p["id"] for p in listing["photos"]])
    url = f"/v1/businesses/{shop['id']}/listings/{listing['id']}"
    cheaper = await env.client.put(url, json=body, headers=auth(tokens))
    assert cheaper.status_code == 200, cheaper.text
    assert cheaper.json()["inspected"] is not None
    body.update(declared_grade="c", checks={**GOOD, "body": "worn"})
    changed = await env.client.put(url, json=body, headers=auth(tokens))
    assert changed.json()["inspected"] is None, changed.text


async def test_other_shops_cannot_touch_a_listing(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=100)
    tokens, shop = await _shop(env)
    other, other_shop = await _shop(env)
    listing = await _published(env, tokens, shop)
    via_theirs = await _act(env, other, other_shop, listing["id"], "withdraw")
    assert via_theirs.status_code == 404
    direct = await _act(env, other, shop, listing["id"], "withdraw")
    assert direct.status_code == 404
    stolen_photo = await _create(
        env, other, other_shop, photo_ids=[p["id"] for p in listing["photos"]]
    )
    assert stolen_photo.json()["code"] == "media.invalid_reference"


async def test_listings_lapse_until_confirmed(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env(otp_ip_limit=100)
    tokens, shop = await _shop(env)
    listing = await _published(env, tokens, shop)
    clock.advance(timedelta(days=31))
    assert listing["id"] not in await _public_ids(env)
    async with get_sessionmaker()() as s, s.begin(), system_context(s):
        assert await flows.sweep(s, now=clock.utcnow()) >= 1
    tokens = await sign_in(env, tokens["phone"])
    mine = await env.client.get(f"/v1/businesses/{shop['id']}/listings", headers=auth(tokens))
    assert mine.json()["items"][0]["expired"] is True
    again = await _act(env, tokens, shop, listing["id"], "confirm")
    assert again.status_code == 200, again.text
    assert listing["id"] in await _public_ids(env)


async def test_three_reports_hide_a_listing_until_staff_decide(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=200)
    tokens, shop = await _shop(env)
    listing = await _published(env, tokens, shop)
    url = f"/v1/listings/{listing['id']}/reports"
    own = await env.client.post(url, json={"reason": "scam"}, headers=auth(tokens))
    assert own.json()["code"] == "listing.own"
    first = await sign_in(env)
    body = {"reason": "not_as_described"}
    assert (await env.client.post(url, json=body, headers=auth(first))).status_code == 204
    twice = await env.client.post(url, json=body, headers=auth(first))
    assert twice.json()["code"] == "listing.already_reported"
    for _ in range(2):
        buyer = await sign_in(env)
        assert (await env.client.post(url, json=body, headers=auth(buyer))).status_code == 204
    assert listing["id"] not in await _public_ids(env)

    staff = await staff_sign_in(env, admin_engine, "moderator")
    queue = await env.client.get("/v1/admin/listings?state=hidden", headers=auth(staff))
    assert listing["id"] in [i["id"] for i in queue.json()["items"]], queue.text
    ok = await env.client.post(f"/v1/admin/listings/{listing['id']}/restore", headers=auth(staff))
    assert ok.status_code == 204, ok.text
    assert listing["id"] in await _public_ids(env)
    assert (await env.client.get("/v1/admin/listings", headers=auth(first))).status_code == 403


async def test_passport_link_and_verified_sale(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=100)
    tokens, shop = await _shop(env)
    made = await env.client.post(
        "/v1/me/devices",
        json={"category_id": await category_id(env, "smartphones")},
        headers=auth(tokens),
    )
    assert made.status_code == 201, made.text
    device = made.json()

    listing = await _published(env, tokens, shop, device_id=device["id"])
    assert listing["passport_code"] == device["public_code"] and listing["held_by_me"]
    second = await _create(env, tokens, shop, device_id=device["id"])
    clash = await _act(env, tokens, shop, second.json()["id"], "publish")
    assert clash.json()["code"] == "listing.device_already_listed", clash.text

    staff = await staff_sign_in(env, admin_engine, "admin")
    start = (await env.client.get("/v1/admin/listings/numbers", headers=auth(staff))).json()

    sold = await _act(env, tokens, shop, listing["id"], "sold")
    assert sold.status_code == 200, sold.text
    code = sold.json()["handover_code"]
    assert code and sold.json()["listing"]["sale_verified"] is False
    assert listing["id"] not in await _public_ids(env)

    buyer = await sign_in(env)
    taken = await env.client.post(
        "/v1/me/devices/transfers/accept", json={"code": code}, headers=auth(buyer)
    )
    assert taken.status_code == 200, taken.text
    after = await env.client.get(
        f"/v1/businesses/{shop['id']}/listings/{listing['id']}", headers=auth(tokens)
    )
    assert after.json()["sale_verified"] is True
    again = await _act(env, tokens, shop, listing["id"], "handover-code")
    assert again.json()["code"] == "listing.sale_already_verified"
    end = (await env.client.get("/v1/admin/listings/numbers", headers=auth(staff))).json()
    assert end["verified_sales"] == start["verified_sales"] + 1 and end["target"] == 200


async def test_a_listing_disappears_when_the_device_moves_on(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=100)
    tokens, shop = await _shop(env)
    device = (
        await env.client.post(
            "/v1/me/devices",
            json={"category_id": await category_id(env, "smartphones")},
            headers=auth(tokens),
        )
    ).json()
    listing = await _published(env, tokens, shop, device_id=device["id"])
    code = (
        await env.client.post(f"/v1/me/devices/{device['id']}/transfer", headers=auth(tokens))
    ).json()["code"]
    blocked = await _act(env, tokens, shop, listing["id"], "confirm")
    assert blocked.json()["code"] == "listing.transfer_pending"
    buyer = await sign_in(env)
    await env.client.post(
        "/v1/me/devices/transfers/accept", json={"code": code}, headers=auth(buyer)
    )
    assert listing["id"] not in await _public_ids(env)
    assert (await env.client.get(f"/v1/public/listings/{listing['id']}")).status_code == 404
    moved = await _act(env, tokens, shop, listing["id"], "sold")
    assert moved.status_code == 409, moved.text


async def test_row_security_isolates_listings(make_env, admin_engine, app_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=100)
    tokens, shop = await _shop(env)
    _, other_shop = await _shop(env)
    listing = await _published(env, tokens, shop)

    async def visible(business_id: str, sql: str) -> int:
        async with app_engine.begin() as conn:
            await conn.execute(
                text("SELECT set_config('app.business_id', :b, true)"), {"b": business_id}
            )
            return (await conn.execute(text(sql), {"i": listing["id"]})).rowcount

    select = "SELECT id FROM device_listings WHERE id = :i"
    assert await visible(shop["id"], select) == 1
    assert await visible(other_shop["id"], select) == 0
    change = "UPDATE device_listings SET price = 1 WHERE id = :i"
    assert await visible(other_shop["id"], change) == 0
    assert await visible(other_shop["id"], "DELETE FROM device_listings WHERE id = :i") == 0


async def test_a_buyers_report_follows_their_privacy_rights(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=100)
    tokens, shop = await _shop(env)
    listing = await _published(env, tokens, shop)
    buyer = await sign_in(env)
    sent = await env.client.post(
        f"/v1/listings/{listing['id']}/reports", json={"reason": "scam"}, headers=auth(buyer)
    )
    assert sent.status_code == 204
    async with admin_engine.connect() as conn:
        reporter = (
            await conn.execute(
                text("SELECT reporter_user_id FROM listing_reports WHERE listing_id = :i"),
                {"i": listing["id"]},
            )
        ).scalar_one()
    async with get_sessionmaker()() as s, s.begin():
        data = await privacy.build_export(s, reporter, now=clock.utcnow())
    assert "scam" in str(data)
    async with get_sessionmaker()() as s, s.begin(), system_context(s):
        hasher = Hasher.from_settings(get_settings())
        await privacy.erase_rows(s, hasher, reporter, now=clock.utcnow())
    async with admin_engine.connect() as conn:
        left = await conn.execute(
            text("SELECT reporter_user_id FROM listing_reports WHERE listing_id = :i"),
            {"i": listing["id"]},
        )
        assert left.scalar_one() is None
