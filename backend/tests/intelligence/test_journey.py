"""Sprint 12 end to end: curate a model, check a device, get a reminder, see the impact."""

from datetime import timedelta
from uuid import uuid4

import pytest
from app.core import clock
from app.db.session import get_sessionmaker
from app.workers import sweeps
from sqlalchemy import text

from tests.conftest import auth, sign_in
from tests.devices.test_passport_journey import _finish, register
from tests.s3 import category_id, staff_sign_in
from tests.tickets.test_journey import approved_ticket

pytestmark = pytest.mark.db


async def test_curated_profiles_are_public_only_once_published(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=100)
    person = await sign_in(env)
    denied = await env.client.get("/v1/admin/device-models", headers=auth(person))
    assert denied.status_code == 403

    admin = await staff_sign_in(env, admin_engine, "admin")
    brand = f"Testco {uuid4().hex[:6]}"
    body = {
        "category_id": await category_id(env, "smartphones"),
        "brand": brand,
        "name": "Solid 1",
    }
    made = await env.client.post("/v1/admin/device-models", json=body, headers=auth(admin))
    assert made.status_code == 201, made.text
    again = await env.client.post("/v1/admin/device-models", json=body, headers=auth(admin))
    assert again.status_code == 409
    url = f"/v1/admin/device-models/{made.json()['model_id']}/profile"
    profile = {
        "status": "draft",
        "truth_label": "manufacturer",
        "specs": [{"label": "Battery", "value": "5000 mAh"}],
        "care_tips": [{"en": "Use a sound charger", "rw": "[rw-todo] Use a sound charger"}],
    }
    unsourced = await env.client.put(url, json=profile, headers=auth(admin))
    assert unsourced.json()["code"] == "model.source_required"
    profile["source_note"] = "Box label"
    saved = await env.client.put(url, json=profile, headers=auth(admin))
    assert saved.status_code == 200, saved.text
    slug = saved.json()["slug"]
    assert (await env.client.get(f"/v1/device-catalogue/{slug}")).status_code == 404

    profile["status"] = "published"
    assert (await env.client.put(url, json=profile, headers=auth(admin))).status_code == 200
    page = (await env.client.get(f"/v1/device-catalogue/{slug}", params={"lang": "rw"})).json()
    assert page["truth_label"] == "manufacturer" and page["care_tips"] == ["Use a sound charger"]
    assert page["repair_stats"] is None
    listed = (await env.client.get("/v1/device-catalogue", params={"q": brand})).json()
    assert [m["slug"] for m in listed] == [slug]

    # someone who registers this model can "know their device"
    device = await register(env, person, model_id=made.json()["model_id"])
    know = await env.client.get(f"/v1/me/devices/{device['id']}/know", headers=auth(person))
    assert know.json()["slug"] == slug


async def test_health_check_is_reported_private_and_recorded(make_env, app_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=100)
    owner = await sign_in(env)
    device = await register(env, owner)
    url = f"/v1/me/devices/{device['id']}/health-checks"
    assert len((await env.client.get("/v1/health-questions")).json()) >= 6
    bad = await env.client.post(url, json={"answers": {"battery": "??"}}, headers=auth(owner))
    assert bad.json()["code"] == "health.answers_invalid"
    done = await env.client.post(
        url, json={"answers": {"battery": "swollen", "storage": "low"}}, headers=auth(owner)
    )
    assert done.status_code == 201, done.text
    assert done.json()["overall"] == "act" and done.json()["truth_label"] == "reported"
    detail = (await env.client.get(f"/v1/me/devices/{device['id']}", headers=auth(owner))).json()
    assert detail["events"][0]["type"] == "assessed"
    assert detail["events"][0]["truth_label"] == "reported"
    assert detail["chain"]["verified"] is True

    clock.advance(timedelta(seconds=31))
    stranger = await sign_in(env)
    assert (await env.client.get(url, headers=auth(stranger))).status_code == 404
    refused = await env.client.post(
        url, json={"answers": {"sound": "good"}}, headers=auth(stranger)
    )
    assert refused.status_code == 404
    # row security: without the owner's context the app role sees nothing
    async with app_engine.connect() as conn:
        for table in ("health_checks", "reminders", "reminder_prefs"):
            assert (await conn.execute(text(f"SELECT count(*) FROM {table}"))).scalar() == 0


