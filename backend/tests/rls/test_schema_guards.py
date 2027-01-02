"""Schema-wide tenancy guards (the S0-05 'isolation test generator', as a ratchet).

Every table either carries `business_id` — in which case RLS must be enabled, FORCED and have a
policy — or is listed in TENANCY_EXEMPT with the reason it is not tenant data. Adding a table
without making that decision fails CI, so a tenant table can never ship without RLS.
"""

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

pytestmark = pytest.mark.db

TENANCY_EXEMPT: dict[str, str] = {
    "community_reports": "who reported is never the shop's: FORCED RLS, system role only",
    "content_marks": "person-owned: FORCED RLS on user_id (tests/community)",
    "content_view_counts": "a number per public item, no person: FORCED RLS, system role only",
    "content_view_seen": "daily visitor hash kept two days: FORCED RLS, system role only",
    "arrival_alerts": "what a person was told: FORCED RLS, system role only (tests/arrivals)",
    "arrival_preferences": "person-owned: FORCED RLS on user_id (tests/arrivals)",
    "arrival_reports": "who reported an arrival is never the shop's: FORCED RLS, system role only",
    "arrival_watches": "person-owned: FORCED RLS on user_id (tests/arrivals)",
    "agent_earnings": "the field agent's money, not the shop's: FORCED RLS, system role only (tests/cheki)",
    "agent_payouts": "person-owned: FORCED RLS, system role only (tests/cheki)",
    "follows": "person-owned: FORCED RLS on user_id (tests/social)",
    "marketing_consents": "consent evidence owned by a person; revoke only, DELETE revoked",
    "post_reports": "who reported a post is never the shop's: FORCED RLS, system role only",
    "voice_attempts": "person-owned: FORCED RLS, system role only (tests/voice)",
    "city_plans": "platform launch plan per district: FORCED RLS, system role only",
    "replica_heartbeat": "one platform timestamp for replica lag; no personal data",
    "cheki_remittances": "Cheki, owned by people not shops: FORCED RLS, server code only (tests/cheki)",
    "inspection_checklists": "Cheki, owned by people not shops: FORCED RLS, server code only (tests/cheki)",
    "inspection_complaints": "Cheki, owned by people not shops: FORCED RLS, server code only (tests/cheki)",
    "inspection_reports": "Cheki, owned by people not shops: FORCED RLS, server code only (tests/cheki)",
    "inspections": "Cheki, owned by people not shops: FORCED RLS, server code only (tests/cheki)",
    "inspector_audits": "Cheki, owned by people not shops: FORCED RLS, server code only (tests/cheki)",
    "inspectors": "Cheki, owned by people not shops: FORCED RLS, server code only (tests/cheki)",
    "organizations": "organisation-owned: FORCED RLS, server code only (tests/fleet)",
    "organization_members": "organisation-owned: FORCED RLS, server code only (tests/fleet)",
    "organization_invitations": "organisation-owned: FORCED RLS, server code only (tests/fleet)",
    "organization_departments": "organisation-owned: FORCED RLS, server code only (tests/fleet)",
    "fleet_devices": "organisation-owned: FORCED RLS, server code only (tests/fleet)",
    "fleet_requests": "organisation-owned: FORCED RLS, server code only (tests/fleet)",
    "fleet_request_lines": "organisation-owned: FORCED RLS, server code only (tests/fleet)",
    "fleet_quote_lines": "organisation-owned: FORCED RLS, server code only (tests/fleet)",
    "technician_profiles": "owned by a person, not a shop: FORCED RLS on user_id (tests/technicians)",
    "technician_credentials": "owned through the profile: FORCED RLS (tests/technicians)",
    "data_exports": "user-owned: FORCED RLS on user_id (tests/privacy)",
    "mfa_factors": "user-owned: FORCED RLS on user_id (tests/identity/test_mfa)",
    "mfa_recovery_codes": "user-owned: FORCED RLS on user_id (tests/identity/test_mfa)",
    "push_tokens": "user-owned: FORCED RLS on user_id (tests/push)",
    "deletion_requests": "user-owned: FORCED RLS on user_id (tests/privacy)",
    "users": "identity: a person, not a business",
    "user_identifiers": "identity",
    "roles_platform": "platform staff roles",
    "otp_challenges": "pre-auth, no user yet; 24 h retention",
    "sessions": "identity; owner = user",
    "privacy_notice_versions": "global catalogue",
    "consents": "identity: owner = user",
    "audit_log": "append-only platform log (carries ids only)",
    "idempotency_keys": "request ledger keyed by principal",
    "admin_areas": "global reference data",
    "categories": "global reference data",
    "plans": "global catalogue",
    "reports": "visible to the reporter and staff only (subject_business_id points at the shop)",
    "plan_capabilities": "global catalogue",
    "payment_provider_events": "provider callbacks: FORCED RLS, system role only (tests/payments)",
    "reconciliation_runs": "platform books: FORCED RLS, system role only (tests/payments)",
    "reconciliation_items": "platform books: FORCED RLS, system role only (tests/payments)",
    "billing_settings": "one platform row; written only by billing.manage staff",
    "ledger_accounts": "platform books: FORCED RLS, system role only (tests/billing)",
    "ledger_entries": "platform books: append-only, system role only (tests/billing)",
    "media_assets": "owned by the uploading user; access checked in the service; C0 variants are public by design",
    "business_slugs": "global permanent registry of claimed shop addresses",
    "reserved_slug_terms": "global admin-managed policy data; read-only for the app role",
    "listing_templates": "global catalogue of 'photo to listing' templates; read-only for the app role",
    "search_synonyms": "global rw/en/fr synonym groups for search; read-only for the app role",
    "requests": "customer-owned: FORCED RLS keyed on customer_ref (tests/requests)",
    "guest_sessions": "pre-account proof of a phone; looked up only by token hash",
    "notification_prefs": "identity: owner = user",
    "notification_opt_ins": "consent evidence keyed by phone HMAC; DELETE revoked",
    "notification_log": "delivery ledger: phone HMAC and codes only",
    "notifications": "user-owned in-app inbox: FORCED RLS on user_id",
    "outbox": "platform queue: ids and codes only",
    "inbound_messages": "channel bridge ledger: provider id and phone HMAC, no text",
    "whatsapp_windows": "24-hour reply window keyed by phone HMAC",
    "dead_letters": "platform queue: ids and codes only",
    "device_models": "global reference data; read-only for the app role",
    "devices": "owner-owned: FORCED RLS through the current ownership (tests/devices)",
    "device_ownerships": "owner-owned: FORCED RLS on owner_ref",
    "device_notes": "owner-owned: FORCED RLS on owner_ref",
    "device_repairs": "owner-owned: FORCED RLS on owner_ref (business_ref names a participant)",
    "share_grants": "owner-owned: FORCED RLS on owner_ref",
    "device_transfers": "owner-owned: FORCED RLS on owner_ref",
    "trade_ins": "person-owned: FORCED RLS, system role only (tests/marketplace/test_trade_ins)",
    "passport_events": "append-only history: FORCED RLS, written by the system role only",
    "passport_verifications": "integrity run log: system role only",
    "device_model_profiles": "global reference; FORCED RLS hides drafts (tests/intelligence)",
    "health_checks": "owner-owned: FORCED RLS on owner_ref (tests/intelligence)",
    "reminder_prefs": "user-owned: FORCED RLS on user_id (tests/intelligence)",
    "reminders": "owner-owned: FORCED RLS on owner_ref (tests/intelligence)",
}
# Tenant roots: the tenant IS the row (`id`), so they have no business_id column but must still
# have forced RLS and policies.
TENANT_ROOTS = {"businesses"}
IGNORED = {"alembic_version", "spatial_ref_sys", "rls_probe"}


