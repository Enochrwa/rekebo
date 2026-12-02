import os
import random
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

os.environ.setdefault("APP_ENV", "test")
TEST_MIGRATOR_URL = os.environ.get("TEST_MIGRATOR_DATABASE_URL")
TEST_APP_URL = os.environ.get("TEST_DATABASE_URL")
if TEST_APP_URL:
    os.environ["DATABASE_URL"] = TEST_APP_URL  # the app under test uses the isolated test DB

from app.core import clock
from app.core.channels import ChannelRegistry
from app.core.config import Settings
from app.integrations.console import MemoryChannel
from app.main import create_app


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if TEST_MIGRATOR_URL and TEST_APP_URL:
        return
    skip = pytest.mark.skip(reason="TEST_DATABASE_URL / TEST_MIGRATOR_DATABASE_URL not set")
    for item in items:
        if "db" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
async def migrator_engine() -> AsyncIterator[AsyncEngine]:
    assert TEST_MIGRATOR_URL
    engine = create_async_engine(TEST_MIGRATOR_URL)
    yield engine
    await engine.dispose()


@pytest.fixture
async def app_engine() -> AsyncIterator[AsyncEngine]:
    assert TEST_APP_URL
    engine = create_async_engine(TEST_APP_URL)
    yield engine
    await engine.dispose()


@pytest.fixture
async def migrated(migrator_engine: AsyncEngine) -> AsyncEngine:
    """Run alembic upgrade head against the test database (idempotent)."""
    import asyncio

    env = {**os.environ, "ALEMBIC_DATABASE_URL": TEST_MIGRATOR_URL or ""}
    proc = await asyncio.create_subprocess_exec(
        "alembic", "upgrade", "head", env=env, stderr=asyncio.subprocess.PIPE
    )
    _, err = await proc.communicate()
    assert proc.returncode == 0, err.decode()
    async with migrator_engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    return migrator_engine


@pytest.fixture(autouse=True)
def _reset_clock() -> None:
    clock.reset()


@dataclass
class Env:
    client: httpx.AsyncClient
    channel: MemoryChannel
    settings: Settings

    def new_phone(self) -> str:
        return f"+25078{random.randint(1000000, 9999999)}"


ConsentBody = [{"purpose": "terms", "version": 1}, {"purpose": "privacy", "version": 1}]


@pytest.fixture
async def make_env(migrated: AsyncEngine) -> AsyncIterator[Callable[..., Awaitable[Env]]]:
    """Factory: an app wired to the test DB with an in-memory OTP channel and a unique client IP
    (so per-IP throttles never leak between tests). Pass Settings overrides as kwargs."""
    opened: list[httpx.AsyncClient] = []

    async def factory(**overrides: object) -> Env:
        settings = Settings(app_env="test", **overrides)  # type: ignore[arg-type]
        channel = MemoryChannel()
        registry = ChannelRegistry()
        registry.register(channel)
        app = create_app(settings, channels=registry)
        ip = f"10.{random.randint(0, 255)}.{random.randint(0, 255)}.{random.randint(1, 254)}"
        transport = httpx.ASGITransport(app=app, client=(ip, 50000))
        c = httpx.AsyncClient(transport=transport, base_url="http://test")
        opened.append(c)
        return Env(client=c, channel=channel, settings=settings)

    yield factory
    for c in opened:
        await c.aclose()


async def sign_in(env: Env, phone: str | None = None, *, client_id: str = "mobile/1.0.0") -> dict:  # type: ignore[type-arg]
    """Full OTP login for a (new) user; returns the verify response JSON + the phone."""
    phone = phone or env.new_phone()
    r = await env.client.post("/v1/auth/otp/request", json={"phone": phone})
    assert r.status_code == 202, r.text
    r = await env.client.post(
        "/v1/auth/otp/verify",
        json={
            "phone": phone,
            "code": env.channel.last_code(),
            "consents": ConsentBody,
            "age_confirmed": True,
        },
        headers={"X-Client": client_id},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    body["phone"] = phone
    return body  # type: ignore[no-any-return]
