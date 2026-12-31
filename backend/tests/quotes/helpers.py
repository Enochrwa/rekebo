"""Sprint 5 test helpers: a request fanned out to N shops, and quote bodies."""

import random
import uuid

from tests.conftest import Env, auth
from tests.s4 import Worker, at_daytime, guest, headers, opted_in_shop, request_body


def line(kind: str = "labour", amount: int = 15000, **over: object) -> dict:  # type: ignore[type-arg]
    base: dict = {  # type: ignore[type-arg]
        "kind": kind,
        "description": "Screen replacement" if kind != "labour" else "Labour: fit screen",
        "quantity": 1,
        "unit_amount": amount,
    }
    if kind == "part":
        base["part_grade"] = "oem"
    return {**base, **over}


def quote_body(request_id: str, *, total_part: int = 30000, **over: object) -> dict:  # type: ignore[type-arg]
    return {
        "request_id": request_id,
        "lines": [line("labour", 5000), line("part", total_part)],
        "warranty_days": 30,
        "turnaround_hours": 24,
        "valid_days": 3,
        **over,
    }


def idem() -> dict[str, str]:
    return {"Idempotency-Key": uuid.uuid4().hex}


async def matched_request(env: Env, shops: int = 3):  # type: ignore[no-untyped-def]
    """A guest request that reached `shops` opted-in shops. Returns the pieces tests need."""
    at_daytime()
    # The database is shared and never emptied: a spot of its own keeps shops left by earlier
    # tests from being nearer than the ones made here and taking their places in the fan-out.
    lat = -1.70 + random.uniform(-0.04, 0.04)
    lng = 29.26 + random.uniform(-0.04, 0.04)
    owners = [
        await opted_in_shop(env, district="RUBAVU", lat=lat - i / 100_000, lng=lng)
        for i in range(shops)
    ]
    token, phone = await guest(env)
    body = await request_body(env, district="RUBAVU", lat=lat, lng=lng, share_phone=True)
    r = await env.client.post(
        "/v1/requests", json=body, headers=headers(**{"X-Guest-Token": token})
    )
    assert r.status_code == 201, r.text
    worker = Worker(env)
    await worker.drain()
    return owners, token, phone, r.json(), worker


async def send_quote(env: Env, tokens: dict, shop: dict, request_id: str, **over: object) -> dict:  # type: ignore[type-arg]
    base = f"/v1/businesses/{shop['id']}/quotes"
    created = await env.client.post(
        base, json=quote_body(request_id, **over), headers={**auth(tokens), **idem()}
    )
    assert created.status_code == 201, created.text
    sent = await env.client.post(
        f"{base}/{created.json()['id']}/send",
        headers={**auth(tokens), **idem(), "If-Match": created.headers["ETag"]},
    )
    assert sent.status_code == 200, sent.text
    return sent.json()
