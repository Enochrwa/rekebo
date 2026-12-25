"""Sprint 17 end to end: money on hold for a repair, released, refunded, disputed, reconciled."""

from datetime import timedelta
from uuid import uuid4

import pytest
from app.core import clock
from app.db.session import get_sessionmaker
from app.integrations.payments import SandboxProvider
from app.workers import payments as collection
from app.workers import sweeps
from sqlalchemy import text

from tests.conftest import auth, sign_in
from tests.s3 import staff_sign_in
from tests.tickets.test_journey import add_photo, advance, approved_ticket

pytestmark = pytest.mark.db

SECRET = "w" * 40
OK, BROKE, NO_RETURN = "+250788123456", "+250788120001", "+250788120006"
PROVIDER = SandboxProvider(secret=SECRET, fee_bps=100)


def key() -> dict[str, str]:
    return {"Idempotency-Key": uuid4().hex}


class Repair:
    """One approved repair, its shop, and its customer signed in."""

    @classmethod
    async def open(cls, make_env, admin_engine, **settings):  # type: ignore[no-untyped-def]
        self = cls()
        self.env = await make_env(
            psp_provider="sandbox",
            psp_webhook_secret=SECRET,
            psp_holds_enabled=True,
            request_fanout_size=500,
            otp_ip_limit=200,
            **settings,
        )
        tokens, shop, _, phone, worker, ticket = await approved_ticket(self.env)
        self.owner, self.shop, self.worker = tokens, shop, worker
        self.ticket, self.total = ticket["id"], ticket["total_amount"]
        clock.advance(timedelta(seconds=61))
        self.customer = await sign_in(self.env, phone)
        clock.advance(timedelta(seconds=61))
        self.admin = await staff_sign_in(self.env, admin_engine, "admin")
        self.base = f"/v1/businesses/{shop['id']}"
        # Opening their repairs is what moves a guest's repair to the new account.
        mine = await self.call("GET", "/v1/me/tickets", self.customer)
        assert [t["id"] for t in mine["items"]] == [self.ticket]
        return self

    async def call(self, method: str, url: str, who: dict, ok: int = 200, **kwargs):  # type: ignore[no-untyped-def, type-arg]
        headers = {**auth(who), **(key() if method == "POST" else {})}
        r = await self.env.client.request(method, url, headers=headers, **kwargs)
        assert r.status_code == ok, (url, r.status_code, r.text)
        return r.json() if r.content else None

    async def relogin(self) -> None:
        for name in ("owner", "customer", "admin"):
            clock.advance(timedelta(seconds=61))
            setattr(self, name, await sign_in(self.env, getattr(self, name)["phone"]))

    async def ask(self, milestone: str, amount: int) -> str:
        url = f"{self.base}/tickets/{self.ticket}/deposits"
        body = {"milestone": milestone, "amount": amount}
        view = await self.call("POST", url, self.owner, 201, json=body)
        return next(d["id"] for d in view["items"] if d["milestone"] == milestone)

    async def view(self) -> dict:  # type: ignore[type-arg]
        return await self.call("GET", f"/v1/me/tickets/{self.ticket}/deposits", self.customer)

    async def deposit(self, deposit_id: str) -> dict:  # type: ignore[type-arg]
        return next(d for d in (await self.view())["items"] if d["id"] == deposit_id)

    async def pay(self, deposit_id: str, phone: str = OK) -> dict:  # type: ignore[type-arg]
        url = f"/v1/me/deposits/{deposit_id}/pay"
        await self.call("POST", url, self.customer, 201, json={"phone": phone})
        clock.advance(timedelta(seconds=11))
        return await self.call("POST", f"/v1/me/deposits/{deposit_id}/check", self.customer)

    async def settle_money(self) -> None:
        """What the worker does: send instructions, then ask what became of them."""
        await self.worker.drain()  # events first: a cancelled repair orders its refund
        for _ in range(2):
            clock.advance(timedelta(seconds=20))
            await collection.poll(get_sessionmaker(), PROVIDER)
        await self.worker.drain()

    async def kinds(self, who: dict) -> set[str]:  # type: ignore[type-arg]
        await self.worker.drain()
        page = await self.call("GET", "/v1/me/notifications", who)
        return {n["kind"] for n in page["items"]}

    async def books_are_right(self) -> None:
        rows = await self.call("GET", "/v1/admin/billing/books", self.admin)
        assert all(r["ok"] for r in rows), rows


async def balance(admin_engine, deposit_id: str) -> dict[str, int]:  # type: ignore[no-untyped-def]
    async with admin_engine.connect() as conn:
        rows = await conn.execute(
            text(
                "SELECT a.code, sum(CASE e.direction WHEN 'debit' THEN e.amount ELSE -e.amount END) "
                "FROM ledger_entries e JOIN ledger_accounts a ON a.id = e.account_id "
                "WHERE e.ref_id IN (SELECT id FROM money_transfers WHERE deposit_id = :d) "
                "GROUP BY a.code"
            ),
            {"d": deposit_id},
        )
        return {code: int(total) for code, total in rows}


