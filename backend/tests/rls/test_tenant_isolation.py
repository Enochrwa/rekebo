"""Tenant isolation, proven at the database layer (ADR-0003).

The generator discovers every table with a `business_id` column from the catalog and runs the same
attack set against it as the unprivileged application role. A new tenant table with no seed data
here fails the 'every table has rows for both tenants' check, so isolation can never be forgotten.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from uuid import UUID

import pytest
from app.db.rls import set_rls_context
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from tests.conftest import auth, create_shop, lookups, make_image, sign_in, upload

pytestmark = pytest.mark.db


@dataclass
class World:
    ua: UUID
    ub: UUID
    a: UUID
    b: UUID
    tables: list[str]
    public_read: set[str]


@pytest.fixture
async def world(make_env, admin_engine: AsyncEngine) -> World:  # type: ignore[no-untyped-def]
    env = await make_env()
    lk = await lookups(env)
    shops, users = [], []
    for _ in range(2):
        t = await sign_in(env)
        photo = await upload(env, t, purpose="shop_photo", data=make_image((200, 200)))
        shop = await create_shop(
            env,
            t,
            photo_media_ids=[photo["id"]],
            hours=[{"weekday": 0, "opens": "08:00", "closes": "17:00"}],
        )
        inv = await env.client.post(
            f"/v1/businesses/{shop['id']}/invitations",
            json={"phone": env.new_phone(), "role": "cashier"},
            headers=auth(t),
        )
        assert inv.status_code == 201
        shops.append(UUID(shop["id"]))
        users.append(UUID((await env.client.get("/v1/me", headers=auth(t))).json()["id"]))
    _ = lk
    async with admin_engine.connect() as conn:
        tables = (
            (
                await conn.execute(
                    text(
                        "SELECT c.relname FROM pg_class c JOIN pg_attribute a ON a.attrelid = c.oid "
                        "JOIN pg_namespace n ON n.oid = c.relnamespace "
                        "WHERE n.nspname='public' AND c.relkind='r' AND a.attname='business_id' AND NOT a.attisdropped "
                        "AND c.relname <> 'rls_probe' ORDER BY 1"
                    )
                )
            )
            .scalars()
            .all()
        )
        public = set(
            (
                await conn.execute(
                    text(
                        "SELECT tablename FROM pg_policies WHERE policyname LIKE '%\\_public\\_read'"
                    )
                )
            )
            .scalars()
            .all()
        )
        for table in tables:  # the ratchet: both tenants must have rows in EVERY tenant table
            for biz in shops:
                n = (
                    await conn.execute(
                        text(f"SELECT count(*) FROM {table} WHERE business_id = :b"), {"b": biz}
                    )
                ).scalar_one()
                assert n >= 1, f"{table}: add seed data for tenant isolation tests"
    return World(users[0], users[1], shops[0], shops[1], list(tables), public)


@pytest.fixture
async def as_a(world: World, app_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    async with AsyncSession(app_engine) as s, s.begin():
        await set_rls_context(s, user_id=world.ua, business_id=world.a)
        yield s


async def test_discovery_finds_the_known_tenant_tables(world: World) -> None:
    assert {
        "memberships",
        "invitations",
        "business_hours",
        "business_categories",
        "business_photos",
    } <= set(world.tables)
    assert world.public_read == {"business_hours", "business_categories", "business_photos"}


async def test_cannot_read_write_or_move_other_tenants_rows(
    world: World, app_engine: AsyncEngine
) -> None:
    for table in world.tables:
        async with AsyncSession(app_engine) as s, s.begin():
            await set_rls_context(s, user_id=world.ua, business_id=world.a)
            own = (
                await s.execute(
                    text(f"SELECT count(*) FROM {table} WHERE business_id = :a"), {"a": world.a}
                )
            ).scalar_one()
            assert own >= 1, f"{table}: tenant must see its own rows"
            theirs = (
                await s.execute(
                    text(f"SELECT count(*) FROM {table} WHERE business_id = :b"), {"b": world.b}
                )
            ).scalar_one()
            if table in world.public_read:
                assert theirs >= 1  # public shop data is readable by design…
            else:
                assert theirs == 0, f"{table}: LEAK — tenant A reads tenant B"
            upd = await s.execute(
                text(f"UPDATE {table} SET business_id = business_id WHERE business_id = :b"),
                {"b": world.b},
            )
            dele = await s.execute(
                text(f"DELETE FROM {table} WHERE business_id = :b"), {"b": world.b}
            )
            assert (upd.rowcount, dele.rowcount) == (0, 0), (
                f"{table}: tenant A modified tenant B"
            )  # …but never writable
        # moving one of your own rows INTO another tenant must be rejected by WITH CHECK
        async with AsyncSession(app_engine) as s:
            await s.begin()
            await set_rls_context(s, user_id=world.ua, business_id=world.a)
            with pytest.raises(DBAPIError, match="row-level security"):
                await s.execute(
                    text(f"UPDATE {table} SET business_id = :b WHERE business_id = :a"),
                    {"a": world.a, "b": world.b},
                )
            await s.rollback()


async def test_no_context_means_no_tenant_data(world: World, app_engine: AsyncEngine) -> None:
    for table in world.tables:
        async with AsyncSession(app_engine) as s, s.begin():  # no set_rls_context at all
            n = (
                await s.execute(
                    text(f"SELECT count(*) FROM {table} WHERE business_id = :a"), {"a": world.a}
                )
            ).scalar_one()
            if table not in world.public_read:
                assert n == 0, f"{table}: visible without any tenant context"
            dele = await s.execute(text(f"DELETE FROM {table}"))
            assert dele.rowcount == 0


async def test_user_context_sees_only_own_memberships(
    world: World, app_engine: AsyncEngine
) -> None:
    async with AsyncSession(app_engine) as s, s.begin():
        await set_rls_context(s, user_id=world.ua)  # signed in, but acting in no shop
        mine = (await s.execute(text("SELECT business_id FROM memberships"))).scalars().all()
        assert mine == [world.a]


async def test_businesses_root_policies(
    world: World, app_engine: AsyncEngine, as_a: AsyncSession
) -> None:
    upd_own = await as_a.execute(
        text("UPDATE businesses SET name = 'Renamed Shop' WHERE id = :a"), {"a": world.a}
    )
    upd_other = await as_a.execute(
        text("UPDATE businesses SET name = 'Hijacked' WHERE id = :b"), {"b": world.b}
    )
    assert (upd_own.rowcount, upd_other.rowcount) == (1, 0)
    with pytest.raises(DBAPIError, match="permission denied"):
        await as_a.execute(text("DELETE FROM businesses WHERE id = :a"), {"a": world.a})

    async with (
        AsyncSession(app_engine) as s,
        s.begin(),
    ):  # acting in no shop: cannot edit even your own
        await set_rls_context(s, user_id=world.ua)
        r = await s.execute(text("UPDATE businesses SET name = 'x' WHERE id = :a"), {"a": world.a})
        assert r.rowcount == 0

    async with AsyncSession(app_engine) as s:  # cannot create a shop in someone else's name
        await s.begin()
        await set_rls_context(s, user_id=world.ua)
        with pytest.raises(DBAPIError, match="row-level security"):
            await s.execute(
                text(
                    "INSERT INTO businesses (id, slug, public_code, name, admin_area_id, plan_id, created_by_user_id) "
                    "SELECT gen_random_uuid(), 'forged-shop-x', 'ABCDEFGHJKMN', 'Forged', "
                    "(SELECT id FROM admin_areas WHERE level='district' LIMIT 1), (SELECT id FROM plans LIMIT 1), :other"
                ),
                {"other": world.ub},
            )
        await s.rollback()


async def test_slug_registry_is_append_only_for_the_app(
    world: World, app_engine: AsyncEngine
) -> None:
    async with AsyncSession(app_engine) as s, s.begin():
        await set_rls_context(s, user_id=world.ua)
        assert (await s.execute(text("SELECT count(*) FROM business_slugs"))).scalar_one() >= 2
    for stmt in ("UPDATE business_slugs SET slug = 'stolen-slug'", "DELETE FROM business_slugs"):
        async with AsyncSession(app_engine) as s:
            await s.begin()
            with pytest.raises(DBAPIError, match="permission denied"):
                await s.execute(text(stmt))
            await s.rollback()


async def test_catalogues_are_read_only_for_the_app(app_engine: AsyncEngine) -> None:
    for stmt in (
        "UPDATE plans SET price = 0",
        "DELETE FROM plan_capabilities",
        "UPDATE categories SET is_active = false",
        "DELETE FROM admin_areas",
        "UPDATE plan_capabilities SET value = 'null'::jsonb",
    ):
        async with AsyncSession(app_engine) as s:
            await s.begin()
            with pytest.raises(DBAPIError, match="permission denied"):
                await s.execute(text(stmt))
            await s.rollback()
