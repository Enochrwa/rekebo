"""Sprint 7: register a device, finish a repair, scan the QR, share, transfer. And the rules that
keep the history honest and private."""

from datetime import timedelta
from uuid import uuid4

import pytest
from app.core import clock
from app.db.session import get_sessionmaker
from app.workers import sweeps
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.conftest import auth, create_shop, lookups, make_image, sign_in
from tests.s3 import category_id, staff_sign_in
from tests.tickets.test_journey import add_photo, advance, approved_ticket

pytestmark = pytest.mark.db


def imei() -> str:
    body = "35" + str(uuid4().int)[:12]
    total = 0
    for position, digit in enumerate(reversed(body), start=1):
        d = int(digit) * (2 if position % 2 else 1)
        total += d - 9 if d > 9 else d
    return body + str((10 - total % 10) % 10)


async def register(env, tokens, *, slug="smartphones", **over):  # type: ignore[no-untyped-def]
    body = {"category_id": await category_id(env, slug), "brand": "Tecno", "model_name": "Spark 10"}
    body.update(over)
    r = await env.client.post("/v1/me/devices", json=body, headers=auth(tokens))
    assert r.status_code == 201, r.text
    return r.json()


async def upload_receipt(env, tokens):  # type: ignore[no-untyped-def]
    data = make_image((600, 900), gps=True)
    r = await env.client.post(
        "/v1/me/devices/receipts",
        json={"content_type": "image/jpeg", "size_bytes": len(data)},
        headers=auth(tokens),
    )
    assert r.status_code == 201, r.text
    target = r.json()["upload"]
    assert (
        await env.client.put(target["url"], content=data, headers=target["headers"])
    ).status_code == 200
    done = await env.client.post(
        f"/v1/me/devices/receipts/{r.json()['id']}/complete", headers=auth(tokens)
    )
    assert done.status_code == 200, done.text
    return r.json()["id"]


async def test_register_keeps_identifiers_secret_and_answers_reported(
    make_env, admin_engine
) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    owner = await sign_in(env)
    number = imei()
    receipt = await upload_receipt(env, owner)
    made = await register(
        env,
        owner,
        imei=number,
        serial="ab-12 cd34",
        receipt_media_id=receipt,
        price_amount=150000,
        health={"battery_state": "drains_fast", "storage_total_gb": 64, "storage_free_gb": 10},
    )
    assert made["imei_last4"] == number[-4:] and made["serial_last4"] == "CD34"
    assert made["receipt"]["url"] and made["chain"] == {
        "verified": True,
        "events": 2,
        "problem": None,
    }
    assert [e["type"] for e in made["events"]] == ["assessed", "registered"]
    assert {e["truth_label"] for e in made["events"]} == {"reported"}

    # nothing stores or returns the number itself
    async with admin_engine.connect() as conn:
        row = (
            await conn.execute(
                text("SELECT imei_enc, imei_blind_idx FROM devices WHERE id = :d"),
                {"d": made["id"]},
            )
        ).one()
        stored = (
            await conn.execute(
                text("SELECT payload::text FROM passport_events WHERE subject_id = :d"),
                {"d": made["id"]},
            )
        ).scalars()
        assert number.encode() not in bytes(row[0]) and len(row[1]) == 32
        assert not any(number in p or "150000" in p for p in stored)

    # the same phone cannot be registered twice; a bad check digit is refused
    other = await sign_in(env)
    dup = await env.client.post(
        "/v1/me/devices",
        json={"category_id": made["category_id"], "imei": number},
        headers=auth(other),
    )
    assert dup.status_code == 409 and dup.json()["code"] == "device.identifier_in_use"
    bad = await env.client.post(
        "/v1/me/devices",
        json={"category_id": made["category_id"], "imei": "356938035643808"},
        headers=auth(owner),
    )
    assert bad.json()["code"] == "device.imei_invalid"

    # an identifier is added once and never replaced
    changed = await env.client.patch(
        f"/v1/me/devices/{made['id']}", json={"imei": imei()}, headers=auth(owner)
    )
    assert changed.status_code == 409 and changed.json()["code"] == "device.identifier_fixed"

    # someone else sees nothing
    assert (
        await env.client.get(f"/v1/me/devices/{made['id']}", headers=auth(other))
    ).status_code == 404
    listed = await env.client.get("/v1/me/devices", headers=auth(other))
    assert listed.json()["items"] == []

    # the public page: no identifiers, price, receipt, notes or health answers
    note = await env.client.post(
        f"/v1/me/devices/{made['id']}/notes", json={"body": "My private note"}, headers=auth(owner)
    )
    assert note.status_code == 201
    public = await env.client.get(f"/v1/public/p/{made['public_code'].lower()}")
    assert public.status_code == 200, public.text
    for secret in (number[-4:] + '"', "150000", "private note", "drains_fast", "receipt_"):
        assert secret not in public.text, secret
    assert [e["type"] for e in public.json()["events"]] == ["registered"]

    # the owner can hide the history from the QR page
    await env.client.patch(
        f"/v1/me/devices/{made['id']}", json={"public_history": False}, headers=auth(owner)
    )
    hidden = (await env.client.get(f"/v1/public/p/{made['public_code']}")).json()
    assert hidden["history_hidden"] is True and hidden["events"] == []


