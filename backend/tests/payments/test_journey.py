"""Sprint 16 end to end: collect an invoice through the provider, post it once, handle the rest."""

import json
from datetime import timedelta
from uuid import uuid4

import pytest
from app.core import clock
from app.core.payments import ProviderUnavailable
from app.db.session import get_sessionmaker
from app.integrations.payments import SandboxProvider
from app.integrations.payments.sandbox import SIGNATURE_HEADER
from app.workers import payments as collection
from app.workers import sweeps
from sqlalchemy import text

from tests.conftest import auth, sign_in
from tests.s3 import staff_sign_in
from tests.s4 import Worker, at_daytime, opted_in_shop

pytestmark = pytest.mark.db

SECRET = "w" * 40
PRICE = 5000
OK, BROKE, REFUSES, SILENT, REJECTED = (
    "+250788123456",
    "+250788120001",
    "+250788120002",
    "+250788120003",
    "+250788120004",
)


def key() -> dict[str, str]:
    return {"Idempotency-Key": uuid4().hex}


class World:
    def __init__(self, env, admin, owner, shop):  # type: ignore[no-untyped-def]
        self.env, self.admin, self.owner, self.shop = env, admin, owner, shop
        self.base = f"/v1/businesses/{shop['id']}"

    async def billing(self) -> dict:  # type: ignore[type-arg]
        r = await self.env.client.get(f"{self.base}/subscription", headers=auth(self.owner))
        assert r.status_code == 200, r.text
        return r.json()

    async def invoice(self) -> dict:  # type: ignore[type-arg]
        r = await self.env.client.post(
            f"{self.base}/invoices",
            json={"plan_code": "plus"},
            headers={**auth(self.owner), **key()},
        )
        assert r.status_code == 201, r.text
        return r.json()["open_invoice"]

    async def pay(self, invoice: dict, phone: str | None = OK, headers=None):  # type: ignore[no-untyped-def, type-arg]
        return await self.env.client.post(
            f"{self.base}/invoices/{invoice['id']}/payments",
            json={"phone": phone},
            headers={**auth(self.owner), **(headers or key())},
        )

    async def check(self, payment_id: str) -> dict:  # type: ignore[type-arg]
        clock.advance(timedelta(seconds=4))
        r = await self.env.client.post(
            f"{self.base}/payments/{payment_id}/check", headers=auth(self.owner)
        )
        assert r.status_code == 200, r.text
        return r.json()

    async def relogin(self) -> None:
        clock.advance(timedelta(seconds=31))
        self.owner = await sign_in(self.env, self.owner["phone"])
        clock.advance(timedelta(seconds=31))
        self.admin = await sign_in(self.env, self.admin["phone"])

    async def callback(self, payload: dict, *, secret: str = SECRET, provider: str = "sandbox"):  # type: ignore[no-untyped-def, type-arg]
        body = json.dumps(payload).encode()
        return await self.env.client.post(
            f"/v1/webhooks/psp/{provider}",
            content=body,
            headers={SIGNATURE_HEADER: SandboxProvider(secret=secret).sign(body)},
        )


async def world(make_env, admin_engine, *, district: str, lat: float, **over) -> World:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env(
        psp_provider="sandbox",
        psp_webhook_secret=SECRET,
        psp_sandbox_fee_bps=100,
        otp_ip_limit=100,
        **over,
    )
    owner, shop = await opted_in_shop(env, district=district, lat=lat, lng=29.5)
    admin = await staff_sign_in(env, admin_engine, "admin")
    body = {
        "unlock_enquiries": 0,
        "monthly_guarantee": 1,
        "invoice_due_days": 7,
        "grace_days": 0,
        "momo_pay_code": "*182*8*1*0000#",
        "momo_account_name": "Rekebo",
    }
    r = await env.client.put("/v1/admin/billing/settings", json=body, headers=auth(admin))
    assert r.status_code == 200, r.text
    r = await env.client.put(
        "/v1/admin/billing/plans/plus",
        json={"price": PRICE, "is_active": True},
        headers=auth(admin),
    )
    assert r.status_code == 200, r.text
    return World(env, admin, owner, shop)


