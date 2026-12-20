"""Sprint 8 (S8-04): the Monday summary counts what happened, once, and shows attribution."""

from datetime import timedelta

import pytest
from app.core import clock
from app.db.session import get_sessionmaker
from app.workers import sweeps

from tests.conftest import auth, sign_in
from tests.disputes.test_dispute_journey import collected
from tests.s3 import staff_sign_in

pytestmark = pytest.mark.db


async def monday_morning() -> None:
    now = clock.utcnow()
    days = 7 - now.weekday()
    target = (now + timedelta(days=days)).replace(hour=6, minute=0, second=0, microsecond=0)
    clock.advance(target - now)  # 08:00 in Kigali


async def test_gate_check_reports_the_milestone_numbers(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    await collected(env)
    staff = await staff_sign_in(env, admin_engine, "moderator")
    out = await env.client.get("/v1/admin/metrics/gate", headers=auth(staff))
    assert out.status_code == 200, out.text
    g = out.json()
    assert g["weekly_active_shops"] >= 1 and g["targets"]["devices_registered"] == 500
    assert g["quote_response_median_minutes"] is not None
    assert g["met"]["weekly_active_shops"] == (g["weekly_active_shops"] >= 30)
    assert (await env.client.get("/v1/admin/metrics/gate")).status_code in (401, 403)


async def test_monday_job_writes_last_week_once_and_tells_the_owner(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    tokens, shop, _guest_h, phone, worker, ticket = await collected(env)
    base = f"/v1/businesses/{shop['id']}"

    live = (await env.client.get(f"{base}/summaries", headers=auth(tokens))).json()
    assert live["weeks"] == [] and live["current"]["finished"] is False
    assert live["current"]["metrics"]["jobs_approved"] == 1

    # not Monday morning yet: nothing is written
    await sweeps.sweep(get_sessionmaker())
    assert (await env.client.get(f"{base}/summaries", headers=auth(tokens))).json()["weeks"] == []

    await monday_morning()
    await sweeps.sweep(get_sessionmaker())
    await worker.drain()
    await sweeps.sweep(get_sessionmaker())  # running it twice writes nothing twice
    await worker.drain()
    owner = await sign_in(env, tokens["phone"])
    out = (await env.client.get(f"{base}/summaries", headers=auth(owner))).json()
    (week,) = out["weeks"]
    m = week["metrics"]
    assert week["finished"] and week["notified"]
    assert m["jobs_approved"] == 1 and m["customers"] == 1 and m["value_rwf"] > 0
    assert m["platform_jobs"] + m["shop_owned_jobs"] == 1 and m["jobs_collected"] == 1
    assert phone not in str(out)  # a customer is a count, never a person

    inbox = (await env.client.get("/v1/me/notifications", headers=auth(owner))).json()
    kinds = [n["kind"] for n in inbox["items"]]
    assert kinds.count("shop.weekly_summary") == 1

    attribution = await env.client.get(f"{base}/attribution", headers=auth(owner))
    assert attribution.status_code == 200, attribution.text
    a = attribution.json()
    assert a["platform_jobs"] + a["shop_owned_jobs"] == 0 or a["jobs"]
    wide = await env.client.get(
        f"{base}/attribution?since=2020-01-01&until=2030-01-01", headers=auth(owner)
    )
    assert wide.status_code == 422
    (job,) = (
        await env.client.get(
            f"{base}/attribution?since={week['week_start']}&until={(clock.utcnow().date() + timedelta(days=1)).isoformat()}",
            headers=auth(owner),
        )
    ).json()["jobs"]
    assert job["ticket_code"] == ticket["public_code"] and job["attribution"] in (
        "platform",
        "shop_owned",
    )
    assert job["basis"]

    # money belongs to owners and managers only
    stranger = await sign_in(env)
    assert (await env.client.get(f"{base}/summaries", headers=auth(stranger))).status_code in (
        403,
        404,
    )