async def test_history_cannot_be_rewritten_and_tampering_is_found(
    make_env, admin_engine, app_engine
) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    owner = await sign_in(env)
    made = await register(env, owner)
    for engine in (admin_engine, app_engine):
        for statement in (
            "UPDATE passport_events SET truth_label = 'measured'",
            "DELETE FROM passport_events",
            "TRUNCATE passport_events",
        ):
            with pytest.raises(DBAPIError):
                async with engine.begin() as conn:
                    await conn.execute(text(statement))

    staff = await staff_sign_in(env, admin_engine, "admin")
    clean = await env.client.post("/v1/admin/passport/integrity", headers=auth(staff))
    assert clean.status_code == 200 and made["id"] not in str(clean.json()["failed"])

    # even a database owner who bypasses the guard is detected by the chain
    from sqlalchemy.ext.asyncio import create_async_engine

    from tests.conftest import TEST_MIGRATOR_URL

    migrator = create_async_engine(TEST_MIGRATOR_URL)
    async with migrator.begin() as conn:
        await conn.execute(
            text("ALTER TABLE passport_events DISABLE TRIGGER passport_events_immutable")
        )
        await conn.execute(text("SELECT set_config('app.platform_roles', 'system', true)"))
        await conn.execute(
            text("UPDATE passport_events SET payload = '{}'::jsonb WHERE subject_id = :d"),
            {"d": made["id"]},
        )
        await conn.execute(
            text("ALTER TABLE passport_events ENABLE TRIGGER passport_events_immutable")
        )
    shown = (await env.client.get(f"/v1/public/p/{made['public_code']}")).json()
    assert shown["chain"] == {"verified": False, "events": 1, "problem": "hash"}
    found = (await env.client.post("/v1/admin/passport/integrity", headers=auth(staff))).json()
    assert {"device_id": made["id"], "problem": "hash"} in found["failed"], found
    await migrator.dispose()

    ordinary = await env.client.get("/v1/admin/passport/integrity", headers=auth(owner))
    assert ordinary.status_code == 403


async def _finish(env, tokens, shop, guest_h, worker, ticket_id):  # type: ignore[no-untyped-def]
    await advance(env, tokens, shop, ticket_id, "received", "diagnosed", "repaired", "tested")
    await add_photo(env, tokens, shop, ticket_id)
    await advance(env, tokens, shop, ticket_id, "ready")
    done = await env.client.post(f"/v1/me/tickets/{ticket_id}/confirm-collection", headers=guest_h)
    assert done.status_code == 200, done.text
    await worker.drain()