async def _tables(conn) -> dict[str, bool]:  # type: ignore[no-untyped-def]
    rows = await conn.execute(
        text(
            """
            SELECT c.relname,
                   EXISTS (SELECT 1 FROM pg_attribute a
                           WHERE a.attrelid = c.oid AND a.attname = 'business_id'
                             AND NOT a.attisdropped) AS has_business_id
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND c.relkind = 'r'
            """
        )
    )
    return {r[0]: r[1] for r in rows if r[0] not in IGNORED}


async def test_every_business_table_has_forced_rls_and_a_policy(migrated: AsyncEngine) -> None:
    async with migrated.connect() as conn:
        tables = await _tables(conn)
        tenant = [t for t, has in tables.items() if has]
        for table in tenant:
            flags = (
                await conn.execute(
                    text(
                        "SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = :t"
                    ),
                    {"t": table},
                )
            ).one()
            policies = (
                await conn.execute(
                    text("SELECT count(*) FROM pg_policies WHERE tablename = :t"), {"t": table}
                )
            ).scalar_one()
            assert flags == (True, True), f"{table}: RLS must be ENABLED and FORCED"
            assert policies >= 1, f"{table}: needs at least one policy"


async def test_every_table_has_a_tenancy_decision(migrated: AsyncEngine) -> None:
    async with migrated.connect() as conn:
        tables = await _tables(conn)
    undecided = sorted(
        t
        for t, has in tables.items()
        if not has and t not in TENANCY_EXEMPT and t not in TENANT_ROOTS
    )
    assert not undecided, (
        f"Tables without business_id must be added to TENANCY_EXEMPT with a reason: {undecided}"
    )
    stale = sorted(t for t in TENANCY_EXEMPT if t not in tables)
    assert not stale, f"TENANCY_EXEMPT lists tables that no longer exist: {stale}"


async def test_app_role_is_unprivileged(migrated: AsyncEngine) -> None:
    async with migrated.connect() as conn:
        role = (
            await conn.execute(
                text(
                    "SELECT rolsuper, rolbypassrls, rolcreaterole, rolcreatedb FROM pg_roles WHERE rolname='rekebo_app'"
                )
            )
        ).one()
        assert tuple(role) == (False, False, False, False)
        ddl = (
            await conn.execute(
                text(
                    "SELECT count(*) FROM information_schema.role_table_grants "
                    "WHERE grantee = 'rekebo_app' AND table_schema = 'public' "
                    "AND privilege_type IN ('TRUNCATE', 'REFERENCES', 'TRIGGER')"
                )
            )
        ).scalar_one()
        assert ddl == 0


async def test_tenant_roots_have_forced_rls_and_policies(migrated: AsyncEngine) -> None:
    async with migrated.connect() as conn:
        for table in TENANT_ROOTS:
            flags = (
                await conn.execute(
                    text(
                        "SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = :t"
                    ),
                    {"t": table},
                )
            ).one()
            policies = (
                await conn.execute(
                    text("SELECT count(*) FROM pg_policies WHERE tablename = :t"), {"t": table}
                )
            ).scalar_one()
            assert tuple(flags) == (True, True) and policies >= 3, table
