import pytest
from app.modules.businesses.reserved_slugs import (
    STARTER_TERMS,
    Term,
    normalise_for_match,
    slug_problem,
    terms_problem,
)
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from tests.conftest import auth, create_shop, new_slug, sign_in

TERMS = [Term(t, m) for t, m, _ in STARTER_TERMS]


# ---- pure policy ----------------------------------------------------------------------------
@pytest.mark.parametrize(
    "slug",
    [
        "verified-phones",
        "ver1fied-phones",
        "v-e-r-i-f-i-e-d",
        "trusted-repair",
        "official-store",
        "tru5ted-shop",
        "certified-techs",
        "my-rekebo-shop",
        "police",
        "police-kigali",
        "rura",
        "rura-approved",
        "rdb-agent",
        "gov-rw-shop",
        "ministry-of-phones",
        "mtn",
        "airtel",
        "scam",
        "sex",
    ],
)
def test_blocked_by_terms(slug: str) -> None:
    assert slug_problem(slug) in (None, "slug.reserved")  # structurally fine or hard-reserved
    assert terms_problem(slug, TERMS) == "slug.reserved" or slug_problem(slug) == "slug.reserved", (
        slug
    )


@pytest.mark.parametrize(
    "slug",
    [
        "mtn-kigali-dealer",
        "airtel-money-agent",
        "mugisha-phones",
        "sextant-repair",
        "essex-gadgets",
        "scampi-bar",
        "polite-repairs",
        "kigali-electro",
        "bkgroup-repair",
        "apple-valley-tech",
    ],
)
def test_legit_names_are_not_caught(slug: str) -> None:
    """Brands are exact-match only (authorised dealers exist); regulator words only as prefixes."""
    assert slug_problem(slug) is None and terms_problem(slug, TERMS) is None, slug


def test_normalisation_defeats_cheap_lookalikes() -> None:
    assert normalise_for_match("V3r1-f1ed") == "verified"
    assert normalise_for_match("p0l1c3") == "police"
    assert terms_problem("p0l1c3-kigali", TERMS) == "slug.reserved"
    assert terms_problem("xyz", [Term("xyz", "exact")]) == "slug.reserved"
    assert terms_problem("abcxyz", [Term("xyz", "prefix")]) is None


def test_hard_reserved_remain_structural() -> None:
    assert slug_problem("login") == "slug.reserved" and slug_problem("rekebo-x") == "slug.reserved"
    assert slug_problem("security") == "slug.reserved"


# ---- admin-editable terms (database) --------------------------------------------------------
@pytest.mark.db
async def test_admins_can_add_a_term_without_a_deploy_and_the_app_cannot(
    make_env, admin_engine: AsyncEngine, app_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    word = "blockme" + new_slug()[-4:]
    assert (await env.client.get("/v1/businesses/slug-check", params={"slug": word})).json()[
        "available"
    ] is True
    async with admin_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO reserved_slug_terms (id, term, match, category, note) VALUES (gen_random_uuid(), :t, 'exact', 'other', 'test')"
            ),
            {"t": word},
        )
    try:
        r = (await env.client.get("/v1/businesses/slug-check", params={"slug": word})).json()
        assert r["available"] is False and r["reason"] == "slug.reserved"  # live immediately
    finally:
        async with admin_engine.begin() as conn:
            await conn.execute(text("DELETE FROM reserved_slug_terms WHERE term = :t"), {"t": word})
    for stmt in (
        "INSERT INTO reserved_slug_terms (id, term, match, category) VALUES (gen_random_uuid(), 'sneaky', 'exact', 'other')",
        "DELETE FROM reserved_slug_terms",
        "UPDATE reserved_slug_terms SET term = 'x'",
    ):
        async with AsyncSession(app_engine) as s:
            await s.begin()
            with pytest.raises(DBAPIError, match="permission denied"):
                await s.execute(text(stmt))
            await s.rollback()


