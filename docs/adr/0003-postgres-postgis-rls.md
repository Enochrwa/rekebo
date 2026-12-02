# ADR-0003: PostgreSQL + PostGIS with shared schema and row-level security

- Status: Accepted (Sprint 0 may amend with pinned versions)
- Date: 2026-12-02

## Context
Thousands of small tenants; geo queries; relational integrity (ledger, quotes). MERN/MongoDB suggested earlier but poorly fits.

## Decision
One PostgreSQL cluster, shared schema, business_id on business-owned rows, RLS policies keyed by SET LOCAL app.business_id, app role without BYPASSRLS, generated isolation tests.

## Consequences
+ Defence in depth against IDOR. − Every tenant table needs a policy (CI check). Per-tenant databases rejected as unmanageable.