async def test_reminders_are_opt_in_and_sent_once(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    tokens, shop, guest_h, phone, worker, ticket = await approved_ticket(env)
    await _finish(env, tokens, shop, guest_h, worker, ticket["id"])
    clock.advance(timedelta(seconds=31))
    me = await sign_in(env, phone)
    devices = (await env.client.get("/v1/me/devices", headers=auth(me))).json()["items"]
    assert len(devices) == 1

    async def mine() -> list[dict]:  # type: ignore[type-arg]
        r = await env.client.get("/v1/me/reminders", headers=auth(me))
        assert r.status_code == 200, r.text
        return r.json()

    await sweeps.sweep(get_sessionmaker())
    assert await mine() == []  # nothing without opting in

    url = "/v1/me/reminder-preferences"
    assert (await env.client.get(url, headers=auth(me))).json()["battery"] is False
    on = await env.client.put(url, json={"battery": True, "warranty": True}, headers=auth(me))
    assert on.status_code == 200, on.text
    await sweeps.sweep(get_sessionmaker())
    planned = await mine()
    assert "battery_check" in [r["kind"] for r in planned]
    assert {r["status"] for r in planned} == {"scheduled"}

    clock.advance(timedelta(days=91))
    await sweeps.sweep(get_sessionmaker())
    await sweeps.sweep(get_sessionmaker())
    clock.advance(timedelta(seconds=31))
    me = await sign_in(env, phone)
    battery = [r for r in await mine() if r["kind"] == "battery_check"]
    assert [r["status"] for r in battery].count("sent") == 1
    async with admin_engine.connect() as conn:
        sent = await conn.execute(
            text(
                "SELECT count(*) FROM notifications n JOIN user_identifiers u "
                "ON u.user_id = n.user_id WHERE u.value_normalised = :p "
                "AND n.kind = 'reminder.battery_check'"
            ),
            {"p": phone},
        )
    assert sent.scalar() == 1

    gone = await env.client.post(f"/v1/me/reminders/{battery[0]['id']}/dismiss", headers=auth(me))
    assert gone.status_code == 204
    assert battery[0]["id"] not in [r["id"] for r in await mine()]

    mine_impact = (await env.client.get("/v1/me/impact", headers=auth(me))).json()
    assert mine_impact["devices"] == 1 and mine_impact["grams"] == 180
    assert mine_impact["truth_label"] == "estimated"
    shop_impact = await env.client.get(f"/v1/businesses/{shop['id']}/impact", headers=auth(me))
    assert shop_impact.status_code == 404  # not a member of that shop
    public = (await env.client.get("/v1/impact")).json()
    assert public["truth_label"] == "estimated"


async def test_switching_reminders_off_and_on_brings_them_back(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=100)
    me = await sign_in(env)
    await register(env, me)
    url = "/v1/me/reminder-preferences"

    async def set_and_sweep(body: dict) -> list[str]:  # type: ignore[type-arg]
        assert (await env.client.put(url, json=body, headers=auth(me))).status_code == 200
        await sweeps.sweep(get_sessionmaker())
        r = await env.client.get("/v1/me/reminders", headers=auth(me))
        return [x["kind"] for x in r.json()]

    assert await set_and_sweep({"battery": True}) == ["battery_check"]
    assert await set_and_sweep({"battery": False}) == []
    assert await set_and_sweep({"battery": True}) == ["battery_check"]
    assert await set_and_sweep({"battery_interval_days": 120}) == ["battery_check"]
    assert await set_and_sweep({"battery_interval_days": 90}) == ["battery_check"]
