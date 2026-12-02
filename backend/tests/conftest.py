import os
from collections.abc import AsyncIterator

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

os.environ.setdefault("APP_ENV", "test")

from app.main import create_app

TEST_MIGRATOR_URL = os.environ.get("TEST_MIGRATOR_DATABASE_URL")
TEST_APP_URL = os.environ.get("TEST_DATABASE_URL")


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
