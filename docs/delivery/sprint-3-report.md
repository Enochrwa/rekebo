# Sprint 3 report — Catalogue, search, admin and field agent (backend + web + mobile)

- Branch: `feat/S3-catalogue-search-admin-agent` · Date: 2026-12-12 · Base: Sprint 2 merged (PR #8)
- Goal (sprint plan): *an agent can onboard and verify a shop in the field; the shop appears in search ranked by distance and tier.*
- Status: **S3-01 … S3-07 delivered** on backend, web and mobile (admin screens are web-only by design).

## 1. Sprint 2 check (done first)
S2-01…S2-07 are in place and merged. Gaps carried forward, unchanged: R2/S3 adapter never run against a real bucket; admin areas stop at district (the NISR importer exists); ~125 Kinyarwanda `[rw-todo]` strings; no map picker for the shop pin. Mobile had only sign-in/account, so Sprint 3 gives it its first shop features.

## 2. Decisions made on your behalf
| Decision | Choice | Why |
|---|---|---|
| Staff access to shops | platform roles from the verified token → transaction-local `app.platform_roles` → `app_has_role()` in RLS | app role keeps no BYPASSRLS; staff still act one shop at a time (ADR-0020) |
| Verified badge | person-awarded only; agent grants are spot-checked by an admin | PRD §5.4 — cannot be bought |
| Trusted | admin only, ≥30 days as Verified (`trusted_min_verified_days`) | |
| Agent premises rules | full checklist, owner consent, ≥3 photos, GPS within 150 m of the pin | all configurable in settings |
| Items | archived, never deleted; DELETE revoked from the app role | later quotes/tickets may reference them |
| Search | Postgres (trgm + unaccent + PostGIS) behind a `SearchBackend` protocol; index written in the same transaction | no stale results; external engine stays an option |
| Trigram threshold | 0.40 (0.45 missed a one-letter transposition) | tested |
| Public stock | `in_stock` boolean only | exact counts are the shop's business |

## 3. Scope vs delivery
| ID | Result |
|---|---|
| S3-01 | Items API (CRUD, archive, freshness, plan limit `catalog.items_max`, stock, photos ≤5, confirm / confirm-all), 20 seeded listing templates, "photo to listing" without AI, public catalogue endpoints |
| S3-02 | `GET /public/search` (+ `/suggest`): accent/typo/synonym tolerant (rw/en/fr), nearest, district, category, tier, radius, keyset pagination; `scripts/reindex_search.py` |
| S3-03 | Web `/find` (list default, filters, near-me, lazy MapLibre map) and mobile Find tab |
| S3-04 | Web dashboard shell + catalogue UI; mobile owner dashboard and catalogue; public shop catalogue (zero-JS SSR on web) |
| S3-05 | Tiers, owner request + staff decision, direct grant/revoke, QA spot-check, admin queue API and UI, verification status for owners (web + mobile) |
| S3-06 | Agent mode: onboard for an owner, premises check, QR kit assignment, owner claims (`/me/claims`), `/q/[code]` redirect; web and mobile |
| S3-07 | Audit log API, admin RBAC (admin/moderator/agent matrix), role management, stats, shop moderation |

Beyond the plan: owner claims with decline, QA spot-check of agent grants, QR kit batches, moderation, stats, shop-name autocomplete, daily agent limit, agent listings from templates.

## 4. Verification
| Check | Result |
|---|---|
| Backend pytest (real Postgres 16 + PostGIS) | 219 passed |
| ruff check / format, mypy, import-linter | clean; 13 contracts kept |
| `alembic upgrade → downgrade → upgrade`, `alembic check` | clean, no drift |
| Tenant-isolation ratchet | extended: seeds every new tenant table; append-only tables accepted as stronger than RLS no-ops |
| Frontend vitest / typecheck / lint / `next build` | 89 tests pass; build passes |
| Mobile jest / typecheck / lint / `expo export` | 63 tests pass; Android bundle builds |
| `packages/*` tests, OpenAPI + client regenerated | pass |

**Not verified:** nothing ran against a live backend from a browser or phone; camera, GPS, QR scanning, image picker, MapLibre and pull-to-refresh are untested on real devices; R2/S3 still untested. The mobile test once failed under heavy parallel load and passed alone and in the final run.

## 5. Known gaps and follow-ups
- Kinyarwanda: all new web strings and mobile strings are `[rw-todo]` English copies — needs the copywriter.
- `open_now` filter and district centroids for unpinned shops are not in v1 (centroids arrive with the NISR import).
- Web `/find` is client-rendered; results are not server-rendered. Default map tiles are OpenStreetMap raster — set `NEXT_PUBLIC_MAP_STYLE_URL` for a real provider.
- Admin shop tools take a pasted shop id (no admin shop-lookup endpoint yet).
- Reserved slugs lack `agent`, `me`, `shop`, `login`, `account`; a shop with one of those slugs would be shadowed by an app route.
- Premises failures arrive as a `validation.failed` 422 with per-field codes; the OpenAPI does not describe them.
- Mobile offline cache is in-memory only; mobile expo modules were added with `pnpm add` (run `npx expo install --check` on a machine with network access).
- An agent can probe whether an 8-character QR code is available (RLS allows reading available kits by code).
- **Security:** a GitHub token was pasted into the task. It was used only transiently for clone/push and is not stored anywhere in the repo — rotate it now.
