"""Dramatiq consumers (ADR-0014). Retries live in the outbox, so `max_retries=0`."""

import threading
from contextlib import suppress
from typing import Any
from uuid import UUID

import dramatiq
from dramatiq.brokers.redis import RedisBroker
from dramatiq.middleware.asyncio import AsyncIO

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.workers import dispatcher, health
from app.workers.handlers import build_deps, build_registry

HEARTBEAT_SECONDS = 10.0


class Heartbeat(dramatiq.Middleware):
    """Marks a consumer as alive while it runs and can reach Redis (see `workers.health`)."""

    def __init__(self) -> None:
        self._stop = threading.Event()

    def after_worker_boot(self, broker: Any, worker: Any) -> None:
        def run() -> None:
            while not self._stop.is_set():
                with suppress(Exception):  # Redis down: stop beating, keep the thread
                    broker.client.ping()
                    health.beat()
                self._stop.wait(HEARTBEAT_SECONDS)

        threading.Thread(target=run, daemon=True, name="heartbeat").start()

    def before_worker_shutdown(self, broker: Any, worker: Any) -> None:
        self._stop.set()


_settings = get_settings()
broker = RedisBroker(url=_settings.redis_url)  # type: ignore[no-untyped-call]
broker.add_middleware(AsyncIO())
broker.add_middleware(Heartbeat())
dramatiq.set_broker(broker)
_registry = build_registry(build_deps(_settings))


@dramatiq.actor(max_retries=0, time_limit=60_000)
async def process_event(event_id: str) -> None:
    await dispatcher.process(get_sessionmaker(), _registry, UUID(event_id))
