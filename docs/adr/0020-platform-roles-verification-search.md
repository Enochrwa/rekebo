# ADR-0020 — Platform roles in RLS, verification model, search design

Status: accepted · Sprint 3 · 2026-12-12

## Context
Sprint 3 adds people who act across shops (admins, moderators, field agents), a verification
badge that must not be purchasable (PRD §5.4), and public search. All three touch tenant isolation
(ADR-0003): the app role has no BYPASSRLS, so cross-shop staff work needs a safe path in.

## Decisions

### 1. Platform roles reach RLS through a transaction-local setting
`require_permission()` / `require_agent_of()` read the roles from the **verified access token**,
check them against the permission matrix (`modules/admin/permissions.py`), and only then set
`app.platform_roles` for the transaction. SQL policies use `app_has_role(text)`; nothing else sets it.
Staff act inside one shop at a time (`set_rls_context(business_id=…)`), so a staff write is still a
tenant-scoped write. Staff-only tables use a `STAFF` policy; agents see only shops they onboarded.
`rekebo_admin` (BYPASSRLS) is kept for maintenance scripts only.

### 2. Verification tiers
`none → basic` is automatic on a complete profile (after the owner claims an agent-created shop).
`verified` needs a person: staff on an owner request (both *identity* and *premises* attestations),
an admin directly, or a field agent on a passing premises check (checklist, consent, ≥3 photos,
GPS within 150 m of the pin). Agent grants are marked `qa_state=pending` for an admin spot-check
that can revoke. `trusted` is admin-only after 30 days as verified. Every change is an event in an
append-only `verification_events` table (UPDATE/DELETE revoked from all app roles) plus an audit
entry. No plan capability or payment path reaches this code.

### 3. Field onboarding and claims
An agent creates the shop with no owner membership and records the owner's phone
(`agent_onboardings`, 90-day claim window). The owner claims it after signing in with that phone;
declining closes the shop (the slug stays claimed, ADR-0019). QR kits (8-char Crockford codes) are
minted by admins and assigned by agents; assigning closes the free slug-change window.

### 4. Search
Postgres only (pg_trgm + unaccent + PostGIS), behind a `SearchBackend` protocol so an external
engine can replace it later. A denormalised `search_documents` table (shop and item rows) is written
**in the same transaction** as the change that affects it, so search never shows what the database
no longer shows. The search module is a leaf: it takes plain data and imports no other module
(enforced by import-linter). Public discovery composes it with businesses/catalog in
`app/api/v1/discovery.py`. Ranking and thresholds are documented in `architecture/search.md`.

## Consequences
- Adding a staff capability = one line in the permission matrix plus a policy if it needs new rows.
- The search index can be rebuilt any time with `scripts/reindex_search.py`.
- Search RLS: `search_documents` and assigned `qr_kits` are publicly readable by design (derived
  from public data / printed on stickers); the tenant-isolation ratchet lists them explicitly.
- `DELETE` is revoked on items, requests, checks, onboardings and kits: items are archived.