async def test_collected_repair_reaches_the_passport_and_follows_the_account(
    make_env, admin_engine
) -> None:  # type: ignore[no-untyped-def]
    """Sprint 7 exit: the warranty card leads to a redacted, verifiable history."""
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    tokens, shop, guest_h, phone, worker, ticket = await approved_ticket(env)
    before = await env.client.get(f"/v1/public/warranty/{ticket['public_code']}")
    assert before.status_code == 404
    await _finish(env, tokens, shop, guest_h, worker, ticket["id"])

    card = (await env.client.get(f"/v1/public/warranty/{ticket['public_code']}")).json()
    code = card["passport_code"]
    assert code
    page = await env.client.get(f"/v1/public/p/{code}")
    body = page.json()
    assert body["chain"]["verified"] is True
    (event,) = body["events"]
    assert event["type"] == "repaired" and event["shop"]["name"] == shop["name"]
    # an unchecked shop's work is shown, but never as inspected
    assert event["truth_label"] == "reported" and event["shop"]["verified"] is False
    assert event["details"]["evidence_photos"] == 1 and event["details"]["customer_confirmed"]
    assert phone not in page.text and "total_amount" not in page.text

    keys = (await env.client.get("/v1/public/passport-keys")).json()["keys"]
    import base64

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    Ed25519PublicKey.from_public_bytes(base64.b64decode(keys[event["key_id"]])).verify(
        bytes.fromhex(event["signature"]), bytes.fromhex(event["hash"])
    )

    # replaying the sweep or the outbox writes nothing twice
    await sweeps.sweep(get_sessionmaker())
    again = (await env.client.get(f"/v1/public/p/{code}")).json()
    assert again["chain"]["events"] == 1

    # signing in with the same phone brings the device into the account
    clock.advance(timedelta(seconds=31))
    me = await sign_in(env, phone)
    mine = (await env.client.get("/v1/me/devices", headers=auth(me))).json()["items"]
    assert [d["public_code"] for d in mine] == [code] and mine[0]["provisional"] is True

    # "that was my other phone": the repair moves, both chains stay valid, history is not edited
    real = await register(env, me, imei=imei())
    wrong_kind = await register(env, me, slug="laptops")
    mismatch = await env.client.put(
        f"/v1/me/requests/{ticket['request_id']}/device",
        json={"device_id": wrong_kind["id"]},
        headers=auth(me),
    )
    assert mismatch.status_code == 422 and mismatch.json()["code"] == "device.category_mismatch"
    moved = await env.client.put(
        f"/v1/me/requests/{ticket['request_id']}/device",
        json={"device_id": real["id"]},
        headers=auth(me),
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["device"]["id"] == real["id"] and moved.json()["recorded"] is True
    detail = (await env.client.get(f"/v1/me/devices/{real['id']}", headers=auth(me))).json()
    assert [e["type"] for e in detail["events"]] == ["repaired", "registered"]
    assert detail["chain"]["verified"] is True
    assert (await env.client.get(f"/v1/public/p/{code}")).status_code == 404
    card = (await env.client.get(f"/v1/public/warranty/{ticket['public_code']}")).json()
    assert card["passport_code"] == real["public_code"]

    # the shop that did the job sees the Passport and can add to it; a stranger shop cannot
    of_ticket = await env.client.get(
        f"/v1/businesses/{shop['id']}/tickets/{ticket['id']}/device", headers=auth(tokens)
    )
    assert of_ticket.json()["device_id"] == real["id"]
    base = f"/v1/businesses/{shop['id']}/devices/{real['id']}"
    seen = await env.client.get(base, headers=auth(tokens))
    assert seen.status_code == 200 and seen.json()["can_record"] is True
    added = await env.client.post(
        f"{base}/events",
        json={"type": "part_replaced", "component": "battery", "part_grade": "oem"},
        headers=auth(tokens),
    )
    assert added.status_code == 201, added.text
    newest = added.json()["events"][0]
    assert newest["type"] == "part_replaced" and newest["own"] is True
    fixed = await env.client.post(
        f"{base}/events/{newest['id']}/correction",
        json={"reason": "entered_by_mistake"},
        headers=auth(tokens),
    )
    assert fixed.status_code == 201
    assert next(e for e in fixed.json()["events"] if e["id"] == newest["id"])["corrected"] is True
    twice = await env.client.post(
        f"{base}/events/{newest['id']}/correction",
        json={"reason": "entered_by_mistake"},
        headers=auth(tokens),
    )
    assert twice.status_code == 409

    stranger = await sign_in(env)
    other = await create_shop(env, stranger)
    denied = await env.client.get(
        f"/v1/businesses/{other['id']}/devices/{real['id']}", headers=auth(stranger)
    )
    assert denied.status_code == 404


async def test_share_links_and_shop_grants_expire_and_revoke(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    owner = await sign_in(env)
    number = imei()
    made = await register(env, owner, imei=number, health={"battery_health_pct": 77})
    base = f"/v1/me/devices/{made['id']}/share-grants"

    link = await env.client.post(base, json={"scope": ["identity"], "days": 2}, headers=auth(owner))
    assert link.status_code == 201, link.text
    token = link.json()["url"].rsplit("/", 1)[1]
    seen = await env.client.get(f"/v1/public/shared/{token}")
    assert seen.json()["imei_last4"] == number[-4:] and seen.json()["events"] == []
    assert number not in seen.text
    listed = (await env.client.get(base, headers=auth(owner))).json()
    assert token not in str(listed) and listed[0]["last_viewed_at"]

    shop_owner = await sign_in(env)
    shop = await create_shop(env, shop_owner)
    granted = await env.client.post(
        base,
        json={"scope": ["health", "history"], "days": 7, "business_slug": shop["slug"]},
        headers=auth(owner),
    )
    assert granted.status_code == 201 and granted.json()["url"] is None
    shared = await env.client.get(
        f"/v1/businesses/{shop['id']}/shared-devices", headers=auth(shop_owner)
    )
    assert shared.json()[0]["device"]["id"] == made["id"]
    assert shared.json()[0]["device"]["imei_last4"] is None
    view = await env.client.get(
        f"/v1/businesses/{shop['id']}/devices/{made['id']}", headers=auth(shop_owner)
    )
    assert view.status_code == 200 and view.json()["can_record"] is True

    revoked = await env.client.delete(f"{base}/{granted.json()['id']}", headers=auth(owner))
    assert revoked.status_code == 204
    gone = await env.client.get(
        f"/v1/businesses/{shop['id']}/devices/{made['id']}", headers=auth(shop_owner)
    )
    assert gone.status_code == 404
    clock.advance(timedelta(days=3))
    assert (await env.client.get(f"/v1/public/shared/{token}")).status_code == 404

    too_long = await env.client.post(
        base, json={"scope": ["history"], "days": 200}, headers=auth(owner)
    )
    assert too_long.status_code == 401  # three days later the access token has expired


async def test_transfer_moves_history_and_nothing_personal(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    seller, buyer = await sign_in(env), await sign_in(env)
    receipt = await upload_receipt(env, seller)
    made = await register(
        env,
        seller,
        imei=imei(),
        nickname="Mum's phone",
        price_amount=90000,
        receipt_media_id=receipt,
    )
    await env.client.post(
        f"/v1/me/devices/{made['id']}/notes", json={"body": "secret"}, headers=auth(seller)
    )
    await env.client.post(
        f"/v1/me/devices/{made['id']}/share-grants",
        json={"scope": ["history"]},
        headers=auth(seller),
    )
    started = await env.client.post(f"/v1/me/devices/{made['id']}/transfer", headers=auth(seller))
    assert started.status_code == 201, started.text
    code = started.json()["code"]

    own = await env.client.post(
        "/v1/me/devices/transfers/accept", json={"code": code}, headers=auth(seller)
    )
    assert own.status_code == 409
    accepted = await env.client.post(
        "/v1/me/devices/transfers/accept", json={"code": code.lower()}, headers=auth(buyer)
    )
    assert accepted.status_code == 200, accepted.text
    body = accepted.json()
    assert body["nickname"] is None and body["price_amount"] is None and body["receipt"] is None
    assert body["notes"] == [] and body["chain"]["verified"]
    assert [e["type"] for e in body["events"]] == ["transferred", "registered"]
    assert (
        await env.client.get(f"/v1/me/devices/{made['id']}", headers=auth(seller))
    ).status_code == 404
    shares = await env.client.get(f"/v1/me/devices/{made['id']}/share-grants", headers=auth(buyer))
    assert shares.json() == []
    reuse = await env.client.post(
        "/v1/me/devices/transfers/accept", json={"code": code}, headers=auth(await sign_in(env))
    )
    assert reuse.status_code == 404


async def test_disposal_frees_the_imei_and_registration_is_idempotent(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(device_register_daily_limit=3)
    owner = await sign_in(env)
    number = imei()
    body = {"category_id": await category_id(env, "smartphones"), "imei": number}
    headers = {**auth(owner), "Idempotency-Key": f"reg-{uuid4()}"}
    first = await env.client.post("/v1/me/devices", json=body, headers=headers)
    second = await env.client.post("/v1/me/devices", json=body, headers=headers)
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    gone = await env.client.post(
        f"/v1/me/devices/{first.json()['id']}/dispose",
        json={"reason": "recycled"},
        headers=auth(owner),
    )
    assert gone.json()["status"] == "disposed"
    frozen = await env.client.post(
        f"/v1/me/devices/{first.json()['id']}/health", json={"powers_on": True}, headers=auth(owner)
    )
    assert frozen.status_code == 409
    again = await env.client.post("/v1/me/devices", json=body, headers=auth(owner))
    assert again.status_code == 201, again.text
    await register(env, owner)
    limited = await env.client.post(
        "/v1/me/devices", json=body | {"imei": imei()}, headers=auth(owner)
    )
    assert limited.status_code == 429

    models = await env.client.get("/v1/device-models", params={"q": "galaxy a15"})
    assert [m["brand"] for m in models.json()] == ["Samsung"]
    _ = await lookups(env)
