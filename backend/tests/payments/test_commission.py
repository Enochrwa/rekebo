"""Sprint 18 end to end: terms, commission on releases, payout reports, challenges, audit, gate."""

from datetime import timedelta

import pytest
from app.core import clock
from app.db.session import get_sessionmaker
from app.workers import sweeps
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.payments.test_deposits import Repair
from tests.tickets.test_journey import add_photo, advance

pytestmark = pytest.mark.db


async def open_repair(make_env, admin_engine, *, accept: bool = True, enabled: bool = True):  # type: ignore[no-untyped-def]
    r = await Repair.open(make_env, admin_engine, commission_enabled=enabled)
    if accept and enabled:
        terms = await r.call("GET", f"{r.base}/commission", r.owner)
        body = {"version": terms["version"], "rate_bps": terms["rate_bps"]}
        await r.call("POST", f"{r.base}/commission/accept", r.owner, json=body)
    return r


async def release(r, deposit_id: str) -> None:  # type: ignore[no-untyped-def]
    await r.call("POST", f"/v1/me/deposits/{deposit_id}/release", r.customer)
    await r.settle_money()


def month() -> str:
    return (clock.utcnow() + timedelta(hours=2)).strftime("%Y-%m")


async def test_terms_commission_split_and_payout_report(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    r = await open_repair(make_env, admin_engine, accept=False)
    url = f"{r.base}/tickets/{r.ticket}/deposits"
    view = await r.call("GET", url, r.owner)
    assert view["commission_bps"] == 200 and view["commission_terms_required"]
    body = {"milestone": "parts", "amount": 1999}
    refused = await r.call("POST", url, r.owner, 409, json=body)
    assert refused["code"] == "commission.terms_required"

    stale = {"version": "2000-01", "rate_bps": 200}
    changed = await r.call("POST", f"{r.base}/commission/accept", r.owner, 409, json=stale)
    assert changed["code"] == "commission.terms_changed"
    terms = await r.call("GET", f"{r.base}/commission", r.owner)
    assert terms["can_accept"] and not terms["accepted"]
    ok = {"version": terms["version"], "rate_bps": terms["rate_bps"]}
    for _ in range(2):  # accepting twice is harmless
        done = await r.call("POST", f"{r.base}/commission/accept", r.owner, json=ok)
        assert done["accepted"] and not done["can_accept"]

    # 1,999 then 2,001: 2% of the 4,000 total is 80, however it is split.
    first = await r.ask("parts", 1999)
    await r.pay(first)
    await release(r, first)
    second = await r.ask("completion", 2001)
    await r.pay(second)
    await release(r, second)
    assert (await r.deposit(second))["commission_bps"] is None  # not the customer's business

    shop = await r.call("GET", f"{r.base}/deposits", r.owner)
    charged = {d["id"]: d["commission_charged"] for d in shop["items"]}
    assert charged == {first: 39, second: 40} and shop["commission_total"] == 79

    report = await r.call("GET", f"{r.base}/payouts?month={month()}", r.owner)
    assert report["totals"] == {
        "gross": 4000,
        "commission": 79,
        "rebated": 0,
        "refunded": 0,
        "net": 3921,
    }
    assert [x["net"] for x in report["lines"]] == [1961, 1960]
    export = await r.call("GET", f"{r.base}/payouts/export?month={month()}", r.owner)
    assert export["filename"].endswith(".csv") and len(export["csv"].splitlines()) == 3
    await r.call("GET", f"{r.base}/payouts?month=2026-13", r.owner, 422)
    await r.call("GET", f"{r.base}/payouts?month={month()}", r.customer, 404)  # not a member

    admin = await r.call("GET", f"/v1/admin/billing/commission?month={month()}", r.admin)
    mine = next(s for s in admin["shops"] if s["business_id"] == r.shop["id"])
    assert (mine["gross"], mine["commission"]) == (4000, 79)
    await r.books_are_right()

    # Every test shop has the same name, and the RLS tests leave made-up snapshots behind.
    unique = f"Audit shop {r.shop['id']}"
    async with admin_engine.begin() as conn:
        await conn.execute(
            text("UPDATE businesses SET name = :n WHERE id = :b"), {"n": unique, "b": r.shop["id"]}
        )
    audit = await r.call("GET", "/v1/admin/billing/commission/audit", r.admin)
    assert audit["checked"] >= 1
    assert not [f for f in audit["problems"] if f["business_name"] == unique]


async def test_switched_off_charges_nothing_and_terms_are_frozen(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    r = await open_repair(make_env, admin_engine, enabled=False)
    did = await r.ask("completion", 3000)
    await r.pay(did)
    await release(r, did)
    shop = await r.call("GET", f"{r.base}/deposits", r.owner)
    assert (shop["items"][0]["commission_bps"], shop["commission_total"]) == (0, 0)
    with pytest.raises(DBAPIError, match="frozen"):
        async with admin_engine.begin() as conn:
            await conn.execute(
                text("UPDATE deposits SET commission_bps = 500 WHERE id = :d"), {"d": did}
            )


async def test_an_upheld_challenge_stops_and_returns_commission(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    r = await open_repair(make_env, admin_engine)
    first = await r.ask("parts", 2000)
    await r.pay(first)
    await release(r, first)
    base = f"{r.base}/tickets/{r.ticket}/commission"
    before = await r.call("GET", base, r.owner)
    assert (before["attribution"], before["charged"], before["can_challenge"]) == (
        "platform",
        40,
        True,
    )
    claim = {"reason": "own_customer", "note": "She has been coming to us for years."}
    opened = await r.call("POST", f"{base}/challenge", r.owner, 201, json=claim)
    assert opened["review"]["status"] == "open" and not opened["can_challenge"]
    await r.call("POST", f"{base}/challenge", r.owner, 409, json=claim)

    queue = await r.call("GET", "/v1/admin/billing/commission/reviews", r.admin)
    review = next(x for x in queue if x["ticket_id"] == r.ticket)
    url = f"/v1/admin/billing/commission/reviews/{review['id']}"
    early = {"provider_ref": "PSP-BACK-0001"}
    await r.call("POST", f"{url}/rebate", r.admin, 409, json=early)
    decided = await r.call(
        "POST", f"{url}/decide", r.admin, json={"outcome": "upheld", "note": "Records shown."}
    )
    assert (decided["status"], decided["owed"]) == ("upheld", 40)
    assert "commission.upheld" in await r.kinds(r.owner)

    second = await r.ask("completion", 1000)  # asked after the decision: no commission
    await r.pay(second)
    await release(r, second)
    ref = f"PSP-{review['id'][-12:]}"
    paid = await r.call("POST", f"{url}/rebate", r.admin, json={"provider_ref": ref})
    assert (paid["owed"], paid["charged"]) == (0, 40)
    await r.call("POST", f"{url}/rebate", r.admin, 409, json={"provider_ref": ref})
    report = await r.call("GET", f"{r.base}/payouts?month={month()}", r.owner)
    assert (report["totals"]["rebated"], report["totals"]["net"]) == (40, 3000)
    await r.books_are_right()


async def test_the_gate_never_passes_on_the_sandbox(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    r = await open_repair(make_env, admin_engine)
    did = await r.ask("completion", 2000)
    await r.pay(did)
    await advance(r.env, r.owner, r.shop, r.ticket, "received", "diagnosed", "repaired", "tested")
    await add_photo(r.env, r.owner, r.shop, r.ticket)
    await advance(r.env, r.owner, r.shop, r.ticket, "ready")
    await r.call("POST", f"/v1/me/tickets/{r.ticket}/confirm-collection", r.customer)
    await r.settle_money()
    await sweeps.sweep(get_sessionmaker(), r.env.settings)
    await r.relogin()
    gate = await r.call("GET", "/v1/admin/billing/stage-gate", r.admin)
    checks = {c["key"]: c for c in gate["checks"]}
    assert not gate["passed"]
    assert checks["real_provider"]["status"] == "fail"
    assert checks["completion"]["sample"] >= 1 and checks["books"]["status"] == "pass"
    await r.call("GET", "/v1/admin/billing/stage-gate", r.owner, 403)