@pytest.mark.db
async def test_api_rejects_term_matches_on_create_and_slug_check(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    for slug in ("ver1fied-phones", "police-kigali", "mtn"):
        chk = (await env.client.get("/v1/businesses/slug-check", params={"slug": slug})).json()
        assert chk == {"slug": slug, "available": False, "reason": "slug.reserved"}
    assert (
        await env.client.get("/v1/businesses/slug-check", params={"slug": "mtn-kigali-dealer"})
    ).json()["available"] is True
    r = await env.client.post(
        "/v1/businesses",
        json={
            "name": "Fake Verified",
            "slug": "verified-phones",
            "admin_area_id": "x",
            "category_ids": [],
        },
        headers=auth(t),
    )
    assert r.status_code == 422


# ---- one free slug change, with permanent redirect ------------------------------------------
@pytest.mark.db
async def test_owner_gets_one_free_change_and_the_old_address_keeps_working(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    shop = await create_shop(env, t)
    old, base = shop["slug"], f"/v1/businesses/{shop['id']}"
    assert shop["slug_change_allowed"] is True

    new = new_slug()
    r = await env.client.post(f"{base}/slug", json={"slug": new.upper()}, headers=auth(t))
    assert (
        r.status_code == 200
        and r.json()["slug"] == new
        and r.json()["slug_change_allowed"] is False
    )

    # Old address: still claimed forever AND still resolves, pointing at the canonical slug.
    assert (await env.client.get("/v1/businesses/slug-check", params={"slug": old})).json()[
        "reason"
    ] == "slug.taken"
    pub = (await env.client.get(f"/v1/public/businesses/{old}")).json()
    assert pub["slug"] == new  # the web page 308-redirects when slug != requested
    assert (await env.client.get(f"/v1/public/businesses/{new}")).json()["slug"] == new

    # …but only once.
    again = await env.client.post(f"{base}/slug", json={"slug": new_slug()}, headers=auth(t))
    assert again.status_code == 403 and again.json()["code"] == "business.slug_locked"
    async with admin_engine.connect() as conn:
        meta = (
            await conn.execute(
                text(
                    "SELECT meta::text FROM audit_log WHERE entity_id = :i AND action = 'business.slug_changed'"
                ),
                {"i": shop["id"]},
            )
        ).scalar_one()
    assert old in meta and new in meta


@pytest.mark.db
async def test_slug_change_validation_and_permissions(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    owner, other = await sign_in(env), await sign_in(env)
    shop = await create_shop(env, owner)
    taken = (await create_shop(env, other))["slug"]
    url = f"/v1/businesses/{shop['id']}/slug"
    post = lambda who, slug: env.client.post(url, json={"slug": slug}, headers=auth(who))  # noqa: E731
    assert (await post(other, new_slug())).status_code == 404  # non-member learns nothing
    for bad, code in [
        ("login", "slug.reserved"),
        ("ver1fied-x", "slug.reserved"),
        ("-bad-", "slug.format"),
        ("12345", "slug.numeric"),
        (shop["slug"], "slug.unchanged"),
    ]:
        r = await post(owner, bad)
        assert r.status_code == 422 and r.json()["errors"] == [{"field": "slug", "code": code}], bad
    r = await post(owner, taken)
    assert r.status_code == 409 and r.json()["code"] == "business.slug_taken"
    # a failed attempt does not burn the one free change
    assert (await post(owner, new_slug())).status_code == 200


@pytest.mark.db
async def test_window_closes_after_7_days_or_when_the_qr_kit_is_requested(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    old_shop, printed_shop = await create_shop(env, t), await create_shop(env, t)
    async with admin_engine.begin() as conn:
        await conn.execute(
            text("UPDATE businesses SET created_at = now() - interval '8 days' WHERE id = :i"),
            {"i": old_shop["id"]},
        )
        await conn.execute(
            text("UPDATE businesses SET qr_kit_requested_at = now() WHERE id = :i"),
            {"i": printed_shop["id"]},
        )
    for shop in (old_shop, printed_shop):
        view = (await env.client.get(f"/v1/businesses/{shop['id']}", headers=auth(t))).json()
        assert view["slug_change_allowed"] is False
        r = await env.client.post(
            f"/v1/businesses/{shop['id']}/slug", json={"slug": new_slug()}, headers=auth(t)
        )
        assert r.status_code == 403 and r.json()["code"] == "business.slug_locked"


@pytest.mark.db
async def test_support_can_change_it_outside_the_window_and_the_old_one_redirects(
    make_env, admin_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    from uuid import UUID

    from app.core.clock import utcnow
    from app.core.errors import AppError
    from app.modules.businesses.service import admin_change_slug

    env = await make_env()
    t = await sign_in(env)
    shop = await create_shop(env, t)
    async with admin_engine.begin() as conn:
        await conn.execute(
            text("UPDATE businesses SET created_at = now() - interval '30 days' WHERE id = :i"),
            {"i": shop["id"]},
        )
    new = new_slug()
    async with AsyncSession(admin_engine) as s, s.begin():
        biz = await admin_change_slug(
            s,
            business_id=UUID(shop["id"]),
            new_slug=new,
            actor_note="ticket 42: owner typo",
            now=utcnow(),
        )
        assert biz.slug == new
    assert (await env.client.get(f"/v1/public/businesses/{shop['slug']}")).json()["slug"] == new
    async with AsyncSession(admin_engine) as s, s.begin():
        with pytest.raises(AppError) as exc:  # support is not exempt from the slug rules
            await admin_change_slug(
                s, business_id=UUID(shop["id"]), new_slug="login", actor_note="x", now=utcnow()
            )
        assert exc.value.status == 422
