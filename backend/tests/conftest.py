import asyncio
import os
import random
import subprocess
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import httpx
import pytest
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

os.environ.setdefault("APP_ENV", "test")
TEST_MIGRATOR_URL = os.environ.get("TEST_MIGRATOR_DATABASE_URL")
TEST_APP_URL = os.environ.get("TEST_DATABASE_URL")


def _database_for(url: str, worker: str) -> str:
    """The same server and role, but this pytest-xdist worker's own database (S25-09)."""
    parsed = make_url(url)
    return parsed.set(database=f"{parsed.database}_{worker}").render_as_string(hide_password=False)


_WORKER = os.environ.get("PYTEST_XDIST_WORKER")
if _WORKER and TEST_APP_URL and TEST_MIGRATOR_URL:
    TEST_APP_URL = _database_for(TEST_APP_URL, _WORKER)
    TEST_MIGRATOR_URL = _database_for(TEST_MIGRATOR_URL, _WORKER)
    os.environ["TEST_DATABASE_URL"] = TEST_APP_URL
    os.environ["TEST_MIGRATOR_DATABASE_URL"] = TEST_MIGRATOR_URL
if TEST_APP_URL:
    os.environ["DATABASE_URL"] = TEST_APP_URL  # the app under test uses the isolated test DB

from app.core import clock
from app.core.channels import ChannelRegistry
from app.core.config import Settings
from app.integrations.console import MemoryChannel
from app.integrations.scanner import FlaggingScanner
from app.integrations.storage.local import LocalStorage
from app.main import create_app


def _upgrade_to_head(url: str) -> None:
    env = {**os.environ, "ALEMBIC_DATABASE_URL": url}
    proc = subprocess.run(["alembic", "upgrade", "head"], env=env, capture_output=True, check=False)  # noqa: S607
    assert proc.returncode == 0, proc.stderr.decode()


async def _copy_database(url: str, worker: str) -> None:
    """A fresh copy of the migrated test database: much quicker than migrating each one."""
    parsed = make_url(url)
    server = create_async_engine(parsed.set(database="postgres"), isolation_level="AUTOCOMMIT")
    name = f"{parsed.database}_{worker}"
    async with server.connect() as conn:
        await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        await conn.execute(text(f'CREATE DATABASE "{name}" TEMPLATE "{parsed.database}"'))
    await server.dispose()


_template_ready = False


@pytest.hookimpl(optionalhook=True)
def pytest_configure_node(node: Any) -> None:
    """Runs in the pytest-xdist controller before each worker starts."""
    global _template_ready
    if not (TEST_MIGRATOR_URL and TEST_APP_URL):
        return
    if not _template_ready:
        _upgrade_to_head(TEST_MIGRATOR_URL)
        _template_ready = True
    asyncio.run(_copy_database(TEST_MIGRATOR_URL, node.gateway.id))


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
async def admin_engine(migrated: AsyncEngine) -> AsyncIterator[AsyncEngine]:
    """`rekebo_admin` (BYPASSRLS): the identity ops/admin tooling uses. The migrator is the table
    owner but FORCE RLS applies to it, so tests that poke tenant rows directly use this role."""
    assert TEST_APP_URL
    url = os.environ.get("TEST_ADMIN_DATABASE_URL") or TEST_APP_URL.replace(
        "rekebo_app", "rekebo_admin"
    )
    engine = create_async_engine(url)
    yield engine
    await engine.dispose()


@pytest.fixture(scope="session")
def _schema_at_head() -> None:
    """Run `alembic upgrade head` once per test process. Starting it for every test cost about a
    second each, which was most of the database test run."""
    _upgrade_to_head(TEST_MIGRATOR_URL or "")


@pytest.fixture
async def migrated(_schema_at_head: None, migrator_engine: AsyncEngine) -> AsyncEngine:
    """The test database at the newest revision."""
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
    storage: LocalStorage

    def new_phone(self) -> str:
        return f"+25078{random.randint(1000000, 9999999)}"


ConsentBody = [{"purpose": "terms", "version": 1}, {"purpose": "privacy", "version": 1}]


