"""`python -m app.workers.runner`: the outbox dispatcher.

`JOBS_BACKEND=inline` runs handlers in this process. `dramatiq` only publishes event ids to
Redis; start consumers with `dramatiq app.workers.broker`."""

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress
from uuid import UUID

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.core.payments import PaymentProvider
from app.db.replica import BEAT
from app.db.session import get_sessionmaker
from app.integrations.payments import build_payment_provider
from app.workers import dispatcher, health
from app.workers import payments as collection
from app.workers.handlers import build_deps, build_registry
from app.workers.sweeps import sweep

log = structlog.get_logger()
SWEEP_EVERY_SECONDS = 3600.0
HEARTBEAT_SECONDS = 5.0
PAYMENT_POLL_SECONDS = 10.0  # open payments are checked far more often than the hourly sweep

Publish = Callable[[UUID], Awaitable[None]]


async def run(
    settings: Settings,
    sessions: async_sessionmaker[AsyncSession],
    registry: dispatcher.HandlerRegistry,
    *,
    publish: Publish | None = None,
    stop: asyncio.Event | None = None,
    payments: PaymentProvider | None = None,
) -> None:
    stop = stop or asyncio.Event()
    loop = asyncio.get_running_loop()
    next_sweep = next_payment_poll = next_beat = loop.time()
    while not stop.is_set():
        worked = 0
        try:
            if loop.time() >= next_beat:
                next_beat = loop.time() + HEARTBEAT_SECONDS
                async with sessions() as session, session.begin():
                    await session.execute(text(BEAT))
                health.beat()  # only after the database answered
            if loop.time() >= next_sweep:
                next_sweep = loop.time() + SWEEP_EVERY_SECONDS
                await sweep(sessions, settings)
            if payments and loop.time() >= next_payment_poll:
                next_payment_poll = loop.time() + PAYMENT_POLL_SECONDS
                await collection.poll(sessions, payments)
            for event_id in await dispatcher.claim(sessions):
                worked += 1
                if publish:
                    await publish(event_id)
                else:
                    await dispatcher.process(sessions, registry, event_id)
        except Exception as exc:  # the loop must survive a database or Redis blip
            log.error("dispatcher_error", exc_type=type(exc).__name__)
        if not worked:
            with suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), settings.jobs_poll_seconds)


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, json_output=settings.app_env != "local")
    publish: Publish | None = None
    if settings.jobs_backend == "dramatiq":
        from app.workers.broker import process_event

        async def send(event_id: UUID) -> None:
            await asyncio.to_thread(process_event.send, str(event_id))

        publish = send
    registry = build_registry(build_deps(settings))
    await run(
        settings,
        get_sessionmaker(),
        registry,
        publish=publish,
        payments=build_payment_provider(settings),
    )


if __name__ == "__main__":
    asyncio.run(main())
