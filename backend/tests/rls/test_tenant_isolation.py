"""Tenant isolation, proven at the database layer (ADR-0003).

The generator discovers every table with a `business_id` column from the catalog and runs the same
attack set against it as the unprivileged application role. A new tenant table with no seed data
here fails the 'every table has rows for both tenants' check, so isolation can never be forgotten.
"""

import random
from collections.abc import AsyncIterator
from dataclasses import dataclass
from uuid import UUID

import pytest
from app.db.rls import set_rls_context
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from tests.conftest import auth, create_shop, lookups, make_image, sign_in, upload
from tests.s3 import category_id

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
        ip = await upload(env, t, purpose="shop_photo", data=make_image((200, 200)))
        made = await env.client.post(
            f"/v1/businesses/{shop['id']}/items",
            json={
                "type": "service",
                "category_id": await category_id(env, "screens"),
                "title": "Screen repair",
                "photo_media_ids": [ip["id"]],
            },
            headers=auth(t),
        )
        assert made.status_code == 201, made.text
        inv = await env.client.post(
            f"/v1/businesses/{shop['id']}/invitations",
            json={"phone": env.new_phone(), "role": "cashier"},
            headers=auth(t),
        )
        assert inv.status_code == 201
        shops.append(UUID(shop["id"]))
        users.append(UUID((await env.client.get("/v1/me", headers=auth(t))).json()["id"]))
    _ = lk
    async with admin_engine.begin() as conn:  # Sprint 3 tables: seed both tenants
        for biz, usr in zip(shops, users, strict=True):
            p = {
                "b": biz,
                "u": usr,
                "code": "".join(random.choices("0123456789ABCDEFGHJKMNPQRSTVWXYZ", k=8)),
                "phone": f"+2507{random.randint(10_000_000, 99_999_999)}",
            }
            await conn.execute(
                text(
                    "INSERT INTO verification_requests (id, business_id, requested_tier, status, source, "
                    "submitted_by_user_id, evidence_media_ids, created_at, updated_at) VALUES "
                    "(gen_random_uuid(), :b, 'verified', 'pending', 'owner', :u, '{}', now(), now())"
                ),
                p,
            )
            await conn.execute(
                text(
                    "INSERT INTO premises_checks (id, business_id, agent_user_id, checklist, owner_consented, "
                    "photo_media_ids, result, created_at, updated_at) VALUES "
                    "(gen_random_uuid(), :b, :u, '{}'::jsonb, true, '{}', 'fail', now(), now())"
                ),
                p,
            )
            await conn.execute(
                text(
                    "INSERT INTO agent_onboardings (id, business_id, agent_user_id, owner_phone_e164, status, "
                    "claim_expires_at, created_at, updated_at) VALUES "
                    "(gen_random_uuid(), :b, :u, :phone, 'pending_claim', now() + interval '1 day', now(), now())"
                ),
                p,
            )
            await conn.execute(
                text(
                    "INSERT INTO qr_kits (id, code, status, business_id, created_at, updated_at) VALUES "
                    "(gen_random_uuid(), :code, 'assigned', :b, now(), now())"
                ),
                p,
            )
    async with admin_engine.begin() as conn:  # Sprint 4 tables: seed both tenants
        for biz, usr in zip(shops, users, strict=True):
            p = {
                "b": biz,
                "u": usr,
                "code": "".join(random.choices("0123456789ABCDEFGHJKMNPQRSTVWXYZ", k=12)),
            }
            await conn.execute(
                text(
                    "WITH r AS (INSERT INTO requests (id, public_code, customer_ref, "
                    "requester_user_id, category_id, description, district_id, expires_at, "
                    "terms_accepted_at) SELECT gen_random_uuid(), CAST(:code AS text), 'u:' || CAST(:code AS text), :u, "
                    "(SELECT id FROM categories LIMIT 1), 'isolation seed request', "
                    "(SELECT id FROM admin_areas WHERE level = 'district' LIMIT 1), now(), now() "
                    "RETURNING id) INSERT INTO request_recipients (id, request_id, business_id, "
                    "customer_ref, rank) SELECT gen_random_uuid(), r.id, :b, 'u:' || CAST(:code AS text), 1 FROM r"
                ),
                p,
            )
            await conn.execute(
                text(
                    "INSERT INTO shop_request_settings (id, business_id, accepting) "
                    "VALUES (gen_random_uuid(), :b, false)"
                ),
                p,
            )
            # Sprint 5: a sent quote with a line, and the snapshot of an approval
            for sql in (
                "INSERT INTO quotes (id, public_code, request_id, business_id, customer_ref, "
                "status, warranty_days, turnaround_hours, valid_days, lang) VALUES "
                "(gen_random_uuid(), CAST(:code AS varchar), (SELECT id FROM requests WHERE public_code = :code), "
                ":b, 'u:' || CAST(:code AS text), 'draft', 0, 1, 3, 'en')",
                "INSERT INTO quote_lines (id, quote_id, business_id, position, kind, description, "
                "quantity, unit_amount, amount) VALUES (gen_random_uuid(), "
                "(SELECT id FROM quotes WHERE public_code = :code), :b, 1, 'labour', "
                "'isolation seed line', 1, 100, 100)",
                "UPDATE quotes SET status = 'sent', content_hash = decode(repeat('00', 32), 'hex'), "
                "sent_at = now(), valid_until = now() + interval '1 day', total_amount = 100 "
                "WHERE public_code = :code",
                "INSERT INTO quote_snapshots (id, quote_id, request_id, business_id, attribution, "
                "attribution_basis, approved_by_ref, approved_at, body, sha256) VALUES "
                "(gen_random_uuid(), (SELECT id FROM quotes WHERE public_code = :code), "
                "(SELECT id FROM requests WHERE public_code = :code), :b, 'platform', "
                "'rekebo_request', 'u:' || CAST(:code AS text), now(), '{}'::jsonb, "
                "decode(repeat('00', 32), 'hex'))",
                # Sprint 6: a ticket with its history, one evidence photo and a review
                "INSERT INTO tickets (id, public_code, business_id, request_id, quote_id, snapshot_id, "
                "customer_ref, status, total_amount, warranty_days, lang, category_id, approved_at, "
                "promised_ready_at) VALUES (gen_random_uuid(), CAST(:code AS varchar), :b, "
                "(SELECT id FROM requests WHERE public_code = :code), "
                "(SELECT id FROM quotes WHERE public_code = :code), "
                "(SELECT id FROM quote_snapshots WHERE business_id = :b AND approved_by_ref = 'u:' || CAST(:code AS text)), "
                "'u:' || CAST(:code AS text), 'quote_approved', 100, 0, 'en', "
                "(SELECT id FROM categories LIMIT 1), now(), now() + interval '1 day')",
                "INSERT INTO ticket_events (id, ticket_id, business_id, kind, to_status, actor_kind, created_at) "
                "VALUES (gen_random_uuid(), (SELECT id FROM tickets WHERE public_code = :code), :b, "
                "'status', 'quote_approved', 'customer', now())",
                "INSERT INTO media_assets (id, owner_user_id, purpose, classification, bucket, status, "
                "declared_content_type, declared_size_bytes, variants, expires_at, created_at, updated_at) VALUES "
                "(gen_random_uuid(), :u, 'evidence', 'C2', 'private', 'ready', 'image/jpeg', 10, '{}'::jsonb, now() + interval '1 day', "
                "now(), now())",
                "INSERT INTO ticket_media (id, ticket_id, business_id, media_id, stage, created_at) VALUES "
                "(gen_random_uuid(), (SELECT id FROM tickets WHERE public_code = :code), :b, "
                "(SELECT id FROM media_assets WHERE owner_user_id = :u AND purpose = 'evidence' LIMIT 1), "
                "'received', now())",
                "INSERT INTO reviews (id, ticket_id, business_id, customer_ref, rating, lang, status) VALUES "
                "(gen_random_uuid(), (SELECT id FROM tickets WHERE public_code = :code), :b, "
                "'u:' || CAST(:code AS text), 5, 'en', 'published')",
                # Sprint 6B: a thread with a message, a read mark, a block and a saved reply
                "INSERT INTO conversations (id, business_id, request_id, customer_ref, code, lang) "
                "VALUES (gen_random_uuid(), :b, (SELECT id FROM requests WHERE public_code = :code), "
                "'u:' || CAST(:code AS text), CAST(:code AS varchar), 'en')",
                "INSERT INTO conversation_messages (id, conversation_id, business_id, seq, sender_kind, "
                "sender_key, body, created_at) VALUES (gen_random_uuid(), "
                "(SELECT id FROM conversations WHERE code = :code), :b, 1, 'shop', 'u:seed', "
                "'isolation seed message', now())",
                "INSERT INTO conversation_reads (id, conversation_id, business_id, user_id) VALUES "
                "(gen_random_uuid(), (SELECT id FROM conversations WHERE code = :code), :b, :u)",
                "INSERT INTO conversation_blocks (id, business_id, customer_ref, blocked_by) VALUES "
                "(gen_random_uuid(), :b, 'u:' || CAST(:code AS text), 'shop')",
                "INSERT INTO conversation_saved_replies (id, business_id, body) VALUES "
                "(gen_random_uuid(), :b, 'isolation seed reply')",
                # Sprint 8: a dispute with its case file, a weekly summary and an endorsement
                "INSERT INTO disputes (id, public_code, ticket_id, business_id, customer_ref, opened_by, "
                "reason, wanted, description, status, response_due_at, due_at, bundle, bundle_sha256) "
                "VALUES (gen_random_uuid(), CAST(:code AS varchar), "
                "(SELECT id FROM tickets WHERE public_code = :code), :b, 'u:' || CAST(:code AS text), "
                "'customer', 'other', 'redo', 'isolation seed dispute', 'open', now(), now(), "
                "'{}'::jsonb, decode(repeat('00', 32), 'hex'))",
                "INSERT INTO dispute_events (id, dispute_id, business_id, customer_ref, kind, actor_kind) "
                "VALUES (gen_random_uuid(), (SELECT id FROM disputes WHERE public_code = :code), :b, "
                "'u:' || CAST(:code AS text), 'opened', 'customer')",
                "INSERT INTO shop_weekly_summaries (id, business_id, week_start, metrics) VALUES "
                "(gen_random_uuid(), :b, date '2027-01-04', '{}'::jsonb)",
                "INSERT INTO technician_profiles (id, user_id, public_code, display_name) VALUES "
                "(gen_random_uuid(), :u, CAST(:code AS varchar), 'Seed Technician')",
                "INSERT INTO technician_endorsements (id, profile_id, business_id) VALUES "
                "(gen_random_uuid(), (SELECT id FROM technician_profiles WHERE public_code = :code), :b)",
                # Sprint 13: billing
                "INSERT INTO billing_accounts (id, business_id) VALUES (gen_random_uuid(), :b)",
                "INSERT INTO subscriptions (id, business_id, plan_id, status, period_start, period_end) "
                "VALUES (gen_random_uuid(), :b, (SELECT id FROM plans WHERE code = 'plus'), 'active', "
                "now(), now() + interval '30 days')",
                "INSERT INTO invoices (id, business_id, plan_id, reference, months, amount, currency, due_at) "
                "VALUES (gen_random_uuid(), :b, (SELECT id FROM plans WHERE code = 'plus'), "
                "CAST(:code AS varchar), 1, 100, 'RWF', now())",
                "INSERT INTO proof_windows (id, business_id, invoice_id, starts_at, ends_at, target) VALUES "
                "(gen_random_uuid(), :b, (SELECT id FROM invoices WHERE reference = :code), now(), "
                "now() + interval '30 days', 3)",
                # Sprint 14: Parts Radar
                "INSERT INTO supplier_profiles (id, business_id, status, applied_at) VALUES "
                "(gen_random_uuid(), :b, 'approved', now())",
                "INSERT INTO supplier_parts (id, business_id, category_id, title, sku, part_grade, price, "
                "last_confirmed_at) VALUES (gen_random_uuid(), :b, (SELECT id FROM categories WHERE "
                "slug = 'screens'), 'A screen', CAST(:code AS varchar), 'oem', 100, now())",
                "INSERT INTO supplier_part_models (id, business_id, part_id, device_model_id) VALUES "
                "(gen_random_uuid(), :b, (SELECT id FROM supplier_parts WHERE business_id = :b), "
                "(SELECT id FROM device_models LIMIT 1))",
                "INSERT INTO part_reports (id, business_id, part_id, reporter_business_id, reason) VALUES "
                "(gen_random_uuid(), :b, (SELECT id FROM supplier_parts WHERE business_id = :b), :b, "
                "'no_answer')",
                "INSERT INTO part_searches (id, business_id, device_model_id, day, unmet) VALUES "
                "(gen_random_uuid(), :b, (SELECT id FROM device_models LIMIT 1), current_date, true)",
                "INSERT INTO part_search_usage (id, business_id, window_start, searches) VALUES "
                "(gen_random_uuid(), :b, date_trunc('hour', now()), 1)",
                # Sprint 15: requests to suppliers
                "INSERT INTO part_requests (id, business_id, category_id, title, quantity, expires_at) "
                "VALUES (gen_random_uuid(), :b, (SELECT id FROM categories WHERE slug = 'screens'), "
                "'A screen', 1, now())",
                "INSERT INTO part_request_lines (id, business_id, requester_business_id, request_id) "
                "VALUES (gen_random_uuid(), :b, :b, (SELECT id FROM part_requests WHERE business_id = :b))",
                # Sprint 16: online payment attempts
                "INSERT INTO payment_intents (id, business_id, invoice_id, provider, reference, amount, "
                "currency, expires_at) VALUES (gen_random_uuid(), :b, (SELECT id FROM invoices WHERE "
                "reference = :code), 'sandbox', CAST(:code AS varchar), 100, 'RWF', now())",
                # Sprint 17: a deposit and a movement of its money
                "INSERT INTO deposits (id, business_id, ticket_id, reference, customer_ref, "
                "milestone, amount, currency, expires_at) VALUES (gen_random_uuid(), :b, (SELECT id "
                "FROM tickets WHERE business_id = :b LIMIT 1), CAST(:code AS varchar), "
                "'u:' || CAST(:code AS text), 'completion', 1000, 'RWF', now())",
                "INSERT INTO money_transfers (id, business_id, deposit_id, kind, reason, reference, "
                "provider, amount, currency, expires_at) VALUES (gen_random_uuid(), :b, (SELECT id "
                "FROM deposits WHERE business_id = :b), 'collect', 'customer', "
                "CAST(:code AS varchar), 'sandbox', 1000, 'RWF', now())",
                # Sprint 18: accepted terms, a challenge and commission given back
                "INSERT INTO commission_terms (id, business_id, version, rate_bps, accepted_at) "
                "VALUES (gen_random_uuid(), :b, '2026-12', 200, now())",
                "INSERT INTO commission_reviews (id, business_id, ticket_id, reason, note, "
                "created_at) VALUES (gen_random_uuid(), :b, (SELECT id FROM tickets "
                "WHERE business_id = :b LIMIT 1), 'other', CAST(:code AS varchar), now())",
                "INSERT INTO commission_rebates (id, business_id, review_id, amount, currency, "
                "provider_ref, created_at) VALUES (gen_random_uuid(), :b, (SELECT id FROM "
                "commission_reviews WHERE business_id = :b), 10, 'XTS', CAST(:code AS varchar), "
                "now())",
                # Sprint 19: a listing and a report about it
                "INSERT INTO device_listings (id, business_id, category_id, title, price, declared_grade, "
                "declared_checks) VALUES (gen_random_uuid(), :b, (SELECT id FROM categories WHERE "
                "slug = 'smartphones'), 'A used phone', 100, 'a', '{}'::jsonb)",
                "INSERT INTO listing_reports (id, business_id, listing_id, reason) VALUES "
                "(gen_random_uuid(), :b, (SELECT id FROM device_listings WHERE business_id = :b), 'other')",
                # Sprint 20: a trade-in offer (the trade-in itself belongs to a person)
                "INSERT INTO trade_ins (id, owner_ref, category_id, district_id, checks, grade, "
                "expires_at) VALUES (:b, 'u:' || CAST(:code AS text), (SELECT id FROM categories "
                "WHERE slug = 'smartphones'), (SELECT id FROM admin_areas WHERE level = 'district' "
                "LIMIT 1), '{}'::jsonb, 'a', now())",
                "INSERT INTO trade_in_offers (id, business_id, trade_in_id, amount) VALUES "
                "(gen_random_uuid(), :b, :b, 100)",
                # Sprint 21: a quote on an organisation's group request
                "INSERT INTO organizations (id, name, kind, district_id, contact_phone, "
                "device_limit) VALUES (:b, :code, 'school', (SELECT id FROM admin_areas WHERE "
                "level = 'district' LIMIT 1), '+250788000000', 10)",
                "INSERT INTO fleet_requests (id, organization_id, district_id, title, expires_at) "
                "VALUES (:b, :b, (SELECT id FROM admin_areas WHERE level = 'district' LIMIT 1), "
                "'Lab', now())",
                "INSERT INTO fleet_quotes (id, business_id, request_id, total, days) VALUES "
                "(gen_random_uuid(), :b, :b, 100, 3)",
                # Sprint 29: a shop's post and its promotion
                "INSERT INTO shop_posts (id, business_id, kind, body, lang, published_at) VALUES "
                "(:b, :b, 'offer', 'A fresh offer today', 'en', now())",
                "INSERT INTO post_promotions (id, post_id, business_id, audience) VALUES "
                "(gen_random_uuid(), :b, :b, 0)",
                # Sprint 30: a shop's arrival
                "INSERT INTO arrivals (id, business_id, category_id, title, lang, condition, "
                "price, lowest_price, quantity, photo_ids, released_at) VALUES (:b, :b, (SELECT "
                "id FROM categories WHERE slug = 'smartphones'), 'A phone', 'en', 'new', 100, "
                "100, 1, ARRAY[CAST(:b AS uuid)], now())",
                # Sprint 31: a shop's block, a question on its post and a story of its repair
                "INSERT INTO community_blocks (id, business_id, blocked_user_id) VALUES "
                "(:b, :b, (SELECT id FROM users LIMIT 1))",
                "INSERT INTO qa_questions (id, subject_kind, subject_id, business_id, "
                "author_user_id, body) VALUES (:b, 'post', :b, :b, "
                "(SELECT id FROM users LIMIT 1), 'How long?')",
                "INSERT INTO repair_stories (id, business_id, ticket_id, customer_ref, "
                "category_id, title, lang, before_media_id, after_media_id) SELECT :b, :b, t.id, "
                "'u:x', t.category_id, 'Fixed', 'en', gen_random_uuid(), gen_random_uuid() "
                "FROM tickets t WHERE t.business_id = :b LIMIT 1",
            ):
                await conn.execute(text(sql), p)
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


