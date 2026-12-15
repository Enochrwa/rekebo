"""Two people act on one request at the same moment: the loser gets a clear 409, never a 500,
and no open quote is left behind on an approved request.

`_meet` holds each racer right after it has read the request's status, until the other has done
the same (or clearly cannot, because it is waiting for the lock). That makes the race happen on
every run instead of once in a while."""

import asyncio
import contextlib
from typing import Any

import pytest
from app.modules.requests import service as requests
from sqlalchemy import text

from tests.conftest import auth
from tests.quotes.helpers import idem, matched_request, send_quote

pytestmark = pytest.mark.db


def _meet(monkeypatch: pytest.MonkeyPatch, name: str, parties: int = 2) -> None:
    real = getattr(requests, name)
    arrived = 0
    everyone = asyncio.Event()

    async def held(*args: Any, **kwargs: Any) -> Any:
        nonlocal arrived
        result = await real(*args, **kwargs)
        arrived += 1
        if arrived >= parties:
            everyone.set()
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(everyone.wait(), 0.7)
        return result

    monkeypatch.setattr(requests, name, held)


async def _statuses(admin_engine: Any, request_id: str) -> list[str]:
    async with admin_engine.connect() as conn:
        rows = await conn.execute(
            text("SELECT status FROM quotes WHERE request_id = :r ORDER BY status"),
            {"r": request_id},
        )
        return [row[0] for row in rows]


async def test_two_approvals_at_once(make_env, admin_engine, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    owners, token, _, created, _ = await matched_request(env, shops=2)
    sent = [await send_quote(env, t, s, created["id"]) for t, s in owners]
    _meet(monkeypatch, "facts")

    results = await asyncio.gather(
        *(
            env.client.post(
                f"/v1/quotes/{q['id']}/approve",
                headers={"X-Guest-Token": token, **idem(), "If-Match": q["etag"]},
            )
            for q in sent
        )
    )
    assert sorted(r.status_code for r in results) == [200, 409], [r.text for r in results]
    assert await _statuses(admin_engine, created["id"]) == ["approved", "not_chosen"]


async def test_revision_sent_while_customer_approves(make_env, admin_engine, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    owners, token, _, created, _ = await matched_request(env, shops=1)
    tokens, shop = owners[0]
    first = await send_quote(env, tokens, shop, created["id"])
    base = f"/v1/businesses/{shop['id']}/quotes"
    rev = await env.client.post(f"{base}/{first['id']}/revise", headers={**auth(tokens), **idem()})
    assert rev.status_code == 201, rev.text
    _meet(monkeypatch, "facts")
    _meet(monkeypatch, "shop_facts", parties=1)

    approve, send = await asyncio.gather(
        env.client.post(
            f"/v1/quotes/{first['id']}/approve",
            headers={"X-Guest-Token": token, **idem(), "If-Match": first["etag"]},
        ),
        env.client.post(
            f"{base}/{rev.json()['id']}/send",
            headers={**auth(tokens), **idem(), "If-Match": rev.headers["ETag"]},
        ),
    )
    assert sorted([approve.status_code, send.status_code]) == [200, 409], (approve.text, send.text)
    statuses = await _statuses(admin_engine, created["id"])
    assert statuses in (["approved", "draft"], ["sent", "superseded"]), statuses


async def test_cancel_while_approving(make_env, admin_engine, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    owners, token, _, created, _ = await matched_request(env, shops=1)
    tokens, shop = owners[0]
    quote = await send_quote(env, tokens, shop, created["id"])
    _meet(monkeypatch, "facts")

    approve, cancel = await asyncio.gather(
        env.client.post(
            f"/v1/quotes/{quote['id']}/approve",
            headers={"X-Guest-Token": token, **idem(), "If-Match": quote["etag"]},
        ),
        env.client.post(
            f"/v1/public/requests/track/{created['track_token']}/cancel",
            headers={"X-Guest-Token": token, **idem()},
        ),
    )
    codes = [approve.status_code, cancel.status_code]
    assert sorted(c // 100 for c in codes) == [2, 4], (approve.text, cancel.text)
    async with admin_engine.connect() as conn:
        status = (
            await conn.execute(
                text("SELECT status FROM requests WHERE id = :r"), {"r": created["id"]}
            )
        ).scalar_one()
    snapshot_won = approve.status_code == 200
    assert status == ("approved" if snapshot_won else "cancelled")


async def test_a_wildcard_if_match_cannot_approve_unseen_content(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    owners, token, _, created, _ = await matched_request(env, shops=1)
    quote = await send_quote(env, *owners[0], created["id"])
    for action in ("approve", "decline"):
        r = await env.client.post(
            f"/v1/quotes/{quote['id']}/{action}",
            headers={"X-Guest-Token": token, **idem(), "If-Match": "*"},
        )
        assert r.status_code == 412, r.text
