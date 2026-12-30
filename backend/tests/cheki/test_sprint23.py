"""Sprint 23: report photos, agent payouts, city operations and replica routing."""

import pytest
from app.core import clock, csv_safe
from app.core.config import get_settings
from app.db import replica
from app.db.session import get_sessionmaker
from app.modules.cityops.service import pure
from app.modules.ledger import service as ledger
from app.modules.payouts import service as payouts
from app.workers import payouts as flows
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.cheki.test_cheki import _answers, _book, _call, _district, _inspector
from tests.conftest import make_image, sign_in
from tests.marketplace.test_listings import _published, _shop, key
from tests.s3 import staff_sign_in
from tests.tickets.test_journey import approved_ticket


async def upload_report_photo(env, tokens) -> dict:  # type: ignore[no-untyped-def, type-arg]
    data = make_image(gps=True)
    body = {"content_type": "image/jpeg", "size_bytes": len(data)}
    started = await _call(env, tokens, "POST", "/cheki/photos", json=body)
    assert started.status_code == 201, started.text
    target = started.json()
    put = await env.client.put(target["url"], content=data, headers=target["headers"])
    assert put.status_code == 200, put.text
    done = await _call(env, tokens, "POST", f"/cheki/photos/{target['id']}/complete")
    assert done.status_code == 200, done.text
    return done.json()  # type: ignore[no-any-return]


def test_city_flags() -> None:
    quiet = dict(stage=None, target=0, active=3, requests=2, quoted=0, median=None)
    assert pure.flags(**quiet) == []
    busy = dict(stage="pilot", target=10, active=3, requests=10, quoted=2, median=300)
    assert pure.flags(**busy) == ["below_target", "unanswered_requests", "slow_quotes"]
    none = dict(stage=None, target=0, active=0, requests=1, quoted=0, median=None)
    assert pure.flags(**none) == ["demand_without_shops"]


def test_csv_cells_cannot_be_formulas() -> None:
    assert csv_safe.cell("=1+1") == "'=1+1"
    assert csv_safe.cell("Aline") == "Aline"
    assert csv_safe.cell(None) == ""


def test_month_starts_at_kigali_midnight() -> None:
    now = clock.utcnow().replace(year=2027, month=3, day=15)
    start = flows.month_start(now)
    assert (start.day, start.hour, start.month) == (1, 0, 3)


@pytest.mark.db
async def test_report_photos_are_private_and_only_the_inspectors_own(
    make_env, admin_engine
) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    staff = await staff_sign_in(env, admin_engine, "moderator")
    owner, shop = await _shop(env)
    listing = await _published(env, owner, shop)
    inspector, _ = await _inspector(env, staff)
    buyer = await sign_in(env)
    job = (await _book(env, buyer, listing_id=listing["id"])).json()
    accepted = await _call(env, inspector, "POST", f"/cheki/inspections/{job['id']}/accept")
    assert accepted.status_code == 204, accepted.text
    detail = (await _call(env, inspector, "GET", f"/cheki/inspections/{job['id']}")).json()
    body = {
        "answers": _answers(detail),
        "identity_match": True,
        "payment_method": "cash",
        "photo_media_ids": ["00000000-0000-7000-8000-000000000000"],
    }
    path = f"/cheki/inspections/{job['id']}/report"
    refused = await _call(env, inspector, "POST", path, json=body, headers=key())
    assert refused.status_code >= 400, refused.text

    # The general upload API neither accepts nor describes this purpose.
    start = {"content_type": "image/jpeg", "size_bytes": 1000}
    general = await _call(
        env, inspector, "POST", "/media", json={**start, "purpose": "inspection_photo"}
    )
    assert general.status_code == 422, general.text
    photo = await upload_report_photo(env, inspector)
    body["photo_media_ids"] = [photo["id"]]
    sent = await _call(env, inspector, "POST", path, json=body, headers=key())
    assert sent.status_code == 200, sent.text
    mine = (await _call(env, buyer, "GET", f"/cheki/inspections/{job['id']}")).json()
    assert [p["id"] for p in mine["report"]["photos"]] == [photo["id"]]
    public = await _call(env, None, "GET", f"/public/cheki/reports/{mine['report']['code']}")
    assert public.json()["photo_count"] == 1 and public.json()["photos"] == []