async def _delete(s: AsyncSession, sql: str, params: dict) -> int:  # type: ignore[type-arg]
    """Rows changed. Append-only tables (DELETE revoked from the app role) count as 0: the
    privilege error is a stronger guarantee than an RLS-filtered no-op."""
    try:
        async with s.begin_nested():  # a savepoint: the privilege error must not abort the rest
            return (await s.execute(text(sql), params)).rowcount
    except DBAPIError as exc:
        assert "permission denied" in str(exc)
        return 0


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
    assert world.public_read == {
        "business_hours",
        "business_categories",
        "business_photos",
        "catalog_items",
        "catalog_item_photos",
        "search_documents",
        "qr_kits",
        "reviews",  # published reviews are public by design
    }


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
            upd = await _delete(
                s,
                f"UPDATE {table} SET business_id = business_id WHERE business_id = :b",
                {"b": world.b},
            )
            dele = await _delete(s, f"DELETE FROM {table} WHERE business_id = :b", {"b": world.b})
            assert (upd, dele) == (0, 0), (
                f"{table}: tenant A modified tenant B"
            )  # …but never writable
        # moving one of your own rows INTO another tenant must be rejected by WITH CHECK
        async with AsyncSession(app_engine) as s:
            await s.begin()
            await set_rls_context(s, user_id=world.ua, business_id=world.a)
            with pytest.raises(
                DBAPIError,
                match=r"row-level security|permission denied|cannot change|never change|immutable|cannot be edited|append-only",
            ):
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
            assert await _delete(s, f"DELETE FROM {table}", {}) == 0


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
