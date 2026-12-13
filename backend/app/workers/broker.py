"""Dramatiq consumers (ADR-0014). Retries live in the outbox, so `max_retries=0`."""

from uuid import UUID

import dramatiq
from dramatiq.brokers.redis import RedisBroker
from dramatiq.middleware.asyncio import AsyncIO

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.workers import dispatcher
from app.workers.handlers import build_deps, build_registry

_settings = get_settings()
broker = RedisBroker(url=_settings.redis_url)  # type: ignore[no-untyped-call]
broker.add_middleware(AsyncIO())
dramatiq.set_broker(broker)
_registry = build_registry(build_deps(_settings))


@dramatiq.actor(max_retries=0, time_limit=60_000)
async def process_event(event_id: str) -> None:
    await dispatcher.process(get_sessionmaker(), _registry, UUID(event_id))
