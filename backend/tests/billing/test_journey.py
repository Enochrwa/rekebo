"""Sprint 13 end to end: guarantee, invoice, manual payment, ledger, renewal, free month."""

from datetime import timedelta
from uuid import uuid4

import pytest
from app.core import clock
from app.db.session import get_sessionmaker
from app.workers import sweeps
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.conftest import auth, sign_in
from tests.s3 import shop_at, staff_sign_in
from tests.s4 import Worker, at_daytime, guest, headers, opted_in_shop, request_body

pytestmark = pytest.mark.db


def key() -> dict[str, str]:
    return {"Idempotency-Key": uuid4().hex}


async def _settings(env, admin, **over):  # type: ignore[no-untyped-def]
    body = {
        "unlock_enquiries": 1,
        "monthly_guarantee": 1,
        "invoice_due_days": 7,
        "grace_days": 7,
        "momo_pay_code": "*182*8*1*0000#",
        "momo_account_name": "Rekebo",
        **over,
    }
    r = await env.client.put("/v1/admin/billing/settings", json=body, headers=auth(admin))
    assert r.status_code == 200, r.text


async def _overview(env, owner, shop):  # type: ignore[no-untyped-def]
    r = await env.client.get(f"/v1/businesses/{shop['id']}/subscription", headers=auth(owner))
    assert r.status_code == 200, r.text
    return r.json()


async def relogin(env, tokens):  # type: ignore[no-untyped-def]
    clock.advance(timedelta(seconds=31))  # OTP resend cooldown
    return await sign_in(env, tokens["phone"])


async def _own_shop(env, tokens):  # type: ignore[no-untyped-def]
    return tokens, await shop_at(env, tokens, lat=-1.85, lng=29.62, district="NGORORERO")