async def test_parts_deposit_is_released_after_the_grace_period(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    r = await Repair.open(make_env, admin_engine)
    url = f"{r.base}/tickets/{r.ticket}/deposits"
    over = {"milestone": "parts", "amount": r.total}
    refused = await r.call("POST", url, r.owner, 422, json=over)
    assert refused["code"] == "deposit.over_limit" and refused["max"] == r.total * 70 // 100

    amount = r.total // 2
    did = await r.ask("parts", amount)
    assert "hold.requested" in await r.kinds(r.customer)
    assert (await r.deposit(did))["can_pay"]
    failed = await r.pay(did, BROKE)
    assert (failed["state"], failed["failure_code"]) == ("requested", "insufficient_funds")
    paid = await r.pay(did)
    assert (paid["state"], paid["held"], paid["phone_last4"]) == ("held", amount, "3456")
    assert "hold.shop_funded" in await r.kinds(r.owner)

    # The status alone releases nothing: a photo of the part is needed too.
    await advance(r.env, r.owner, r.shop, r.ticket, "received", "diagnosed", "parts_ordered")
    await r.settle_money()
    assert (await r.deposit(did))["release_due_at"] is None
    await add_photo(r.env, r.owner, r.shop, r.ticket, stage="parts")
    await sweeps.sweep(get_sessionmaker(), r.env.settings)
    await r.relogin()
    waiting = await r.deposit(did)
    assert waiting["state"] == "held" and waiting["release_due_at"] and waiting["can_release"]

    clock.advance(timedelta(hours=49))
    await r.settle_money()
    await r.relogin()
    done = await r.deposit(did)
    assert (done["state"], done["released_amount"], done["held"]) == ("released", amount, 0)
    assert await balance(admin_engine, did) == {
        "psp_hold": 0,
        "hold_obligation": 0,
        "psp_fees": amount // 100,
        "psp_clearing": -(amount // 100),
    }
    assert "hold.shop_released" in await r.kinds(r.owner)
    await r.books_are_right()


async def test_cancelled_repair_refunds_and_shop_can_give_back(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    r = await Repair.open(make_env, admin_engine)
    first = await r.ask("completion", 2000)
    await r.pay(first)
    url = f"{r.base}/deposits/{first}/refund"
    part = await r.call("POST", url, r.owner, json={"amount": 500})
    assert part["state"] == "refunding"
    too_much = await r.call("POST", url, r.owner, 409, json={"amount": 2000})
    assert too_much["code"] == "deposit.not_enough_held"
    await r.settle_money()
    assert (await r.deposit(first))["refunded_amount"] == 500

    await advance(r.env, r.owner, r.shop, r.ticket, "received")
    etag = await r.env.client.get(f"{r.base}/tickets/{r.ticket}", headers=auth(r.owner))
    cancel = await r.env.client.post(
        f"{r.base}/tickets/{r.ticket}/transition",
        json={"to": "cancelled", "cancel_reason": "cannot_repair"},
        headers={**auth(r.owner), "If-Match": etag.headers["ETag"]},
    )
    assert cancel.status_code == 200, cancel.text
    await r.settle_money()
    gone = await r.deposit(first)
    assert (gone["state"], gone["refunded_amount"], gone["held"]) == ("refunded", 2000, 0)
    await r.books_are_right()


async def test_a_dispute_freezes_the_money_until_staff_share_it(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    r = await Repair.open(make_env, admin_engine)
    did = await r.ask("completion", 3000)
    await r.pay(did)
    await advance(r.env, r.owner, r.shop, r.ticket, "received", "diagnosed", "repaired")
    case = await r.call(
        "POST",
        f"/v1/me/tickets/{r.ticket}/dispute",
        r.customer,
        201,
        json={
            "reason": "late",
            "wanted": "partial_refund",
            "description": "It is taking too long.",
        },
    )
    frozen = await r.deposit(did)
    assert frozen["state"] == "disputed" and not frozen["can_release"]
    blocked = await r.call("POST", f"/v1/me/deposits/{did}/release", r.customer, 409)
    assert blocked["code"] == "deposit.disputed"
    # A held deposit also stops the customer's account from being erased.
    rights = await r.call("GET", "/v1/me/privacy", r.customer)
    assert "held_deposit" in rights["deletion"]["blockers"]

    # Collection does not release disputed money.
    await advance(r.env, r.owner, r.shop, r.ticket, "tested")
    await add_photo(r.env, r.owner, r.shop, r.ticket)
    await advance(r.env, r.owner, r.shop, r.ticket, "ready")
    await r.call("POST", f"/v1/me/tickets/{r.ticket}/confirm-collection", r.customer)
    await r.settle_money()
    assert (await r.deposit(did))["held"] == 3000

    admin = f"/v1/admin/disputes/{case['id']}"
    early = await r.call("POST", f"{admin}/settlement", r.admin, 409, json={"refund_amount": 0})
    assert early["code"] == "deposit.nothing_to_settle"
    await r.call("POST", f"/v1/me/disputes/{case['id']}/mediation", r.customer)
    await r.call("POST", f"{admin}/claim", r.admin)
    await r.call(
        "POST", f"{admin}/decide", r.admin, json={"outcome": "shared", "note": "Share the delay."}
    )
    await r.settle_money()
    assert (await r.deposit(did))["held"] == 3000  # a decision alone moves nothing
    exceptions = await r.call("GET", "/v1/admin/billing/deposits/exceptions", r.admin)
    assert any(e["dispute_id"] == case["id"] and e["amount"] == 3000 for e in exceptions)

    too_much = {"refund_amount": 3001}
    await r.call("POST", f"{admin}/settlement", r.admin, 422, json=too_much)
    shared = await r.call("POST", f"{admin}/settlement", r.admin, json={"refund_amount": 1000})
    assert shared["can_settle"] is False
    await r.call("POST", f"{admin}/settlement", r.admin, 409, json={"refund_amount": 0})
    await r.settle_money()
    done = await r.deposit(did)
    assert (done["state"], done["refunded_amount"], done["released_amount"]) == (
        "split",
        1000,
        2000,
    )
    await r.books_are_right()


async def test_failed_refunds_wait_for_staff_and_books_reconcile(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    r = await Repair.open(make_env, admin_engine)
    did = await r.ask("completion", 1500)
    await r.pay(did, NO_RETURN)
    await r.call("POST", f"{r.base}/deposits/{did}/refund", r.owner, json={})
    await r.settle_money()
    stuck = await r.deposit(did)
    assert (stuck["state"], stuck["held"]) == ("stuck", 1500)
    assert "hold.shop_problem" in await r.kinds(r.owner)
    rows = await r.call("GET", "/v1/admin/billing/deposits/exceptions", r.admin)
    row = next(e for e in rows if e["deposit_reference"] == stuck["reference"])
    assert (row["kind"], row["transfer_kind"]) == ("failed_transfer", "refund")
    await r.call("POST", f"/v1/admin/billing/transfers/{row['transfer_id']}/retry", r.admin, 204)
    await r.settle_money()  # it fails again, and waits again
    assert (await r.deposit(did))["state"] == "stuck"

    async with admin_engine.connect() as conn:
        found = await conn.execute(
            text(
                "SELECT reference, amount, fee FROM money_transfers "
                "WHERE deposit_id = :d AND kind = 'collect'"
            ),
            {"d": did},
        )
        reference, amount, fee = found.one()
    today = clock.utcnow().date().isoformat()
    head = "reference,type,status,amount,fee,currency\n"
    body = {
        "period_from": today,
        "period_to": today,
        "csv": f"{head}{reference},collect,succeeded,{amount + 1},{fee},RWF\n"
        "MOV-NOBODY,refund,succeeded,10,0,RWF\n",
    }
    run = await r.call("POST", "/v1/admin/billing/reconciliations", r.admin, 201, json=body)
    issues = {(i["reference"], i["issue"]) for i in run["items"]}
    assert {(reference, "amount_mismatch"), ("MOV-NOBODY", "missing_here")} <= issues
    item = run["items"][0]["id"]
    url = f"/v1/admin/billing/reconciliation-items/{item}/resolve"
    await r.call("POST", url, r.admin, json={"note": "Raised with the provider"})
    await r.call("POST", url, r.admin, 409, json={"note": "again"})
    await r.call("POST", "/v1/admin/billing/reconciliations", r.owner, 403, json=body)
    await r.books_are_right()


async def test_other_people_and_the_off_switch(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    r = await Repair.open(make_env, admin_engine)
    did = await r.ask("completion", 1000)
    clock.advance(timedelta(seconds=61))
    stranger = await sign_in(r.env)
    await r.call("POST", f"/v1/me/deposits/{did}/pay", stranger, 404, json={})
    await r.call("POST", f"/v1/me/deposits/{did}/check", stranger, 404)
    await r.call("GET", f"{r.base}/deposits", stranger, 404)
    listed = await r.call("GET", f"{r.base}/deposits", r.owner)
    assert listed["held_total"] == 0 and listed["items"][0]["can_cancel"]
    cancelled = await r.call("POST", f"{r.base}/deposits/{did}/cancel", r.owner)
    assert cancelled["state"] == "cancelled"

    off = await make_env(otp_ip_limit=200)
    clock.advance(timedelta(seconds=61))
    owner = await sign_in(off, r.owner["phone"])
    refused = await off.client.post(
        f"{r.base}/tickets/{r.ticket}/deposits",
        json={"milestone": "completion", "amount": 1000},
        headers={**auth(owner), **key()},
    )
    assert refused.json()["code"] == "deposit.unavailable", refused.text
