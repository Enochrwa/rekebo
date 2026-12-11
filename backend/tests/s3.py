"""Helpers for the Sprint 3 tests: staff users, shops at known places, evidence uploads."""

import random
from datetime import timedelta

from app.core import clock
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import Env, auth, create_shop, lookups, make_image, sign_in, upload


async def staff_sign_in(env: Env, admin_engine: AsyncEngine, role: str) -> dict:  # type: ignore[type-arg]
    """A user holding a platform role. Roles ride in the access token, so sign in twice."""
    first = await sign_in(env)
    async with admin_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO roles_platform (id, user_id, role) "
                "SELECT gen_random_uuid(), u.user_id, :r FROM user_identifiers u "
                "WHERE u.value_normalised = :p"
            ),
            {"r": role, "p": first["phone"]},
        )
    clock.advance(timedelta(seconds=31))  # OTP resend cooldown
    return await sign_in(env, first["phone"])


async def shop_at(  # type: ignore[no-untyped-def]
    env: Env, tokens: dict, *, lat: float, lng: float, district: str = "GASABO", **over
) -> dict:  # type: ignore[type-arg]
    lk = await lookups(env)
    area = next(a for a in lk["areas"] if a["code"].endswith(district))
    return await create_shop(
        env, tokens, admin_area_id=area["id"], location={"lat": lat, "lng": lng}, **over
    )


async def category_id(env: Env, slug: str) -> str:
    def walk(nodes):  # type: ignore[no-untyped-def]
        for n in nodes:
            if n["slug"] == slug:
                return n["id"]
            hit = walk(n["children"])
            if hit:
                return hit
        return None

    cats = (await env.client.get("/v1/categories", params={"lang": "en"})).json()
    found = walk(cats)
    assert found, slug
    return str(found)


async def evidence(env: Env, tokens: dict, n: int = 2) -> list[str]:  # type: ignore[type-arg]
    return [
        (await upload(env, tokens, purpose="evidence", data=make_image((800, 600), gps=True)))["id"]
        for _ in range(n)
    ]


def rand_name(prefix: str = "Shop") -> str:
    return f"{prefix} {random.randint(1000, 9999)}"


__all__ = ["auth", "category_id", "evidence", "rand_name", "shop_at", "staff_sign_in"]
