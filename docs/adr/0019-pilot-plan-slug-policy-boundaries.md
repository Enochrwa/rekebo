# ADR-0019 — Pilot vs free plan, layered slug policy, slug-change window, boundary import

- Status: Accepted · Date: 2026-12-06 · Sprint 2 follow-up (decisions approved by the owner)

Refines ADR-0013 (entitlements), ADR-0009 (tenant URLs), ADR-0016 (geo) and ADR-0018.

## Decisions

### 1. Two plans, one default
`pilot` is the plan every shop gets until charging starts (Sprint 13). It is deliberately generous because the pilot's job is to learn what shops actually use (risk R15: re-plan pricing at S6 and S12), and rationing the core value (Honest Quote, team/Technician Passport) would distort that learning. `free` holds the eventual limited tier (PRD example: 3 quotes/month) and is defined but **assigned to nobody**. At Sprint 13, shops move from `pilot` to `free`/paid with notice. Plans are rows, so this is a data change.

| Capability | `pilot` (default) | `free` (eventual) |
|---|---|---|
| `staff.members_max` (incl. owner) | 10 | 3 |
| `shop.photos_max` | 10 | 6 |
| `shop.categories_max` | 10 | 8 |
| `catalog.items_max` | 100 | 25 |
| `quotes.monthly_limit` | 50 | 3 |
| `search.priority_boost` | false | false |

Why these numbers: 3 seats would block a typical shop (owner + 2–4 technicians) and undermine Technician Passport; 10 photos equals the API cap and storage is not a cost driver (~0.7 GB for 150 shops × 30 photos vs R2's 10 GB free tier), the real limit is moderation workload; categories are capped to discourage stuffing (ranking must never reward it); ranking is not for sale before the trust system exists. Per-account shop cap stays 5 (anti-abuse). Migration 0004 moved existing shops from `free` to `pilot`.

### 2. Layered slug policy
1. **Structure** (code): 3–32 chars, `a-z 0-9` and single hyphens, not all digits.
2. **Hard-reserved names** (code + DB CHECK): routes, locales, country names, and the `rekebo` prefix. A route collision breaks routing, so these never depend on editable data. The CHECK no longer contains brands or abusive words.
3. **Admin-editable terms** (`reserved_slug_terms`, read-only for the app role, editable by admins with no deploy), each with a match mode:
   - *trust-badge words* (`verified`, `trusted`, `official`, `certified`, `rekebo`) — **contains**, so no shop can fake Rekebo's own truth labels;
   - *government/regulators* (`rura rdb bnr rnp police minict irembo gov government ministry`) — **exact + prefix**;
   - *third-party brands* (`mtn airtel samsung …`) — **exact only**, so authorised dealers can use `mtn-kigali-dealer`;
   - *abusive words* — a **starter list only**; it must be replaced by a reviewed English/French/Kinyarwanda list from a native speaker (not invented by engineering).
   Matching runs on a *normalised* slug (lower-case, leet digits → letters, hyphens removed), so `ver1fied`, `v-e-r-i-f-i-e-d` and `verified` are one word. Known false positive, accepted: any slug *containing* "verified" (e.g. `unverified-…`).
4. The 5,000-term file in the original docs is replaced by this model: a small curated list plus a **report → suspend** path matters more than list size.

### 3. One free slug change, permanent redirects
Slugs stay claimed forever (ADR-0018). The owner gets **one** free change, only while nothing is printed: until the QR kit is first requested (`qr_kit_requested_at`, set by the future QR feature) or 7 days after creation, whichever first. Afterwards it is a support action (`scripts/admin_change_slug.py`, admin role, audited) — never self-service. The old address keeps resolving: the public API resolves *any* claimed slug and returns the canonical one; the web page answers **308** to the canonical URL, so printed kits, shared links and search results never break. A rejected attempt does not consume the free change.

### 4. Boundaries: NISR 2022, staged
Source: NISR's published open-data layers (sectors 416, cells 2,148, villages 14,837; hierarchical ids). Fallback for sectors only: HDX/OCHA COD-AB (2018). Rejected: World Bank 2012-based set (outdated), GADM 2015 (dated; terms restrict commercial use — to confirm). **Licence/attribution must be confirmed with NISR in writing before publishing derived data**; the importer exists and is tested on synthetic data only, because the build sandbox cannot reach NISR's server.
Stages: **sectors now**, cells next, villages only when a feature needs them (few customers know their *umudugudu*). `scripts/import_admin_areas.py` validates everything and always supports `--dry-run`; the first real run must be a dry run whose report (counts, orphans, duplicates, CRS) is read by a human. Districts are linked to our seeded 30 by normalised name and stored as `nisr_id` (our own codes are unchanged).
With polygons loaded, the shop's GPS pin refines its area to **sector precision** automatically; a pin that contradicts the chosen district (or sector) is rejected with `location.area_mismatch` instead of being stored silently; with no polygon (or a pin outside every polygon) the owner's choice stands.

## Consequences
- Pilot shops hit no limits that would bias what we learn; the eventual free tier is ready and tested but dormant.
- Adding a reserved word is a data change; adding a *route* still requires code + migration (a test enforces that the CHECK matches `reserved_slugs.py`).
- Support must handle slug disputes via the admin script; the audit log records old and new values.
- Until the NISR files are imported, `sector` lists are empty and the wizard simply doesn't show the sector picker.
