"""Sprint 22: inspector onboarding, checklists, the fee split in the ledger, audits, complaints."""

import json
from datetime import timedelta
from pathlib import Path
from uuid import UUID

import pytest
from app.core import clock
from app.db.rls import system_context
from app.db.session import get_sessionmaker
from app.modules.inspections.service import pure
from app.modules.ledger import service as ledger
from app.modules.privacy import service as privacy
from app.workers import cheki as flows
from sqlalchemy import text

from tests.conftest import auth, sign_in
from tests.marketplace.test_listings import _published, _shop, key
from tests.s3 import category_id, lookups, staff_sign_in

pytestmark = pytest.mark.db

FIXTURE = Path(__file__).parents[3] / "packages/validators/fixtures/cheki.json"


def test_outcome_rules_match_the_shared_fixture() -> None:
    data = json.loads(FIXTURE.read_text())
    for case in data["cases"]:
        got = pure.outcome(data["items"], case["answers"], identity_match=case["identity_match"])
        assert got == (case["grade"], case["result"]), case
    with pytest.raises(pure.ChecklistError):
        pure.outcome(data["items"], {"a": "pass"}, identity_match=True)


async def _district(env, name: str = "RUSIZI"):  # type: ignore[no-untyped-def]
    return next(a["id"] for a in (await lookups(env))["areas"] if a["code"].endswith(name))


async def _call(env, tokens, method, path, **kwargs):  # type: ignore[no-untyped-def]
    headers = {**(auth(tokens) if tokens else {}), **kwargs.pop("headers", {})}
    return await env.client.request(method, f"/v1{path}", headers=headers, **kwargs)


async def _profile(env, **over):  # type: ignore[no-untyped-def]
    return {
        "display_name": "Aline Inspector",
        "contact_phone": "0788000222",
        "experience_years": 4,
        "district_id": await _district(env),
        "category_ids": [await category_id(env, "smartphones")],
        "conduct_version": 1,
        **over,
    }


async def _inspector(env, staff):  # type: ignore[no-untyped-def]
    tokens = await sign_in(env)
    made = await _call(env, tokens, "PUT", "/me/cheki/inspector", json=await _profile(env))
    assert made.status_code == 200, made.text
    assert made.json()["status"] == "applied" and not made.json()["certified"]
    ok = await _call(
        env,
        staff,
        "POST",
        f"/admin/cheki/inspectors/{made.json()['id']}/decision",
        json={"decision": "approve"},
    )
    assert ok.status_code == 204, ok.text
    return tokens, made.json()


async def _book(env, tokens, **subject):  # type: ignore[no-untyped-def]
    return await _call(
        env,
        tokens,
        "POST",
        "/cheki/inspections?lang=en",
        json={
            "district_id": await _district(env),
            "contact_phone": "0788000333",
            "share_contact": True,
            **subject,
        },
        headers=key(),
    )


def _answers(job, **over):  # type: ignore[no-untyped-def]
    return {i["key"]: over.get(i["key"], "pass") for i in job["checklist"]}


async def _report(env, tokens, job, **over):  # type: ignore[no-untyped-def]
    body = {
        "answers": _answers(job),
        "identity_match": True,
        "payment_method": "momo",
        "payment_ref": "TX-1001",
        **over,
    }
    return await _call(
        env,
        tokens,
        "POST",
        f"/cheki/inspections/{job['id']}/report?lang=en",
        json=body,
        headers=key(),
    )


async def _balances(inspector_id):  # type: ignore[no-untyped-def]
    async with get_sessionmaker()() as s, s.begin(), system_context(s):
        owed = await ledger.inspector_balances(s, [UUID(inspector_id)])
        return owed.get(UUID(inspector_id), 0)


async def test_listing_inspection_fee_split_report_and_remittance(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=200)
    staff = await staff_sign_in(env, admin_engine, "admin")
    seller, shop = await _shop(env)
    listing = await _published(env, seller, shop)
    inspector, me = await _inspector(env, staff)
    buyer = await sign_in(env)

    booked = await _book(env, buyer, listing_id=listing["id"])
    assert booked.status_code == 201, booked.text
    job = booked.json()
    assert job["fee"] == 5000 and job["platform_fee"] is None and job["contact"] is None
    again = await _book(env, buyer, listing_id=listing["id"])
    assert again.json()["code"] == "cheki.already_booked", again.text

    board = (await _call(env, inspector, "GET", "/me/cheki/jobs?lang=en")).json()
    offered = next(j for j in board["open"] if j["id"] == job["id"])
    assert offered["contact"] is None and offered["platform_fee"] == 1000
    stranger = await sign_in(env)
    hidden = await _call(env, stranger, "GET", f"/cheki/inspections/{job['id']}")
    assert hidden.status_code == 404

    accepted = await _call(env, inspector, "POST", f"/cheki/inspections/{job['id']}/accept")
    assert accepted.status_code == 204, accepted.text
    seen = (await _call(env, inspector, "GET", f"/cheki/inspections/{job['id']}?lang=en")).json()
    assert seen["contact"]["phone"] == "+250788000333" and seen["shop"]["slug"] == shop["slug"]

    short = await _report(env, inspector, seen, answers={"powers_on": "pass"})
    assert short.json()["code"] == "cheki.incomplete", short.text
    done = await _report(env, inspector, seen)
    assert done.status_code == 200, done.text
    report = done.json()["report"]
    assert (report["grade"], report["result"], report["current"]) == ("a", "pass", True)
    assert await _balances(me["id"]) == 1000

    public = await _call(env, None, "GET", f"/public/cheki/reports/{report['code']}?lang=en")
    assert public.status_code == 200 and public.json()["truth_label"] == "inspected"
    badge = await _call(env, None, "GET", f"/public/listings/{listing['id']}/cheki")
    assert badge.json()["code"] == report["code"]

    async with admin_engine.begin() as conn:
        with pytest.raises(Exception, match="immutable"):
            await conn.execute(text("UPDATE inspection_reports SET grade = 'b'"))

    pay = f"/admin/cheki/inspectors/{me['id']}/remittances"
    too_much = await _call(
        env, staff, "POST", pay, json={"amount": 2000, "reference": key()["Idempotency-Key"][:20]}
    )
    assert too_much.json()["code"] == "cheki.more_than_owed", too_much.text
    paid = await _call(
        env, staff, "POST", pay, json={"amount": 1000, "reference": key()["Idempotency-Key"][:20]}
    )
    assert paid.status_code == 204, paid.text
    assert await _balances(me["id"]) == 0
    moderator = await staff_sign_in(env, admin_engine, "moderator")
    refused = await _call(env, moderator, "POST", pay, json={"amount": 1, "reference": "abcd-1"})
    assert refused.status_code == 403


