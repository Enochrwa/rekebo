import pytest
from app.modules.billing import service as billing
from app.modules.businesses.reserved_slugs import ALL_RESERVED, RESERVED_PREFIXES, slug_problem
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from tests.conftest import auth, sign_in

pytestmark = pytest.mark.db


async def test_database_check_matches_the_python_reserved_list(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    """The CHECK constraint is the last line of defence: it must agree with reserved_slugs.py."""
    env = await make_env()
    t = await sign_in(env)
    uid = (await env.client.get("/v1/me", headers=auth(t))).json()["id"]
    async with admin_engine.connect() as conn:
        definition = (
            await conn.execute(
                text(
                    "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'ck_businesses_slug_reserved'"
                )
            )
        ).scalar_one()
        missing = [s for s in ALL_RESERVED if f"'{s}'" not in definition]
        assert not missing, f"migration is behind reserved_slugs.py: {missing[:5]}"
        area = (
            await conn.execute(text("SELECT id FROM admin_areas WHERE level='district' LIMIT 1"))
        ).scalar_one()
        plan = (await conn.execute(text("SELECT id FROM plans LIMIT 1"))).scalar_one()

    insert = text(
        "INSERT INTO businesses (id, slug, public_code, name, admin_area_id, plan_id, created_by_user_id) "
        "VALUES (gen_random_uuid(), :s, 'ABCDEFGHJKMN', 'Name', :a, :p, :u)"
    )
    # Bypass the application layer entirely: only the database stands in the way.
    for slug in [*sorted(ALL_RESERVED), "rekebo-anything", "rekebo"]:
        if slug_problem(slug) in ("slug.length",):
            continue  # too short for the CHECK anyway (also rejected, by the length rule)
        async with admin_engine.connect() as conn:
            with pytest.raises(DBAPIError):
                await conn.execute(insert, {"s": slug, "a": area, "p": plan, "u": uid})
            await conn.rollback()
    for bad in ("UPPER-case", "has space", "-x-", "12345", "a" * 33, "ab"):
        async with admin_engine.connect() as conn:
            with pytest.raises(DBAPIError):
                await conn.execute(insert, {"s": bad, "a": area, "p": plan, "u": uid})
            await conn.rollback()
    assert RESERVED_PREFIXES == ("rekebo",)


async def test_pilot_is_the_default_plan_and_free_is_the_eventual_tier(
    app_engine: AsyncEngine,
) -> None:
    from app.modules.billing import repo as billing_repo

    async with AsyncSession(app_engine) as s:
        pilot = await billing.default_plan_id(s)
        free = (await billing_repo.plan_by_code(s, "free")).id  # type: ignore[union-attr]
        assert pilot != free and await billing.plan_code(s, plan_id=pilot) == "pilot"
        # pilot: generous on purpose (the pilot's job is to learn what shops use)
        for cap, value in {
            "staff.members_max": 10,
            "shop.photos_max": 10,
            "shop.categories_max": 10,
            "catalog.items_max": 100,
            "quotes.monthly_limit": 50,
        }.items():
            assert await billing.limit(s, plan_id=pilot, capability=cap) == value, cap
        # free: the PRD-based eventual tier (3 quotes/month), defined but assigned to nobody yet
        for cap, value in {
            "staff.members_max": 3,
            "shop.photos_max": 6,
            "shop.categories_max": 8,
            "catalog.items_max": 25,
            "quotes.monthly_limit": 3,
        }.items():
            assert await billing.limit(s, plan_id=free, capability=cap) == value, cap
        for plan in (pilot, free):  # ranking is not for sale before the trust system exists
            assert await billing.can(s, plan_id=plan, capability="search.priority_boost") is False


async def test_entitlement_helpers(app_engine: AsyncEngine) -> None:
    from app.modules.billing import repo as billing_repo

    async with AsyncSession(app_engine) as s:
        plan = (await billing_repo.plan_by_code(s, "free")).id  # type: ignore[union-attr]
        assert (
            await billing.limit(s, plan_id=plan, capability="search.priority_boost") is None
        )  # bool is not a limit
        assert (
            await billing.limit(s, plan_id=plan, capability="unknown.cap") is None
        )  # absent = unlimited
        assert await billing.can(s, plan_id=plan, capability="unknown.cap") is False
        await billing.require_below(
            s, plan_id=plan, capability="staff.members_max", current=2
        )  # 3rd seat is fine
        with pytest.raises(Exception) as exc:
            await billing.require_below(s, plan_id=plan, capability="staff.members_max", current=3)
        assert (
            getattr(exc.value, "code", None) == "entitlement.limit_reached"
            and exc.value.extra["limit"] == 3
        )  # type: ignore[attr-defined]
        await billing.require_below(
            s, plan_id=plan, capability="unknown.cap", current=10**6
        )  # unlimited
