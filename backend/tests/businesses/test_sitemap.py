"""S28-01: only shops past the indexing bar are listed for search engines."""

import pytest
from sqlalchemy import text

from tests.conftest import sign_in
from tests.s3 import shop_at


async def _listed(env, slug: str) -> bool:  # type: ignore[no-untyped-def]
    r = await env.client.get("/v1/public/sitemap/shops", params={"after": slug[:-1], "limit": 1})
    assert r.status_code == 200, r.text
    return [i["slug"] for i in r.json()["items"]] == [slug]


@pytest.mark.db
async def test_thin_pages_are_not_listed(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    tokens = await sign_in(env)
    shop = await shop_at(env, tokens, lat=-1.95, lng=30.06)
    page = (await env.client.get(f"/v1/public/businesses/{shop['slug']}")).json()
    assert page["indexable"] is False
    assert not await _listed(env, shop["slug"])
    async with admin_engine.begin() as conn:
        await conn.execute(
            text("UPDATE businesses SET verification_tier = 'verified' WHERE id = :b"),
            {"b": shop["id"]},
        )
    # Verified but without hours or a photo: still too thin.
    assert not await _listed(env, shop["slug"])
