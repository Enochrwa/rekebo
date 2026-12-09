# ADR-0018 — Businesses, tenant RLS, media pipeline, public page; Python 3.13

- Status: Accepted · Date: 2026-12-03 · Sprint 2

Refines ADR-0003 (RLS), ADR-0007 (media), ADR-0009 (tenant URLs), ADR-0013 (entitlements), ADR-0016 (geo).

## Decisions

### Tenancy
1. **`businesses` is the tenant root and has RLS too.** Its policies: *select* if the shop is active (public) **or** it is the current shop **or** the user is a member; *insert* only with `created_by_user_id = app user`; *update* only the current shop; no DELETE (shops are closed, not deleted; DELETE is also revoked from the app role). Child tables (`memberships`, `invitations`, `business_hours`, `business_categories`, `business_photos`) carry `business_id` with `FORCE` RLS and a tenant policy `business_id = app_business_id()`. The three *public-facing* children add a `…_public_read` policy (readable while the shop is active); `memberships` adds `self_read` (find my shops before any shop context); `invitations` adds `invitee_read` (an invitation addressed to a phone number I have verified).
2. **Context switches mid-request.** `current_principal` sets the user; `require_membership(...)` checks the caller's role (non-members get 404, never 403) and then sets the shop. Creation and invitation-accept switch context explicitly (insert business → act *as* it → insert owner membership; read invitation as invitee → act as the inviting shop to write).
3. **`FORCE` applies to the table owner**, so the migrator cannot read tenant rows by accident. Ops/admin tooling and tests that must see every tenant use `rekebo_admin` (BYPASSRLS). `SELECT … FOR UPDATE` needs the *update* policy to pass as well, which is why invitation accept probes first, switches context, then locks.
4. **Isolation is tested by a generator**, not by hand: `tests/rls/test_tenant_isolation.py` discovers every `business_id` table from the catalog and runs the same attacks (read, update, delete, move-into-other-tenant, no-context) against each. A new tenant table with no seed data in the test fails CI. `test_schema_guards.py` additionally fails when a table has neither `business_id` nor an entry in `TENANCY_EXEMPT`/`TENANT_ROOTS`.
5. **Slugs are claimed forever** in `business_slugs` (global, no RLS, app role cannot update/delete). Printed QR kits must never point at someone else's shop, and RLS hides suspended/closed shops from the public, so availability cannot be answered from `businesses` alone. Reserved/format rules live in `reserved_slugs.py` *and* as DB CHECKs; a test fails if they drift.
6. **Roles and invariants**: owner/manager/technician/cashier. Only owners change roles; managers add/remove only technicians and cashiers; a shop always keeps ≥ 1 owner; seats (`staff.members_max`) count members + pending invitations. Newly-invited members default to the least-privileged role.

### Entitlements and reference data
7. **Plans are rows.** `plans` + `plan_capabilities(capability, jsonb value)`; code asks `limit()` / `can()` / `require_below()` with capability keys only. Free-plan numbers (3 team seats, 6 photos, 8 categories, 25 catalogue items, 10 quotes/month) are **pilot placeholders** seeded in the migration — edit rows, not code. Catalogue tables are read-only for the app role.
8. **Geo**: provinces and the 30 districts are seeded (names are proper nouns, identical in rw/en/fr except provinces). Sectors/cells/villages and boundary polygons are *not* seeded: they need an authoritative dataset (see S2 report). Shops store a district plus an optional pin (`lat`/`lng` with a generated `geography` column and GiST index); pins outside a generous country bounding box are rejected (catches swapped coordinates).

### Media (ADR-0007 made concrete)
9. **Raw bytes never touch the public bucket.** Upload = create → client `PUT`s to a presigned URL in the **private** bucket under `incoming/` → `complete` reads it back (hard size cap), runs the scanner hook, decodes, applies EXIF orientation, **re-encodes without any metadata**, writes variants (WebP widths; 1200×630 JPEG Open Graph card ≤ ~300 KB so WhatsApp uses it; square logo crops), deletes the original. Only JPEG/PNG/WebP, validated by content; pixel-count cap against decompression bombs; first frame of animations only.
10. **Presigned PUT, not POST policy**: Cloudflare R2 does not support POST policies, so size cannot be enforced by the storage; it is verified at `complete` and by bucket lifecycle rules. Purposes map to bucket/classification: shop imagery is C0/public, customer photos are C2/private with short-lived signed URLs only.
11. **No `business_id` on `media_assets`**: assets belong to the uploading user; businesses *reference* them, and attaching requires a READY asset of the same user with the matching purpose (a customer's private photo can never become shop media). Clients also shrink photos on-device (≤1600 px) to save the user's data.
12. **Virus scanning**: the port exists; `NoopScanner` is wired until the ClamAV daemon is deployed (Sprint 11). Re-encoding already neutralises payloads hidden in image containers; this remains a tracked gap.

### Public page
13. **The Duka page ships zero JavaScript**: it is the single Pages Router route (`pages/[slug].tsx`, `unstable_runtimeJS: false`). Measured 2026-12-03: App Router baseline ≈ 170 KB gz of JS even with an empty page (budget: ≤ 100 KB), the Pages Router version ≈ 0 KB JS and ≈ 7 KB HTML+CSS gz. Everything on it is a link or text; it works with scripts blocked. Risk: the flag is `unstable_*`; if a Next upgrade removes it the page still works but regains the runtime — re-measure on each Next upgrade.
14. **Locale is never in the URL** (cookie → `Accept-Language`), so the page sends `Vary: Cookie, Accept-Language` with `Cache-Control: public, s-maxage=60, stale-while-revalidate=300`; 404s are cached 30 s. App routes remain `no-store`.
15. **Untrusted text**: shop names/stories are React-escaped; JSON-LD escapes `<`, U+2028/9 so `</script>` cannot break out (tested, and verified live against a hostile shop name).

### Python
16. **Python 3.13 stays** (see tech-stack.md): every ML library on the roadmap supports 3.12–3.14; 3.13 is the best balance of support and maturity today.

## Consequences
- Cross-tenant bugs are caught by the database and by a catalog-driven test, not by code review.
- Adding a tenant table requires: `business_id`, RLS + policy in the migration, seed rows in the isolation test (CI enforces all three).
- Slugs can never be recycled; support must handle "I want my old name back" as an admin action on `business_slugs`.
- First-load cost for the public page is near the physical minimum; the price is a second (tiny) rendering path in the web app.
