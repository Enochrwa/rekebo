"""Helpers for the Sprint 4 tests: shops that opted in, guests, and an in-process worker."""

import uuid
from datetime import UTC, datetime, timedelta

from app.core import clock
from app.core.channels import ChannelRegistry
from app.db.session import get_sessionmaker
from app.integrations.console import MemoryChannel
from app.integrations.push import MemoryPushGateway
from app.workers import dispatcher
from app.workers.handlers import build_deps, build_registry

from tests.conftest import Env, auth, sign_in
from tests.s3 import category_id, shop_at

# 10:00 in Kigali: outside quiet hours, so tests do not depend on when they run.
DAYTIME = datetime(2027, 2, 3, 8, 0, tzinfo=UTC)


def at_daytime() -> None:
    clock.advance(DAYTIME - clock.utcnow())


class Worker:
    def __init__(self, env: Env, **channels: MemoryChannel) -> None:
        registry = ChannelRegistry()
        self.channels = channels or {"console": MemoryChannel()}
        for channel in self.channels.values():
            registry.register(channel)
        self.push = MemoryPushGateway()
        self.deps = build_deps(env.settings, registry, self.push)
        self.handlers = build_registry(self.deps)

    async def drain(self) -> int:
        return await dispatcher.drain(get_sessionmaker(), self.handlers)

    @property
    def sent(self) -> list:  # type: ignore[type-arg]
        return [m for c in self.channels.values() for m in c.sent]


async def opted_in_shop(env: Env, *, district: str, lat: float, lng: float) -> tuple[dict, dict]:  # type: ignore[type-arg]
    tokens = await sign_in(env)
    phones = await category_id(env, "smartphones")
    shop = await shop_at(env, tokens, lat=lat, lng=lng, district=district, category_ids=[phones])
    r = await env.client.put(
        "/v1/me/notification-preferences",
        json={"opted_in": ["whatsapp", "sms"]},
        headers=auth(tokens),
    )
    assert r.status_code == 200, r.text
    return tokens, shop


async def guest(env: Env, phone: str | None = None) -> tuple[str, str]:
    phone = phone or env.new_phone()
    r = await env.client.post("/v1/guest/otp", json={"phone": phone})
    assert r.status_code == 202, r.text
    r = await env.client.post(
        "/v1/guest/verify", json={"phone": phone, "code": env.channel.last_code()}
    )
    assert r.status_code == 200, r.text
    clock.advance(timedelta(seconds=31))
    return r.json()["guest_token"], phone


async def request_body(env: Env, *, district: str, **over: object) -> dict:  # type: ignore[type-arg]
    areas = (
        await env.client.get("/v1/admin-areas", params={"level": "district", "lang": "en"})
    ).json()
    return {
        "category_id": await category_id(env, "smartphones"),
        "district_id": next(a["id"] for a in areas if a["code"].endswith(district)),
        "description": "My phone screen is cracked and the touch is dead",
        "fault_code": "screen_broken",
        "accept_terms": True,
        "notify_channels": ["whatsapp"],
        **over,
    }


def headers(**extra: str) -> dict[str, str]:
    return {"Idempotency-Key": uuid.uuid4().hex, **extra}
