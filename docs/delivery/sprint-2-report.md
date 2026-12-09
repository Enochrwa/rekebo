# Sprint 2 report — Identity II and business onboarding (backend + web)

- Branch: `feat/S2-businesses-media-duka` · Date: 2026-12-03 · Base: Sprint 1 merged (PR #7)
- Goal (sprint plan): *an owner can create a shop in under 10 minutes and share a public page that previews well on WhatsApp.*
- Status: **S2-01 … S2-07 delivered.** Mobile has no Sprint 2 tasks in the plan (shop tooling arrives in S9–S10); the mobile app was only re-verified against the new API/types.

## 1. Decisions made on your behalf
| Decision | Choice | Why |
|---|---|---|
| **Python version** | **stay on 3.13** | Checked PyPI: numpy, scipy, pandas, scikit-learn, PyTorch, TensorFlow, JAX, ONNX Runtime, XGBoost, LightGBM and transformers all support 3.12–3.14. 3.13 is supported by everything and more mature than 3.14. ML is Stage 4 anyway; it will live in an optional dependency group. (tech-stack.md, ADR-0018) |
| Public page rendering | Pages Router, **zero client JS** | App Router baseline measured ≈170 KB gz JS vs the ≤100 KB budget; Pages Router page ≈0 KB JS, ≈7 KB total |
| Storage uploads | presigned **PUT**, size verified at completion | R2 has no POST-policy support |
| Slugs | claimed forever in a registry table | printed QR kits must never be re-pointed |
| Free-plan limits | 3 seats, 6 photos, 8 categories, 25 items, 10 quotes/month | **placeholders** — plans are data |
| Invite default role | technician (least privilege) | |
| Dependencies | all ≥ 14 days old (`boto3 1.44.6`, `botocore` pinned back from a 1-day-old release, `pillow 13.0.0`) | working agreements |

## 2. Scope vs delivery
| ID | Task | Result |
|---|---|---|
| S2-01 | Memberships, roles, invitations, RLS | `businesses` (tenant root) + 5 child tables under FORCE RLS; `require_membership()` dependency; invite-by-phone with accept/decline/revoke/expiry; last-owner invariant; **catalog-driven isolation test generator** |
| S2-02 | Plans, capabilities, entitlements | `plans`/`plan_capabilities` seeded; `limit()/can()/require_below()`; enforced on photos, categories, team seats; `GET /businesses/{id}/entitlements` |
| S2-03 | Admin areas, category tree | 5 provinces + 30 districts; 6-group / 26-node category tree (en/fr, rw where certain); public APIs |
| S2-04 | Media pipeline | presigned upload → scan hook → **EXIF/GPS stripped by re-encoding** → WebP variants + 1200×630 OG card; private/public buckets; local + S3/R2 adapters; purge of abandoned uploads |
| S2-05 | Business creation | `POST /businesses` (idempotent), slug policy (format, reserved list, DB CHECK, permanent registry, live `slug-check`), phone normalisation, country bounding box, media ownership/purpose checks, plan limits, per-account shop cap |
| S2-06 | Web shop wizard | 6-step mobile-first flow: name + live link check → district + landmark + GPS pin → services → on-device photo shrinking and upload → contact + hours → review → publish with idempotency key; done screen with WhatsApp share |
| S2-07 | Public Duka page | SSR, Open Graph/Twitter/JSON-LD, open-now in the shop's timezone, call / WhatsApp / directions as plain links, French + Kinyarwanda + English |

Also: `/shop` (my shops + invitations inbox), `/shop/[id]` (share link + team management), home links; shared `translate()`/`resolveLocale()` in `@rekebo/i18n` (mobile now uses the shared `translate`); `slug`, `reserved route` and cache rules documented.

## 3. Verification (all run in this session)
| Suite | Result |
|---|---|
| Backend pytest (PG16 + PostGIS, real RLS roles) | **155 passed**; ruff, format, mypy strict, import-linter (**10 contracts**), `alembic check` clean; migration 0003 up → down → up |
| Isolation | every `business_id` table attacked as an unprivileged role (read/update/delete/move-into-tenant/no-context) ✔; catalogues and slug registry append-only/read-only for the app role ✔; reserved-slug CHECK equals the Python list ✔ |
| Media | 14 pipeline tests (real GPS EXIF in, none out; orientation applied; bombs, SVG/GIF/PDF/truncated rejected; no upscaling) + 17 API/storage tests (forged/expired/oversized signed URLs, traversal, malware flag, size re-check, private never public, abandoned-upload purge, S3 adapter against botocore stubs) |
| Web | 54 passed (wizard walkthrough, idempotent retry, slug race, public page rendering, team, invitations, hours/timezone logic, JSON-LD injection guard); eslint + `tsc` clean; `next build` ✔ |
| Packages / mobile | api-client 13, validators 7, design-tokens 3, i18n 4, tools 2; mobile 9 + `tsc` + eslint |
| **Live end-to-end** | real TS client → live API: sign-in, upload a **3000×2000 JPEG carrying GPS + camera make**, create the shop, then fetch the page as WhatsApp's crawler would |

Live results for the public page: HTTP 200 with `Cache-Control: public, s-maxage=60, stale-while-revalidate=300` and `Vary: Cookie, Accept-Language`; **0 scripts except JSON-LD**; HTML 7 KB (2 KB gz) + CSS 4 KB gz; Open Graph image 1200×630 JPEG **14 KB**; **GPS/EXIF absent from all served images** (checked byte-level for the camera string); hostile shop name/story (`</script><img onerror>`) rendered as inert text everywhere including JSON-LD; unknown slug → 404 + `noindex`; Accept-Language `fr` → French page, cookie beats header; `/login`, `/account`, `/shop` still `no-store`.

Findings that changed the design during verification: (a) slug availability could not see suspended shops under RLS → permanent slug registry; (b) the migrator is subject to FORCE RLS → `rekebo_admin` for tooling/tests; (c) public page JS was 173 KB gz because a root layout loaded app providers, then 170 KB floor even after splitting → zero-JS Pages Router page; (d) Next marked the page `no-store` → explicit cache headers.

## 4. Known limitations (honest list)
- **GitHub Actions still unrun** (my sandbox cannot). Commands were run locally. The web CI needs `NEXT_PUBLIC_SITE_URL`/`API_URL`-style env only at runtime, not for build.
- **R2/S3 adapter not tested against a real bucket** — only presigning and stubbed calls. Verify with a real R2 bucket before staging.
- **ClamAV not wired** (`NoopScanner`); tracked for Sprint 11. HEIC is rejected by content (iPhone browsers normally convert to JPEG in file inputs; Android is JPEG).
- **Admin areas stop at district.** Sectors/cells/villages and boundary polygons need an authoritative dataset (NISR / official boundaries) — `scripts/import_admin_areas.py` is not written until you pick the source. Shops locate by district + optional GPS pin; no map picker yet (MapLibre lands with the Find page, S3).
- **No notification is sent for invitations** (the invitee must sign in and see it; the owner tells them). WhatsApp/SMS adapters are S4.
- **Kinyarwanda copy**: ~125 new `[rw-todo]` strings, and rw category names exist for 3 of 6 groups (others fall back to English).
- `unstable_runtimeJS` is an experimental Next flag: re-measure after each Next upgrade (ADR-0018 #13). A 404 for a just-created shop may be CDN-cached for ≤ 30 s.
- No Playwright flow yet (planned S5), no real-device/browser run of the wizard: it is covered by component tests, a production build and live API checks.
- Shop owners' contact numbers are published on the public page by design; the wizard says so explicitly.

## 5. Needs you
1. Review the **free-plan limits** (seed row values) and **reserved-slug list** (`reserved_slugs.py`; brand/abusive terms are a first guess).
2. Choose the **admin-boundary dataset** (and licence) so I can write the sector/cell/village import.
3. Create the real **R2 buckets** (public + private, lifecycle rule to expire `incoming/` after 24 h) and a CDN domain for `STORAGE_PUBLIC_BASE_URL`.
4. Kinyarwanda copywriter: new strings + category names.
5. Rotate the GitHub token pasted earlier (still applies).

## 6. Suggested next (Sprint 3 — Catalogue and discovery shell)
Catalogue items, shop dashboard shell, MapLibre "Find" with PostGIS nearest search (the `location` column and GiST index already exist), verification tiers and the admin review queue (audit log, roles and `rekebo_admin` path are ready).

---

## 7. Follow-up (2026-12-06): your decisions, implemented
You approved the proposals on plan limits, slug policy and boundary data. Details and rationale: [ADR-0019](../adr/0019-pilot-plan-slug-policy-boundaries.md).

| Decision | Delivered |
|---|---|
| Pilot vs free plans | migration 0004: `pilot` (default; 10 seats, 10 photos, 10 categories, 100 items, 50 quotes/month) and `free` (PRD-based, 3 quotes/month, assigned to nobody); existing shops moved to `pilot`; tests exercise both |
| Layered slug policy | hard-reserved names stay in the DB CHECK; brands/regulators/trust-badge/abusive terms live in the admin-editable `reserved_slug_terms` table with exact/prefix/contains modes and normalised matching (leet digits, hyphens); trust-badge words and regulators blocked, brands exact-only |
| One free slug change | `POST /businesses/{id}/slug` (owner; until QR kit requested or 7 days; one change; failed attempts don't burn it); old slug stays claimed and **308-redirects** on the public page; `scripts/admin_change_slug.py` for support; UI on the shop page |
| NISR boundaries (staged) | `scripts/import_admin_areas.py` (+ tested importer: district linking, hierarchy, simplification, CRS/bbox/duplicate/orphan reporting, `--dry-run`); pin-in-sector lookup refines a shop's area to **sector precision**; mismatching pin/district rejected; optional sector picker in the wizard |

Verification for this follow-up: backend suite re-run (counts in the final summary), importer and refinement tested against synthetic polygons in PostGIS, web wizard/slug-change tests, migration 0004 up → down → up with `alembic check` clean.

Still open (needs you): NISR licence confirmation (email); a reviewed abusive-terms list (English/French/Kinyarwanda); the first real boundary import must be a `--dry-run` read by a human — the importer could not be run against NISR's real files from the build sandbox.

### CI fix (same day)
`commits` job failed on `Merge <sha> into <sha>`: pull_request runs check out a synthetic merge commit and the job checked `origin/main..HEAD`, which includes it. Fixed twice over: the checker now recognises that exact synthetic subject, and the workflow checks only `base.sha..head.sha` with `--no-merges`. Verified by feeding the exact failing subject and the real PR range to the checker.