@pytest.fixture
async def make_env(
    migrated: AsyncEngine, tmp_path_factory: pytest.TempPathFactory
) -> AsyncIterator[Callable[..., Awaitable[Env]]]:
    """Factory: an app wired to the test DB with an in-memory OTP channel and a unique client IP
    (so per-IP throttles never leak between tests). Pass Settings overrides as kwargs."""
    opened: list[httpx.AsyncClient] = []

    async def factory(**overrides: object) -> Env:
        overrides.setdefault("storage_local_dir", str(tmp_path_factory.mktemp("storage")))
        # One test client makes far more calls a minute than a person; tests/security covers limits.
        overrides.setdefault("rate_limit_enabled", False)
        settings = Settings(app_env="test", **overrides)  # type: ignore[arg-type]
        channel = MemoryChannel()
        registry = ChannelRegistry()
        registry.register(channel)
        app = create_app(settings, channels=registry, scanner=FlaggingScanner())
        storage = app.state.media.storage
        ip = f"10.{random.randint(0, 255)}.{random.randint(0, 255)}.{random.randint(1, 254)}"
        transport = httpx.ASGITransport(app=app, client=(ip, 50000))
        c = httpx.AsyncClient(transport=transport, base_url="http://test")
        opened.append(c)
        return Env(client=c, channel=channel, settings=settings, storage=storage)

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


# ---- images & shops -------------------------------------------------------------------------


def make_image(
    size: tuple[int, int] = (1600, 1200),
    fmt: str = "JPEG",
    *,
    gps: bool = False,
    orientation: int | None = None,
    color: tuple[int, ...] = (200, 40, 40),
    mode: str = "RGB",
) -> bytes:
    """A real image; with `gps=True` it carries GPS coordinates + camera make in EXIF."""
    import io

    from PIL import Image

    img = Image.new(mode, size, color)
    buf = io.BytesIO()
    kwargs: dict[str, object] = {}
    if fmt == "JPEG" and (gps or orientation):
        exif = Image.Exif()
        if gps:
            ifd = exif.get_ifd(0x8825)
            ifd[1], ifd[2], ifd[3], ifd[4] = "S", (1.0, 56.0, 0.0), "E", (30.0, 3.0, 0.0)
            exif[0x010F] = "TestCam"
        if orientation:
            exif[0x0112] = orientation
        kwargs["exif"] = exif
    img.save(buf, format=fmt, **kwargs)
    return buf.getvalue()


def auth(tokens: dict) -> dict[str, str]:  # type: ignore[type-arg]
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def upload(
    env: Env,
    tokens: dict,  # type: ignore[type-arg]
    *,
    purpose: str = "shop_photo",
    data: bytes | None = None,
    content_type: str = "image/jpeg",
) -> dict:  # type: ignore[type-arg]
    """create -> PUT to the presigned URL -> complete. Returns the MediaOut JSON."""
    data = data if data is not None else make_image(gps=True)
    r = await env.client.post(
        "/v1/media",
        json={"purpose": purpose, "content_type": content_type, "size_bytes": len(data)},
        headers=auth(tokens),
    )
    assert r.status_code == 201, r.text
    target = r.json()["upload"]
    put = await env.client.put(target["url"], content=data, headers=target["headers"])
    assert put.status_code == 200, put.text
    done = await env.client.post(f"/v1/media/{r.json()['id']}/complete", headers=auth(tokens))
    assert done.status_code == 200, done.text
    return done.json()  # type: ignore[no-any-return]


async def lookups(env: Env) -> dict:  # type: ignore[type-arg]
    areas = (
        await env.client.get("/v1/admin-areas", params={"level": "district", "lang": "en"})
    ).json()
    cats = (await env.client.get("/v1/categories", params={"lang": "en"})).json()
    return {
        "district": next(a for a in areas if a["code"].endswith("GASABO")),
        "areas": areas,
        "cats": cats,
    }


def new_slug() -> str:
    return "shop-" + "".join(random.choices("abcdefghjkmnpqrstvwxyz23456789", k=10))


async def create_shop(env: Env, tokens: dict, **over: object) -> dict:  # type: ignore[type-arg]
    lk = await lookups(env)
    body: dict[str, object] = {
        "name": "Mugisha Phone Repair",
        "slug": new_slug(),
        "lang": "rw",
        "admin_area_id": lk["district"]["id"],
        "category_ids": [lk["cats"][0]["id"]],
        "contact_phone": "0788123456",
        "location": {"lat": -1.9441, "lng": 30.0619},
        **over,
    }
    r = await env.client.post("/v1/businesses", json=body, headers=auth(tokens))
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


async def set_plan(admin_engine, business_id: str, code: str) -> None:  # type: ignore[no-untyped-def]
    """Put a shop on a named plan (ops action; the app role cannot do this)."""
    from sqlalchemy import text

    async with admin_engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE businesses SET plan_id = (SELECT id FROM plans WHERE code = :c) WHERE id = :b"
            ),
            {"c": code, "b": business_id},
        )