async def test_guarantee_invoice_payment_and_lapse(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env(request_fanout_size=1, otp_ip_limit=100)
    owner, shop = await opted_in_shop(env, district="KARONGI", lat=-2.07, lng=29.34)
    admin = await staff_sign_in(env, admin_engine, "admin")
    await _settings(env, admin)
    offer = await env.client.put(
        "/v1/admin/billing/plans/plus",
        json={"price": 5000, "is_active": True},
        headers=auth(admin),
    )
    assert offer.status_code == 200, offer.text
    assert [p["code"] for p in (await env.client.get("/v1/plans")).json()] == ["free", "plus"]

    base = f"/v1/businesses/{shop['id']}/invoices"
    early = await env.client.post(
        base, json={"plan_code": "plus"}, headers={**auth(owner), **key()}
    )
    assert early.json()["code"] == "billing.proof_not_met", early.text

    token, _ = await guest(env)
    body = await request_body(env, district="KARONGI")
    made = await env.client.post(
        "/v1/requests", json=body, headers=headers(**{"X-Guest-Token": token})
    )
    assert made.status_code == 201, made.text
    await Worker(env).drain()
    assert (await _overview(env, owner, shop))["proof"]["unlocked"] is True

    once = key()
    first = await env.client.post(base, json={"plan_code": "plus"}, headers={**auth(owner), **once})
    assert first.status_code == 201, first.text
    replay = await env.client.post(
        base, json={"plan_code": "plus"}, headers={**auth(owner), **once}
    )
    assert replay.json()["open_invoice"]["id"] == first.json()["open_invoice"]["id"]
    second = await env.client.post(
        base, json={"plan_code": "plus"}, headers={**auth(owner), **key()}
    )
    assert second.json()["code"] == "billing.invoice_open"
    invoice = first.json()["open_invoice"]
    assert invoice["amount"] == 5000 and invoice["reference"].startswith("RKB-")

    txn = uuid4().hex[:12]
    paid = await env.client.post(
        f"{base}/{invoice['id']}/payment",
        json={"momo_txn_id": txn},
        headers={**auth(owner), **key()},
    )
    assert paid.json()["open_invoice"]["status"] == "submitted", paid.text
    queue = await env.client.get("/v1/admin/billing/invoices", headers=auth(admin))
    assert invoice["id"] in {i["id"] for i in queue.json()}
    confirm = f"/v1/admin/billing/invoices/{invoice['id']}/confirm"
    denied = await env.client.post(confirm, json={"amount_received": 5000}, headers=auth(owner))
    assert denied.status_code == 403
    short = await env.client.post(confirm, json={"amount_received": 4000}, headers=auth(admin))
    assert short.json()["code"] == "billing.amount_mismatch"
    for _ in range(2):  # confirming twice posts once
        ok = await env.client.post(confirm, json={"amount_received": 5000}, headers=auth(admin))
        assert ok.status_code == 204, ok.text

    after = await _overview(env, owner, shop)
    assert after["plan_code"] == "plus" and after["subscription"]["status"] == "active"
    assert after["guarantee_months"][0]["status"] == "pending"
    public = await env.client.get(f"/v1/public/businesses/{shop['slug']}")
    assert public.json()["premium_subdomain"] is True

    async with admin_engine.connect() as conn:
        total = await conn.execute(
            text(
                "SELECT sum(CASE direction WHEN 'debit' THEN amount ELSE -amount END) "
                "FROM ledger_entries"
            )
        )
        assert total.scalar_one() == 0

    # No new enquiry inside the paid month: one free month, once.
    clock.advance(timedelta(days=31))
    await sweeps.sweep(get_sessionmaker(), env.settings)
    await sweeps.sweep(get_sessionmaker(), env.settings)
    owner = await relogin(env, owner)
    credited = await _overview(env, owner, shop)
    assert credited["guarantee_months"][0]["status"] == "credited"
    assert credited["subscription"]["status"] == "active"
    assert credited["open_invoice"] is None  # the free month pushes the renewal out

    # A renewal the owner cancels is not issued again for the same period.
    clock.advance(timedelta(days=25))
    await sweeps.sweep(get_sessionmaker(), env.settings)
    owner = await relogin(env, owner)
    renewal = (await _overview(env, owner, shop))["open_invoice"]
    assert renewal and renewal["status"] == "open"
    await env.client.post(f"{base}/{renewal['id']}/cancel", headers=auth(owner))
    await sweeps.sweep(get_sessionmaker(), env.settings)
    assert (await _overview(env, owner, shop))["open_invoice"] is None

    # A submitted payment keeps the plan however long the check takes.
    again = await env.client.post(
        base, json={"plan_code": "plus"}, headers={**auth(owner), **key()}
    )
    late = again.json()["open_invoice"]["id"]
    await env.client.post(
        f"{base}/{late}/payment",
        json={"momo_txn_id": uuid4().hex[:12]},
        headers={**auth(owner), **key()},
    )
    clock.advance(timedelta(days=20))
    await sweeps.sweep(get_sessionmaker(), env.settings)
    owner = await relogin(env, owner)
    assert (await _overview(env, owner, shop))["plan_code"] == "plus"
    admin = await relogin(env, admin)
    no = await env.client.post(
        f"/v1/admin/billing/invoices/{late}/reject",
        json={"reason": "not_found"},
        headers=auth(admin),
    )
    assert no.status_code == 204, no.text

    # Unpaid past the grace period: back to free.
    await sweeps.sweep(get_sessionmaker(), env.settings)
    owner = await relogin(env, owner)
    ended = await _overview(env, owner, shop)
    assert ended["plan_code"] == "free" and ended["subscription"]["status"] == "ended"
    assert ended["open_invoice"] is None


async def test_rejection_txn_reuse_cancel_and_pilot_notice(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    at_daytime()
    env = await make_env(request_fanout_size=1, otp_ip_limit=100)
    owner, shop = await opted_in_shop(env, district="NGORORERO", lat=-1.86, lng=29.63)
    other, rival = await opted_in_shop(env, district="NGORORERO", lat=-1.87, lng=29.64)
    admin = await staff_sign_in(env, admin_engine, "admin")
    await _settings(env, admin, unlock_enquiries=0)
    await env.client.put(
        "/v1/admin/billing/plans/plus",
        json={"price": 5000, "is_active": True},
        headers=auth(admin),
    )

    async def invoice_for(tokens, s):  # type: ignore[no-untyped-def]
        r = await env.client.post(
            f"/v1/businesses/{s['id']}/invoices",
            json={"plan_code": "plus"},
            headers={**auth(tokens), **key()},
        )
        assert r.status_code == 201, r.text
        return r.json()["open_invoice"]["id"]

    async def pay(tokens, s, invoice_id, txn):  # type: ignore[no-untyped-def]
        return await env.client.post(
            f"/v1/businesses/{s['id']}/invoices/{invoice_id}/payment",
            json={"momo_txn_id": txn},
            headers={**auth(tokens), **key()},
        )

    mine, theirs = await invoice_for(owner, shop), await invoice_for(other, rival)
    txn = uuid4().hex[:12]
    assert (await pay(owner, shop, mine, txn)).status_code == 200
    # Nobody decides a payment for a shop they belong to.
    _, own = await _own_shop(env, admin)
    own_invoice = await invoice_for(admin, own)
    assert (await pay(admin, own, own_invoice, uuid4().hex[:12])).status_code == 200
    selfish = await env.client.post(
        f"/v1/admin/billing/invoices/{own_invoice}/confirm",
        json={"amount_received": 5000},
        headers=auth(admin),
    )
    assert selfish.json()["code"] == "billing.own_shop", selfish.text
    assert (await pay(other, rival, theirs, txn)).json()["code"] == "billing.txn_used"
    # another shop's invoice is invisible through your own URL
    assert (await pay(other, rival, mine, uuid4().hex[:12])).status_code == 404
    cancel = await env.client.post(
        f"/v1/businesses/{shop['id']}/invoices/{mine}/cancel", headers=auth(owner)
    )
    assert cancel.json()["code"] == "billing.invoice_state"
    rejected = await env.client.post(
        f"/v1/admin/billing/invoices/{mine}/reject",
        json={"reason": "not_found"},
        headers=auth(admin),
    )
    assert rejected.status_code == 204, rejected.text
    view = await _overview(env, owner, shop)
    assert view["open_invoice"]["reject_reason"] == "not_found"
    cancel = await env.client.post(
        f"/v1/businesses/{shop['id']}/invoices/{mine}/cancel", headers=auth(owner)
    )
    assert cancel.json()["open_invoice"] is None

    # Pilot shops get notice; an unproven one is never pushed onto the rationed plan.
    await _settings(env, admin, unlock_enquiries=5)
    newcomer, fresh = await opted_in_shop(env, district="NGORORERO", lat=-1.88, lng=29.65)
    admin = await relogin(env, admin)
    url = f"/v1/admin/billing/shops/{fresh['id']}/end-pilot"
    short = await env.client.post(url, json={"notice_days": 1}, headers=auth(admin))
    assert short.status_code == 422
    given = await env.client.post(url, json={"notice_days": 14}, headers=auth(admin))
    assert given.status_code == 204, given.text
    clock.advance(timedelta(days=15))
    await sweeps.sweep(get_sessionmaker(), env.settings)
    newcomer = await relogin(env, newcomer)
    assert (await _overview(env, newcomer, fresh))["plan_code"] == "pilot"
    await _settings(env, await relogin(env, admin), unlock_enquiries=0)
    await sweeps.sweep(get_sessionmaker(), env.settings)
    assert (await _overview(env, newcomer, fresh))["plan_code"] == "free"


async def test_ledger_refuses_unbalanced_or_edited_entries(migrated, admin_engine) -> None:  # type: ignore[no-untyped-def]
    insert = text(
        "WITH a AS (INSERT INTO ledger_accounts (id, owner_type, code, kind, currency) "
        "VALUES (gen_random_uuid(), 'platform', :code, 'asset', 'RWF') RETURNING id) "
        "INSERT INTO ledger_entries (id, txn_id, account_id, direction, amount, currency, ref_type, "
        "ref_id, at) SELECT gen_random_uuid(), gen_random_uuid(), id, 'debit', 10, 'RWF', 'test', "
        "gen_random_uuid(), now() FROM a"
    )
    with pytest.raises(DBAPIError, match="does not balance"):
        async with admin_engine.begin() as conn:
            await conn.execute(insert, {"code": f"t{uuid4().hex[:8]}"})
    with pytest.raises(DBAPIError, match=r"append-only|permission denied"):
        async with admin_engine.begin() as conn:
            await conn.execute(text("UPDATE ledger_entries SET amount = amount + 1"))