async def postings(admin_engine, ref_id: str) -> set[tuple[str, str, str, int]]:  # type: ignore[no-untyped-def]
    async with admin_engine.connect() as conn:
        rows = await conn.execute(
            text(
                "SELECT e.ref_type, a.code, e.direction, e.amount FROM ledger_entries e "
                "JOIN ledger_accounts a ON a.id = e.account_id WHERE e.ref_id = :r"
            ),
            {"r": ref_id},
        )
        return {tuple(r) for r in rows}


async def test_collect_pays_the_invoice_exactly_once(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    w = await world(make_env, admin_engine, district="BURERA", lat=-1.47)
    invoice = await w.invoice()
    assert (await w.billing())["online_payment"] is True

    once = key()
    started = await w.pay(invoice, headers=once)
    assert started.status_code == 201, started.text
    payment = started.json()
    assert payment["status"] == "pending" and payment["phone_last4"] == "3456"
    assert (await w.pay(invoice, headers=once)).json()["id"] == payment["id"]

    # While the payer is being asked, nothing else may take or drop this invoice.
    assert (await w.pay(invoice)).json()["code"] == "payment.in_progress"
    manual = await w.env.client.post(
        f"{w.base}/invoices/{invoice['id']}/payment",
        json={"momo_txn_id": uuid4().hex[:12]},
        headers={**auth(w.owner), **key()},
    )
    assert manual.json()["code"] == "payment.in_progress", manual.text
    cancel = await w.env.client.post(
        f"{w.base}/invoices/{invoice['id']}/cancel", headers=auth(w.owner)
    )
    assert cancel.json()["code"] == "payment.in_progress", cancel.text

    assert (await w.check(payment["id"]))["status"] == "succeeded"
    assert (await w.check(payment["id"]))["status"] == "succeeded"
    after = await w.billing()
    assert after["plan_code"] == "plus" and after["open_invoice"] is None
    assert after["invoices"][0]["paid_via"] == "online" and after["invoices"][0]["paid_at"]
    assert after["payments"][0]["invoice_reference"] == invoice["reference"]
    assert await postings(admin_engine, payment["id"]) == {
        ("psp_payment", "psp_clearing", "debit", PRICE),
        ("psp_payment", "receivable", "credit", PRICE),
        ("psp_fee", "psp_fees", "debit", 50),
        ("psp_fee", "psp_clearing", "credit", 50),
    }
    await Worker(w.env).drain()
    notices = await w.env.client.get("/v1/me/notifications", headers=auth(w.owner))
    assert "billing.payment_confirmed" in {n["kind"] for n in notices.json()["items"]}


async def test_refusals_silence_and_the_prompt_limit(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    w = await world(make_env, admin_engine, district="GAKENKE", lat=-1.69)
    invoice = await w.invoice()
    bad = await w.pay(invoice, "+254712345678")
    assert bad.json()["code"] == "payment.phone_invalid", bad.text

    for phone, failure in ((BROKE, "insufficient_funds"), (REFUSES, "declined")):
        attempt = (await w.pay(invoice, phone)).json()
        done = await w.check(attempt["id"])
        assert (done["status"], done["failure_code"]) == ("failed", failure)
    refused = (await w.pay(invoice, REJECTED)).json()
    assert (refused["status"], refused["failure_code"]) == ("failed", "other")

    silent = (await w.pay(invoice, SILENT)).json()
    assert (await w.check(silent["id"]))["status"] == "pending"
    clock.advance(timedelta(minutes=16))
    await sweeps.sweep(get_sessionmaker(), w.env.settings)
    await w.relogin()
    gone = await w.check(silent["id"])
    assert (gone["status"], gone["failure_code"]) == ("expired", "timeout")
    assert (await w.billing())["open_invoice"]["status"] == "open"
    assert await postings(admin_engine, silent["id"]) == set()

    for _ in range(5):
        attempt = await w.pay(invoice, BROKE)
        if attempt.status_code != 201:
            break
        await w.check(attempt.json()["id"])
    assert attempt.status_code == 429 and attempt.json()["code"] == "payment.limit_reached"


async def test_callbacks_are_verified_deduplicated_and_reviewed(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    w = await world(make_env, admin_engine, district="GICUMBI", lat=-1.58)
    invoice = await w.invoice()
    payment = (await w.pay(invoice, SILENT)).json()
    good = {
        "event_id": uuid4().hex,
        "reference": payment["reference"],
        "status": "succeeded",
        "amount": PRICE,
        "currency": "RWF",
        "fee": 25,
    }
    assert (await w.callback(good, secret="x" * 40)).status_code == 403
    assert (await w.callback(good, provider="flutterwave")).status_code == 404
    assert (await w.callback({"event_id": "1"})).status_code == 400
    assert (await w.check(payment["id"]))["status"] == "pending"

    for _ in range(3):  # providers repeat themselves
        assert (await w.callback(good)).status_code == 200
    again = {**good, "event_id": uuid4().hex}  # even under a new event id
    failed = {**good, "event_id": uuid4().hex, "status": "failed"}  # or a late contradiction
    unknown = {**good, "event_id": uuid4().hex, "reference": "PAY-NOBODY"}
    for event in (again, failed, unknown):
        assert (await w.callback(event)).status_code == 200
    await Worker(w.env).drain()
    assert (await w.check(payment["id"]))["status"] == "succeeded"
    assert len(await postings(admin_engine, payment["id"])) == 4
    async with admin_engine.connect() as conn:
        dead = await conn.execute(
            text("SELECT count(*) FROM dead_letters WHERE topic = 'payments.event'")
        )
        assert dead.scalar_one() == 0

    # The wrong amount is never applied: it is parked, visible to staff, and refunded.
    second = await w.invoice()
    short = (await w.pay(second, SILENT)).json()
    await w.callback(
        {**good, "event_id": uuid4().hex, "reference": short["reference"], "amount": 1000, "fee": 0}
    )
    await Worker(w.env).drain()
    parked = await w.check(short["id"])
    assert (parked["status"], parked["review_reason"]) == ("review", "amount_mismatch")
    assert (await w.billing())["open_invoice"]["id"] == second["id"]

    queue = "/v1/admin/billing/payments"
    assert (await w.env.client.get(queue, headers=auth(w.owner))).status_code == 403
    rows = (await w.env.client.get(queue, headers=auth(w.admin))).json()
    row = next(r for r in rows if r["id"] == short["id"])
    assert (row["received"], row["business_name"]) == (1000, w.shop["name"])
    resolve = f"{queue}/{short['id']}/resolve"
    misfit = await w.env.client.post(resolve, json={"action": "apply"}, headers=auth(w.admin))
    assert misfit.json()["code"] == "payment.cannot_apply", misfit.text
    bare = await w.env.client.post(resolve, json={"action": "refunded"}, headers=auth(w.admin))
    assert bare.json()["code"] == "payment.refund_ref_required"
    body = {"action": "refunded", "refund_ref": "MP-REF-1"}
    done = await w.env.client.post(resolve, json=body, headers=auth(w.admin))
    assert done.status_code == 200 and done.json()["resolution"] == "refunded", done.text
    twice = await w.env.client.post(resolve, json=body, headers=auth(w.admin))
    assert twice.json()["code"] == "payment.not_in_review"
    assert await postings(admin_engine, short["id"]) == {
        ("psp_unapplied", "psp_clearing", "debit", 1000),
        ("psp_unapplied", "unapplied_receipts", "credit", 1000),
        ("psp_refund", "unapplied_receipts", "debit", 1000),
        ("psp_refund", "psp_clearing", "credit", 1000),
    }


async def test_late_money_waits_for_a_person_who_can_apply_it(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    w = await world(make_env, admin_engine, district="MUSANZE", lat=-1.50)
    invoice = await w.invoice()
    slow = (await w.pay(invoice, SILENT)).json()
    clock.advance(timedelta(minutes=16))
    await sweeps.sweep(get_sessionmaker(), w.env.settings)
    await w.relogin()
    assert (await w.check(slow["id"]))["status"] == "expired"
    # The shop gives up on it and says it paid by hand; then the first payment lands after all.
    manual = await w.env.client.post(
        f"{w.base}/invoices/{invoice['id']}/payment",
        json={"momo_txn_id": uuid4().hex[:12]},
        headers={**auth(w.owner), **key()},
    )
    assert manual.status_code == 200, manual.text
    await w.callback(
        {
            "event_id": uuid4().hex,
            "reference": slow["reference"],
            "status": "succeeded",
            "amount": PRICE,
            "currency": "RWF",
        }
    )
    await Worker(w.env).drain()
    parked = await w.check(slow["id"])
    assert (parked["status"], parked["review_reason"]) == ("review", "manual_claim")
    done = await w.env.client.post(
        f"/v1/admin/billing/payments/{slow['id']}/resolve",
        json={"action": "apply"},
        headers=auth(w.admin),
    )
    assert done.status_code == 200 and done.json()["resolution"] == "applied", done.text
    after = await w.billing()
    assert after["plan_code"] == "plus" and after["open_invoice"] is None


async def test_an_unreachable_provider_is_never_a_failure_and_holds_the_plan(
    make_env, admin_engine, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    w = await world(make_env, admin_engine, district="RULINDO", lat=-1.72)
    first = await w.invoice()
    paid = (await w.pay(first)).json()
    await w.check(paid["id"])

    clock.advance(timedelta(days=24))  # inside the renewal window
    await sweeps.sweep(get_sessionmaker(), w.env.settings)
    await w.relogin()
    renewal = (await w.billing())["open_invoice"]

    async def down(*_args, **_kwargs):  # type: ignore[no-untyped-def]
        raise ProviderUnavailable

    with monkeypatch.context() as broken:
        broken.setattr(SandboxProvider, "collect", down)
        broken.setattr(SandboxProvider, "status", down)
        clock.advance(timedelta(days=7))  # the period is over and there is no grace
        await w.relogin()
        held = await w.pay(renewal)
        assert held.status_code == 201 and held.json()["status"] == "created", held.text
        clock.advance(timedelta(hours=2))
        await sweeps.sweep(get_sessionmaker(), w.env.settings)
        await w.relogin()
        view = await w.billing()
        assert view["payments"][0]["status"] == "created"  # unknown, not failed
        assert view["plan_code"] == "plus" and view["open_invoice"]["id"] == renewal["id"]

    await sweeps.sweep(get_sessionmaker(), w.env.settings)  # back: it never heard of us
    await w.relogin()
    assert (await w.billing())["payments"][0]["status"] == "expired"


async def test_shops_see_only_their_own_and_the_feature_can_be_off(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    w = await world(make_env, admin_engine, district="NYABIHU", lat=-1.65)
    invoice = await w.invoice()
    payment = (await w.pay(invoice, SILENT)).json()
    stranger, theirs = await opted_in_shop(w.env, district="NYABIHU", lat=-1.66, lng=29.51)
    for url in (
        f"{w.base}/payments/{payment['id']}/check",
        f"/v1/businesses/{theirs['id']}/payments/{payment['id']}/check",
    ):
        assert (await w.env.client.post(url, headers=auth(stranger))).status_code == 404
    poll = await collection.poll(get_sessionmaker(), None)
    assert poll == {"checked": 0, "failed": 0}

    off = await make_env(otp_ip_limit=100)
    clock.advance(timedelta(seconds=31))
    owner = await sign_in(off, w.owner["phone"])
    refused = await off.client.post(
        f"{w.base}/invoices/{invoice['id']}/payments",
        json={},
        headers={**auth(owner), **key()},
    )
    assert refused.json()["code"] == "payment.unavailable", refused.text
    view = await off.client.get(f"{w.base}/subscription", headers=auth(owner))
    assert view.json()["online_payment"] is False
    assert (await off.client.post("/v1/webhooks/psp/sandbox", content=b"{}")).status_code == 404