async def test_conflicts_audits_complaints_and_suspension(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=200)
    staff = await staff_sign_in(env, admin_engine, "admin")
    inspector, me = await _inspector(env, staff)
    owner = await sign_in(env)

    jobs = []
    for _ in range(2):
        made = await _call(
            env,
            owner,
            "POST",
            "/me/devices",
            json={"category_id": await category_id(env, "smartphones")},
        )
        booked = await _book(env, owner, device_id=made.json()["id"])
        assert booked.status_code == 201, booked.text
        job = booked.json()
        await _call(env, inspector, "POST", f"/cheki/inspections/{job['id']}/accept")
        job = (await _call(env, inspector, "GET", f"/cheki/inspections/{job['id']}")).json()
        done = await _report(env, inspector, job, payment_method="cash", payment_ref="")
        assert done.status_code == 200, done.text
        jobs.append(done.json())

    history = await _call(env, owner, "GET", f"/me/devices/{made.json()['id']}")
    assert "inspected" in history.text

    # The inspector cannot take their own request.
    mine = await _call(
        env,
        inspector,
        "POST",
        "/me/devices",
        json={"category_id": await category_id(env, "smartphones")},
    )
    own = (await _book(env, inspector, device_id=mine.json()["id"])).json()
    taken = await _call(env, inspector, "POST", f"/cheki/inspections/{own['id']}/accept")
    assert taken.json()["code"] == "cheki.conflict_of_interest", taken.text

    complaint = await _call(
        env,
        owner,
        "POST",
        f"/cheki/inspections/{jobs[0]['id']}/complaint",
        json={"reason": "wrong_result"},
    )
    assert complaint.status_code == 204, complaint.text
    queue = (await _call(env, staff, "GET", "/admin/cheki/complaints")).json()
    cid = next(c["id"] for c in queue if c["inspection_id"] == jobs[0]["id"])
    upheld = await _call(
        env, staff, "POST", f"/admin/cheki/complaints/{cid}/decide", json={"upheld": True}
    )
    assert upheld.status_code == 204, upheld.text
    assert await _balances(me["id"]) == 1000  # two shares, one reversed
    voided = (await _call(env, owner, "GET", f"/cheki/inspections/{jobs[0]['id']}")).json()
    assert voided["report"]["voided"] and not voided["report"]["current"]

    for job in jobs:
        audited = await _call(
            env,
            staff,
            "POST",
            f"/admin/cheki/inspections/{job['id']}/audit",
            json={"verdict": "failed"},
        )
        assert audited.status_code == 204, audited.text
    profile = (await _call(env, inspector, "GET", "/me/cheki/inspector")).json()
    assert profile["status"] == "suspended" and profile["record"]["audits_failed"] == 2
    numbers = (await _call(env, staff, "GET", "/admin/cheki/numbers")).json()
    assert numbers["audits_failed"] >= 2


async def test_expiry_checklist_versions_and_data_rights(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=200)
    staff = await staff_sign_in(env, admin_engine, "admin")
    inspector, _me = await _inspector(env, staff)
    owner = await sign_in(env)
    device = (
        await _call(
            env,
            owner,
            "POST",
            "/me/devices",
            json={"category_id": await category_id(env, "smartphones")},
        )
    ).json()
    job = (await _book(env, owner, device_id=device["id"])).json()

    lists = (await _call(env, staff, "GET", "/admin/cheki/checklists")).json()
    generic = next(c for c in lists if c["kind"] == "generic")
    published = await _call(
        env, staff, "PUT", "/admin/cheki/checklists/generic", json={"items": generic["items"]}
    )
    assert published.json()["version"] == generic["version"] + 1, published.text

    await _call(env, inspector, "POST", f"/cheki/inspections/{job['id']}/accept")
    async with get_sessionmaker()() as s, s.begin(), system_context(s):
        await flows.sweep(s, now=clock.utcnow() + timedelta(days=8))
    back = (await _call(env, owner, "GET", f"/cheki/inspections/{job['id']}")).json()
    assert back["status"] == "requested" and back["inspector"] is None

    await _call(env, inspector, "POST", f"/cheki/inspections/{job['id']}/accept")
    profile = (await _call(env, inspector, "GET", "/me/cheki/inspector")).json()
    async with admin_engine.begin() as conn:
        user_id = (
            await conn.execute(
                text("SELECT user_id FROM inspectors WHERE id = :i"), {"i": profile["id"]}
            )
        ).scalar_one()
    async with get_sessionmaker()() as s, s.begin():
        assert "open_inspections" in await privacy.blockers(s, user_id)
        bundle = await privacy.build_export(s, user_id, now=clock.utcnow())
    assert bundle["tables"]["inspector_profile"]
