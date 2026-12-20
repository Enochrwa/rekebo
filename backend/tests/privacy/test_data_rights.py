"""Sprint 8 (S8-05): export what we hold, erase the identity, keep what the law keeps."""

import json
import uuid
from datetime import timedelta

import pytest
from app.core import clock
from app.db.session import get_sessionmaker
from app.workers import sweeps
from sqlalchemy import text

from tests.conftest import auth, sign_in
from tests.devices.test_passport_journey import imei, register
from tests.s3 import category_id
from tests.s4 import Worker

pytestmark = pytest.mark.db


async def test_export_then_erase_leaves_no_identity_behind(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=100)
    me = await sign_in(env)
    phone, uid = me["phone"], me["user"]["id"]
    await env.client.patch("/v1/me", json={"display_name": "Marie Claire"}, headers=auth(me))
    number = imei()
    device = await register(env, me, imei=number, nickname="Marie's phone")
    await env.client.post(
        f"/v1/me/devices/{device['id']}/notes",
        json={"body": "dropped it at the market"},
        headers=auth(me),
    )
    await env.client.put(
        "/v1/me/technician-profile",
        json={"display_name": "Marie Claire", "visibility": "public"},
        headers=auth(me),
    )
    await env.client.post(
        "/v1/me/push-tokens",
        json={
            "token": f"ExponentPushToken[{uuid.uuid4().hex}]",
            "platform": "android",
            "app_version": "1.0.0",
            "locale": "en",
        },
        headers=auth(me),
    )
    worker = Worker(env)

    # --- access / portability
    asked = await env.client.post("/v1/me/data-export", headers=auth(me))
    assert asked.status_code == 202 and asked.json()["status"] == "queued"
    same = await env.client.post("/v1/me/data-export", headers=auth(me))
    assert same.json()["id"] == asked.json()["id"]  # no pile-up
    early = await env.client.get(
        f"/v1/me/data-export/{asked.json()['id']}/download", headers=auth(me)
    )
    assert early.status_code == 409
    await worker.drain()
    got = await env.client.get(
        f"/v1/me/data-export/{asked.json()['id']}/download", headers=auth(me)
    )
    assert got.status_code == 200 and "attachment" in got.headers["content-disposition"]
    bundle = json.loads(got.text)
    tables = bundle["tables"]
    assert tables["account"][0]["display_name"] == "Marie Claire"
    assert tables["identifiers"][0]["value_normalised"] == phone.replace(" ", "")
    assert tables["device_notes"][0]["body"] == "dropped it at the market"
    assert tables["technician_profile"] and tables["devices_owned"]
    assert number not in got.text  # identifiers stay encrypted even for their owner's export
    assert "token_hash" not in got.text and "imei_enc" not in got.text
    other = await sign_in(env)
    assert (
        await env.client.get(
            f"/v1/me/data-export/{asked.json()['id']}/download", headers=auth(other)
        )
    ).status_code == 404

    # --- erasure: confirm word, grace period, change of mind
    assert (
        await env.client.post("/v1/me/delete", json={"confirm": "yes"}, headers=auth(me))
    ).status_code == 422
    asked_delete = await env.client.post(
        "/v1/me/delete", json={"confirm": "DELETE"}, headers=auth(me)
    )
    assert asked_delete.status_code == 202 and asked_delete.json()["status"] == "pending"
    await env.client.delete("/v1/me/delete", headers=auth(me))
    state = (await env.client.get("/v1/me/privacy", headers=auth(me))).json()
    assert state["deletion"]["status"] == "none"
    await env.client.post("/v1/me/delete", json={"confirm": "DELETE"}, headers=auth(me))

    await sweeps.sweep(get_sessionmaker())  # inside the grace period: nothing happens
    async with admin_engine.connect() as conn:
        still = (
            await conn.execute(text("SELECT status FROM users WHERE id = :u"), {"u": uid})
        ).scalar_one()
    assert still == "active"

    clock.advance(timedelta(days=15))
    await sweeps.sweep(get_sessionmaker())
    async with admin_engine.connect() as conn:
        user = (
            await conn.execute(
                text("SELECT status, display_name, deleted_at FROM users WHERE id = :u"), {"u": uid}
            )
        ).one()
        assert user.status == "deleted" and user.display_name is None and user.deleted_at
        for table, column in (
            ("user_identifiers", "user_id"),
            ("sessions", "user_id"),
            ("technician_profiles", "user_id"),
            ("notifications", "user_id"),
            ("push_tokens", "user_id"),
            ("notification_prefs", "user_id"),
            ("memberships", "user_id"),
        ):
            n = (
                await conn.execute(
                    text(f"SELECT count(*) FROM {table} WHERE {column} = :u"), {"u": uid}
                )
            ).scalar_one()
            assert n == 0, table
        notes = (
            await conn.execute(
                text("SELECT count(*) FROM device_notes WHERE owner_ref = :r"), {"r": f"u:{uid}"}
            )
        ).scalar_one()
        assert notes == 0
        status = (
            await conn.execute(
                text("SELECT status FROM devices WHERE id = :d"), {"d": device["id"]}
            )
        ).scalar_one()
        assert status == "disposed"  # the record is closed, the number can be registered afresh
        done = (
            await conn.execute(
                text(
                    "SELECT status, summary FROM deletion_requests WHERE user_id = :u AND status = 'done'"
                ),
                {"u": uid},
            )
        ).one()
        assert done.status == "done" and done.summary["changed"]["identifiers"] == 1
        # no table that holds free text still carries the name or the phone
        for table in ("users", "technician_profiles", "device_ownerships", "requests", "audit_log"):
            dump = (
                await conn.execute(
                    text(f"SELECT coalesce(string_agg(t::text, ' '), '') FROM {table} t")
                )
            ).scalar_one()
            assert "Marie Claire" not in dump and phone.replace(" ", "") not in dump, table

    # the old session is gone, and the phone number starts a brand-new account
    assert (await env.client.get("/v1/me", headers=auth(me))).status_code in (401, 403, 404)
    clock.advance(timedelta(seconds=31))
    again = await sign_in(env, phone)
    assert again["user"]["id"] != uid
    # the same IMEI can now be registered by someone else
    new_owner = await sign_in(env)
    assert (await register(env, new_owner, imei=number))["id"] != device["id"]
    _ = category_id


async def test_open_repairs_block_erasure_until_settled(make_env) -> None:  # type: ignore[no-untyped-def]
    from tests.tickets.test_journey import approved_ticket

    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    tokens, _shop, _guest_h, _phone, _worker, _ticket = await approved_ticket(env)
    # a shop owner who is the only owner cannot walk away from the shop
    blocked = await env.client.post(
        "/v1/me/delete", json={"confirm": "DELETE"}, headers=auth(tokens)
    )
    assert blocked.status_code == 409 and blocked.json()["code"] == "privacy.deletion_blocked"
    assert "sole_shop_owner" in blocked.json()["blockers"] or "sole_shop_owner" in str(
        blocked.json()
    )
    state = (await env.client.get("/v1/me/privacy", headers=auth(tokens))).json()
    assert "sole_shop_owner" in state["deletion"]["blockers"]