@pytest.mark.db
async def test_agent_payout_from_accrual_to_paid(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(agent_payouts_enabled=True, agent_payout_rwf=3000)
    owner, shop, *_ = await approved_ticket(env)  # a shop with real work behind it
    admin = await staff_sign_in(env, admin_engine, "admin")
    agent = await staff_sign_in(env, admin_engine, "agent")
    found = await _call(env, agent, "GET", "/me")
    assert found.status_code == 200, found.text
    agent_id = found.json()["id"]
    me = await _call(env, owner, "GET", "/me")
    assert me.status_code == 200, me.text
    owner_id = me.json()["id"]
    async with admin_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO agent_onboardings (id, business_id, agent_user_id, "
                "owner_phone_e164, status, claim_expires_at, claimed_by_user_id) VALUES "
                "(gen_random_uuid(), :b, :a, '+250788000111', 'claimed', now(), :o)"
            ),
            {"b": shop["id"], "a": agent_id, "o": owner_id},
        )

    # Not verified yet: nothing is earned.
    ran = await _call(env, admin, "POST", "/admin/agent-payouts/run")
    assert ran.status_code == 200, ran.text
    mine = (await _call(env, agent, "GET", "/agent/earnings")).json()
    assert mine["earnings"] == [] and mine["waiting"][0]["missing"] == "verification"

    async with admin_engine.begin() as conn:
        await conn.execute(
            text("UPDATE businesses SET verification_tier = 'verified' WHERE id = :b"),
            {"b": shop["id"]},
        )
    await _call(env, admin, "POST", "/admin/agent-payouts/run")
    await _call(env, admin, "POST", "/admin/agent-payouts/run")  # running twice pays once
    mine = (await _call(env, agent, "GET", "/agent/earnings")).json()
    assert len(mine["earnings"]) == 1 and mine["totals"]["batched"] == 3000, mine
    base = f"/admin/agent-payouts/{mine['payouts'][0]['id']}"
    payout_id = mine["payouts"][0]["id"]
    early = await _call(env, admin, "POST", f"{base}/paid", json={"reference": "EARLY1"})
    assert early.status_code == 409
    assert (await _call(env, agent, "POST", f"{base}/approve")).status_code == 403
    assert (await _call(env, admin, "POST", f"{base}/approve")).status_code == 200
    run = await _call(env, admin, "GET", "/admin/agent-payouts/export")
    assert run.status_code == 200 and payout_id in run.text and ",+" not in run.text
    paid = await _call(
        env, admin, "POST", f"{base}/paid", json={"reference": f"M{payout_id[-12:]}"}
    )
    assert paid.status_code == 200, paid.text
    mine = (await _call(env, agent, "GET", "/agent/earnings")).json()
    assert mine["totals"]["paid"] == 3000 and mine["earnings"][0]["status"] == "paid"
    async with get_sessionmaker()() as session, session.begin(), payouts.ops_context(session):
        balance = await ledger.trial_balance(session)
        assert sum(total for _, currency, total in balance if currency == "RWF") == 0


@pytest.mark.db
async def test_city_ops_counts_and_permissions(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    admin = await staff_sign_in(env, admin_engine, "admin")
    moderator = await staff_sign_in(env, admin_engine, "moderator")
    district = await _district(env)
    plan = {"stage": "pilot", "shop_target": 100000}
    denied = await _call(env, moderator, "PUT", f"/admin/city-ops/{district}/plan", json=plan)
    assert denied.status_code == 403
    saved = await _call(env, admin, "PUT", f"/admin/city-ops/{district}/plan", json=plan)
    assert saved.status_code == 204, saved.text
    rows = (await _call(env, moderator, "GET", "/admin/city-ops?lang=en")).json()
    mine = next(r for r in rows if r["district_id"] == district)
    assert mine["stage"] == "pilot" and "below_target" in mine["flags"]
    weeks = (await _call(env, admin, "GET", f"/admin/city-ops/{district}/trend")).json()
    assert len(weeks) == 8
    exported = await _call(env, admin, "GET", "/admin/city-ops/export")
    assert exported.status_code == 200 and exported.text.startswith("name,")
    outsider = await sign_in(env)
    assert (await _call(env, outsider, "GET", "/admin/city-ops")).status_code == 403


@pytest.mark.db
async def test_read_session_cannot_write_and_falls_back(make_env, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    await make_env()
    replica.reset()
    async for session in replica.get_read_session():
        with pytest.raises(DBAPIError):
            await session.execute(text(replica.BEAT))
    # An unreachable replica must not take reports down.
    monkeypatch.setattr(
        get_settings(), "database_read_url", "postgresql+asyncpg://x:y@127.0.0.1:1/none"
    )
    replica.reset()
    assert await replica.pick() is get_sessionmaker()
    replica.reset()
