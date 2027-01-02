# Sprint plan

## 1. Assumptions (edit after Sprint 0 calibration)

| Item | Assumption |
|---|---|
| Team | Founder as the only engineer at start; second engineer from ~Sprint 9 (business doc: month 6); field operations lead from the validation phase; contract designer from S0; native Kinyarwanda copywriter from S2 |
| Cadence | 2-week sprints, Monday start. Planning (Mon, 1 h), mid-sprint check (Wed wk 2, 15 min), demo + retro (Fri wk 2, 1.5 h) |
| Capacity | ~20 productive hours/week ⇒ ~40 h/sprint. **1 point ≈ 2 focused hours** ⇒ **~20–22 points per sprint**. Sprint 1 is half capacity (holidays). Sprint 0 is the calibration sprint; velocity is re-measured at its end |
| Buffer | Sprints 7–10 carry a 5–6 point reserve for pilot support. Never plan above 100% of measured velocity |
| Parallel track | Non-code work with waiting time is tracked in [`long-lead-items.md`](long-lead-items.md) and reviewed every planning |
| Scope control | If velocity < 85% of plan for two sprints, apply the cut ladder in §5 before adding hours |

## 2. Calendar and milestones

| Sprint | Dates | Theme | Milestone at end |
|---|---|---|---|
| S0 | Dec 7 – Dec 18, 2026 | Foundations | **M0** Repo, CI, scaffolds, hosting chosen |
| S1 | Dec 21 – Jan 1 (half capacity) | Identity I | OTP login works end-to-end (dev channel) |
| S2 | Jan 4 – Jan 15, 2027 | Identity II, businesses, Duka v1 | Shop wizard + public page |
| S3 | Jan 18 – Jan 29 | Catalogue, search, admin, agent | **M1** Internal alpha: shops can be onboarded, found, verified |
| S4 | Feb 1 – Feb 12 | Notifications, requests | Guest request fans out to shops |
| S5 | Feb 15 – Feb 26 | Honest Quote | Request → 3 quotes → approve |
| S6 | Mar 1 – Mar 12 | Tickets, reviews, pilot readiness | **M2** Pilot beta: 30 shops onboarded by hand begins (the "learn and prove" phase of the business plan starts here) |
| S6B | Mar 15 – Mar 26 | Conversations (added after S6) | Customer and shop talk without sharing numbers |
| S7 | Mar 29 – Apr 9 | Passport (manual) + pilot support | Device registry, hash chain, QR page |
| S8 | Apr 12 – Apr 23 | Passport completion, Technician Passport, disputes, data rights | **M3** Stage 3 complete |
| S9 | Apr 26 – May 7 | Mobile app I | Customer flows on Android |
| S10 | May 10 – May 21 | Mobile app II (shop mode) | **M4** Android beta (Play internal track) |
| S11 | May 24 – Jun 4 | Hardening and launch gate | **M5** Public launch in Kigali |
| S12 | Jun 7 – Jun 18 | Intelligence v1; dependency upgrade slot | Stage 4 begins; retro on first 12 sprints |
| S13–S24 | Jun 21 – Dec 3 | See §4 | **M6** subscriptions charging (S13); **M7** payments pilot (S18); Fleet/Cheki (S21–S22) |

Honest comparison with the business plan: its 90-day plan reaches 30 live shops by week 10; this plan reaches the **start** of pilot onboarding at week 14 (end of S6) because a solo part-time builder cannot ship requests, quotes, tickets, notifications, and QR documents in four weeks. Validation interviews and field onboarding of the first shops (on Duka pages only, from S3) proceed in parallel, so learning starts earlier than software completeness.

## 3. Sprints 0–12 in detail

Task format: `ID — task (points)`. Every task's acceptance = Definition of Done (`working-agreements.md`) plus the criteria in the exit line.

### Sprint 0 — Foundations (Dec 7–18) ~24 pts

Goal: any change can be built, tested, deployed to staging, and rendered in three languages.

- S0-01 — Repo hygiene: branch protection on `main`, conventional-commit lint, pre-commit (gitleaks, ruff, eslint, prettier), Dependabot config (2)
- S0-02 — Verify and **pin versions** (Python, PostgreSQL/PostGIS, Node, Next.js, Tailwind, Expo SDK, Redis) and record in ADR-0001 addendum; decide PG 17 vs 18 (2)
- S0-03 — Monorepo scaffold: pnpm + Turborepo, `packages/config`, Expo-in-monorepo smoke test (Metro resolution, hoisting) (3)
- S0-04 — Backend scaffold: uv, FastAPI app factory, settings, structlog + PII scrubber, problem+json errors, `/v1/meta/health`, import-linter contracts, pytest + Testcontainers (PostGIS) (3)
- S0-05 — DB foundation: async engine/session, UUIDv7 type, base model, Alembic, roles (`migrator`, `app`, `admin`), RLS helper (`SET LOCAL`), **isolation-test generator** skeleton (3)
- S0-06 — CI: `backend-ci`, `web-ci`, `mobile-ci` skeletons, OpenAPI export + oasdiff gate (3)
- S0-07 — Frontend scaffold: Next.js, Tailwind v4, `next-intl`, token import, "hello" in rw/en/fr; Mobile scaffold: Expo Router, same "hello" (3)
- S0-08 — Packages: `design-tokens` v0 (placeholder palette), `i18n` with key-parity linter, `api-client` generation pipeline (3)
- S0-09 — Hosting decision memo: quotes from TrAC My.cloud, PAIX, ADC, MTN/Liquid; order staging VPS; confirm private object storage option (2)

Non-code: start the 60 validation interviews; run name-clearance checklist (domains, handles, trademark searches); designer brief; book call with a Rwandan technology lawyer.

Exit: `git push` → CI green → staging health endpoint reachable → three-language hello on web and Expo dev build.

### Sprint 1 — Identity I (Dec 21–Jan 1) ~11 pts (half capacity)

> **Status 2026-12-03:** S1-01…S1-05 delivered, plus web and mobile sign-in/account screens and several Sprint 2–3 foundations — see [`sprint-1-report.md`](sprint-1-report.md).

- S1-01 — Users, identifiers, OTP challenge models + migrations (2)
- S1-02 — OTP request/verify endpoints; throttles (phone, IP, daily budget); `NotificationChannel` interface with dev/console adapter (3)
- S1-03 — Sessions, JWT (EdDSA, `kid`), refresh rotation with reuse detection, logout, session list (3)
- S1-04 — Consent ledger model + endpoints; privacy-notice versioning (1)
- S1-05 — **Spike**: WhatsApp Cloud API vs SMS aggregators for Rwanda: sender ID rules, template approval, pricing, delivery rates; recommendation memo (2)

Non-code: Meta business verification started; SMS sender-ID registration started; threat-model workshop (1 h) with security-and-privacy.md.

Exit: sign in via OTP using dev channel on API; tests cover throttles and refresh-reuse revocation.

### Sprint 2 — Identity II, businesses, Duka v1 (Jan 4–15) ~23 pts

> **Status 2026-12-03:** S2-01…S2-07 delivered on `feat/S2-businesses-media-duka` — see [`sprint-2-report.md`](sprint-2-report.md).

- S2-01 — Memberships/roles, invite-by-phone, `require_membership`, RLS on business tables, generated isolation tests (4)
- S2-02 — Plans/capabilities tables + Free plan seed + `entitlements.can()` (2)
- S2-03 — Import Rwanda admin areas; category tree v0 (phones, computers, TV, appliances, solar, parts) (3)
- S2-04 — Media module: signed upload, EXIF strip, variants worker, classification, storage adapters (local + R2) (4)
- S2-05 — Business creation API: slug rules + reserved list (DB CHECK + app), hours, location (3)
- S2-06 — Web: OTP login, shop wizard (mobile-first, <10 min), i18n strings v1 (4)
- S2-07 — Public Duka page (SSR, OpenGraph card for WhatsApp, call/WhatsApp buttons, hours) (3)

Non-code: hire Kinyarwanda copywriter; designer delivers tokens + wizard + Duka page screens.

Exit: a stranger creates a shop on a mid-range Android browser in <10 min and shares the link on WhatsApp with a proper preview.

### Sprint 3 — Catalogue, search, admin, agent (Jan 18–29) ~22 pts — **M1 Internal alpha**

> **Status 2026-12-12:** S3-01…S3-07 delivered on `feat/S3-catalogue-search-admin-agent` (backend, web and mobile) — see [`sprint-3-report.md`](sprint-3-report.md).

- S3-01 — Catalogue items API; template-based "photo to listing" (no AI) (3)
- S3-02 — Search (pg_trgm + unaccent + synonyms), PostGIS nearest, district filter (4)
- S3-03 — Find page (list default, filters, lazy MapLibre) (3)
- S3-04 — Shop dashboard shell + catalogue UI (3)
- S3-05 — Verification tiers, admin verification queue API + UI (4)
- S3-06 — Field-agent mode (web): onboard on behalf of an owner, premises checklist, photos, QR-kit assignment (3)
- S3-07 — Audit log module + admin RBAC (2)

Non-code: field operations lead engaged; first 5 pilot shops commit; QR stand design.

Exit: an agent can onboard and verify a shop in the field; the shop appears in search ranked by distance and tier.

### Sprint 4 — Notifications and requests (Feb 1–12) ~21 pts

- S4-01 — Notification module: templates, preferences, log, WhatsApp + SMS adapters (sandbox) (5)
- S4-02 — Outbox dispatcher + Dramatiq workers + dead letters (3)
- S4-03 — Requests API (guest + registered), guest token, OTP at value moment, guest→account merge (4)
- S4-04 — Eligibility + fan-out to nearby shops; shop notified by WhatsApp/in-app (3)
- S4-05 — Web: request form (photo, fault chips, district), shop inbox (4)
- S4-06 — Opt-in records, quiet hours, one-tap stop (2)

Exit: a guest in a pilot district describes a cracked screen; three shops are notified within a minute.

> **Status 2026-12-13:** S4-01…S4-06 implemented on `feat/S4-notifications-requests`; providers not yet exercised with real sandbox credentials — see [`sprint-4-report.md`](sprint-4-report.md).

### Sprint 5 (built — see [sprint-5-report.md](sprint-5-report.md)) — Honest Quote (Feb 15–26) ~22 pts

- S5-01 — Quote domain: lines, part grade, warranty, validity, states (4)
- S5-02 — Snapshot immutability (DB privileges + trigger), attribution flags, sha256 (3)
- S5-03 — Quote builder (shop, phone-first; templates from catalogue) (4)
- S5-04 — Customer compare view (five factors) + approve/decline + notifications (4)
- S5-05 — Walk-in flow: shop creates request + quote on behalf of customer (3)
- S5-06 — `Idempotency-Key` + `ETag/If-Match` on quote endpoints (2)
- S5-07 — Playwright e2e: request → 3 quotes → approve (2)

Exit: median first-quote time measurable; approved quote is immutable (verified by test attempting UPDATE).

### Sprint 6 — Tickets, reviews, pilot readiness (Mar 1–12) ~22 pts — **M2 Pilot beta**

> **Status 2026-12-16:** built on `feat/S6-repair-tickets-reviews` (backend, web, mobile). See [`sprint-6-report.md`](sprint-6-report.md). Non-code items and the real-phone pilot repair are still open.

- S6-01 — Ticket state machine + events + RLS (4)
- S6-02 — Evidence photos by stage (private bucket, signed URLs) (3)
- S6-03 — Status notifications via customer's chosen channel (2)
- S6-04 — Collection confirmation; job summary + warranty card with QR (image/PDF), labelled "job summary" until accountant confirms receipt rules (4)
- S6-05 — Reviews (gate rules), replies, report flow (3)
- S6-06 — Dashboard home (new requests, active repairs, ready) + insights v0 (counts) (2)
- S6-07 — Pilot kit: onboarding script, QR kits, baseline events for metrics (2)
- S6-08 — Staging load smoke (k6), backups configured to second provider (2)

Non-code: PSP onboarding paperwork submitted (long lead); NCSA registration filed; Meta templates approved.

Exit: end-to-end repair of a real phone at a pilot shop, with evidence and a review.

### Sprint 6B — Conversations ~22 pts

> **Status 2026-12-17:** built as its own sprint after S6, see [`sprint-6b-report.md`](sprint-6b-report.md). The two-week calendar shift for S7 onward has been applied in §2 (2026-12-18); later sprint headings keep their original dates until each is replanned. Rationale and non-goals: [`shop-features-backlog.md`](shop-features-backlog.md) §1.

Goal: a customer and a shop can talk about one request, quote or repair inside Rekebo, and either side can answer from WhatsApp, SMS or the app, without either seeing the other's phone number unless they chose to share it.

- C-01 — Conversation domain: one thread per customer and shop per request (later also per ticket); messages, participants, read state; RLS on `business_id` and customer ref; generated isolation tests (4)
- C-02 — Messages API: send, list (cursor), mark read; `Idempotency-Key`; photo attachments through the media module; per-thread and per-phone rate limits; length limits (3)
- C-03 — Channel bridge: a new message notifies the other side through the notification module (WhatsApp/SMS/in-app, preferences and quiet hours respected); a reply on WhatsApp lands in the thread (inbound webhook, 24-hour window rules, signed and idempotent by provider message id) (5)
- C-04 — Safety and privacy: masked contact by default (reuses the consent-based phone reveal), report message, block sender, admin view through the moderation queue with audit, retention rules, no message bodies in logs or notification logs (3)
- C-05 — Web: shop inbox and customer thread screens, unread counts, quick replies in rw/en/fr ("I am on my way", "Part arrives tomorrow"), thread link from quote and request pages (4)
- C-06 — Mobile: thread screens and unread badge, quick replies (3)

Out of scope on purpose: voice notes, group chats, typing indicators, read receipts shown to customers, websockets (polling or server-sent events first), shop-to-shop chat, chatbots.

Exit: a customer asks a question under a quote on the web, the shop answers by WhatsApp reply, the answer appears in the customer's thread, neither phone number was shown, and a blocked sender can no longer write.

Placement (decision needed): threads attach to quotes (S5) and tickets (S6), so the earliest sensible slot is after S6. Inserting it as its own sprint moves S7 onward by two weeks; the alternatives are to take C-01, C-02 and C-05 into S7 in place of the pilot reserve and ship the WhatsApp bridge later, or to defer to Stage 4. Whichever is chosen, update the calendar in §2. Inbound WhatsApp needs Meta approval for the business number: add it to [`long-lead-items.md`](long-lead-items.md) now.

### Sprint 7 — Passport (manual) + pilot support (Mar 29–Apr 9) ~22 pts

> **Status 2026-12-18:** built, see [`sprint-7-report.md`](sprint-7-report.md). Design: [ADR-0025](../adr/0025-device-passport.md).

- S7-01 — Device models seed, devices registry, ownership history, **encrypted IMEI/serial + blind index** (4)
- S7-02 — Passport events: canonical JSON, hash chain, platform signature, nightly verify, `public_code` (4)
- S7-03 — Register-device flow (receipt photo, guided battery/storage questions → labelled Reported) (3)
- S7-04 — Closing a ticket automatically records a verified service event (2)
- S7-05 — Public QR page (redacted) + share grants (3)
- S7-R — Pilot support and bug-fix reserve (6)

Exit: scan a QR on a warranty card and see a redacted, verifiable history.

### Sprint 8 — Passport completion, Technician Passport, disputes, data rights (Apr 12–23) ~22 pts — **M3**

> Status: built on `feat/S8-passport-completion` — see [sprint-8-report](sprint-8-report.md). S8-01 was already delivered in Sprint 7.

- S8-01 — Ownership transfer (new owner accepts; previous owner's personal data never transfers) (3)
- S8-02 — Technician profile + Technician Passport page (3)
- S8-03 — Disputes workflow + admin mediation UI (4)
- S8-04 — Weekly shop value summary via WhatsApp + attribution view (3)
- S8-05 — Data-subject rights: export + delete/anonymise pipeline v1 (4)
- S8-R — Pilot reserve (5)

Gate check (business doc Stage 1–3): 30 shops weekly active; quote response median < 2 h; progress toward 500 devices.

### Sprint 9 — Mobile app I (Apr 12–23) ~22 pts

- S9-01 — App shell, OTP auth, SecureStore tokens, generated client, i18n, theme (5)
- S9-02 — Find a fix + request flow (camera, compression, offline outbox) (5)
- S9-03 — Quote compare/approve, ticket tracking (4)
- S9-04 — Push (FCM) + App Links deep links (3)
- S9-05 — CI dev builds + Maestro smoke (2)
- S9-R — Pilot reserve (3)

Hiring trigger: second engineer onboarded (backend/mobile).

### Sprint 10 — Mobile app II, shop mode (Apr 26–May 7) ~22 pts — **M4 Android beta**

- S10-01 — My Devices, Passport view, register device (4)
- S10-02 — Shop mode: inbox, quote builder, ticket transitions (6)
- S10-03 — Offline robustness: queue replay, resumable uploads, conflict UX (4)
- S10-04 — Low-end device perf pass (startup, memory, bundle) (3)
- S10-05 — Play Console internal track, listing in three languages (2)
- S10-R — Pilot reserve (3)

### Sprint 11 — Hardening and launch gate (May 10–21) ~22 pts — **M5 Public launch (Kigali)**

- S11-01 — Pen-test prep and fixes: auth, isolation, media, public Passport (5)
- S11-02 — MFA (TOTP/passkey) for staff and admins (3)
- S11-03 — Observability: dashboards, alerts, GlitchTip, scrubbing tests (3)
- S11-04 — Backup restore drill + runbooks (deploy, rollback, breach) (3)
- S11-05 — Perf and a11y budgets in CI; fix findings (3)
- S11-06 — Production on Rwanda hosting; migration rehearsal (3)
- S11-07 — Launch checklist: NCSA registration, privacy notice, terms, support playbook (2)

Launch gate: all items in `security-and-privacy.md` §5 satisfied.

### Sprint 12 — Intelligence v1; upgrade slot (May 24–Jun 4) ~22 pts

Built — see [sprint-12-report.md](sprint-12-report.md) and the [S0–S12 retro](retro-s0-s12.md).

- S12-01 — Model profiles (Know Your Device) + admin curation (4)
- S12-02 — Truth Label component library enforced across API fields, web, mobile (4)
- S12-03 — Guided health checks (Q&A + screenshot as Reported) (3)
- S12-04 — Reminders (warranty/battery) scheduler with opt-in (3)
- S12-05 — Impact Ledger v0 (labelled estimates) (2)
- S12-06 — Dependency/SDK upgrade slot (Expo, Next, Tailwind, Python deps) (3)
- S12-07 — Retro on S0–S12; recalibrate velocity and the plan (1)
- S12-R — Slack/overflow (2)

## 4. Sprints 13–24 (epics; detailed in planning after S12 retro)

| Sprint | Dates | Epic | Outcome |
|---|---|---|---|
| S13 | Jun 7–18 | Billing and entitlements live | Plans UI, manual mobile-money invoicing, Rekebo Proof guarantee, premium subdomain, ledger tables created (**M6**) |
| S14 | Jun 21–Jul 2 | Parts Radar I | Supplier onboarding, parts catalogue with compatible models, last-confirmed timestamps |
| S15 | Jul 5–16 | Parts Radar II + recommendations | Reserve/request to several suppliers; Repair Recommendation Engine (six factors); Repair-or-Replace Advisor v1 |
| S16 | Jul 19–30 | Payments I | PSP adapter (sandbox), webhooks, payment intents, ledger postings |
| S17 | Aug 2–13 | Payments II | Milestone deposits ("Hold" via PSP), reconciliation, refunds tied to disputes |
| S18 | Aug 16–27 | Payments III + commission | Commission switch-on with attribution audit, payout reports, Stage 6 gate (**M7**), upgrade slot |
| S19 | Aug 30–Sep 10 | Second-Life I | Graded A–D listings, seller-declared vs inspected |
| S20 | Sep 13–24 | Second-Life II | Trade-in/upgrade flow, Device Value Tracker (ranges + confidence + date), resale share view |
| S21 | Sep 27–Oct 8 | Fleet | Organizations, bulk import, group quotes, department reports |
| S22 | Oct 11–22 | Cheki | Inspector onboarding, checklists, fee split in ledger |
| S23 | Oct 25–Nov 5 | Secondary cities and scale | Agent payout automation, city ops dashboards, read replica, Kiswahili locale prep |
| S24 | Nov 8–19 | Voice and companion spike | Sauti pilot, Android companion-agent feasibility, upgrade slot, Stage 8 plan, regional pilot readiness review |

> **S24 status 2026-12-30:** built, see [`sprint-24-report.md`](sprint-24-report.md). Voice stays off until H-100.
>
> **S13 status 2026-12-23:** built, see [`sprint-13-report.md`](sprint-13-report.md). Charging is not live until H-50 to H-55 are done.
>
> **S14 status 2026-12-23:** built, see [`sprint-14-report.md`](sprint-14-report.md). Recruiting suppliers is H-58.
>
> **S15 status 2026-12-24:** built, see [`sprint-15-report.md`](sprint-15-report.md).
> **S16 status 2026-12-24:** built against a sandbox provider (no licensed aggregator yet, L-08), see [`sprint-16-report.md`](sprint-16-report.md).
>
> **S17 status:** built against the sandbox provider (L-08 still open), see [`sprint-17-report.md`](sprint-17-report.md).

## 5. Scope-cut ladder (apply in this order if behind)

1. French copy after launch (keep rw + en).
2. Technician Passport page → profile data only.
3. WhatsApp menu bot → templated notifications only.
4. Disputes workflow → admin-handled via ticket notes.
5. Map view → list only.
6. Mobile shop mode → shops use PWA; mobile stays customer-only until after launch.
7. Weekly shop summary → manual export for pilot.

Never cut: tenant isolation tests, consent ledger, backups, idempotency, Truth Labels, evidence rules for reviews.

## 6. Stage gates → what we measure

Baseline analytics events are added in S6 so every gate in `01-product-requirements.md` §4 is measurable by SQL: weekly active shops, quotes per request, time to first quote, acceptance rate, devices registered, verified service events, 90-day owner retention, dispute rate.

## 7. Sprints 25 onwards (added 2026-12-30 after a codebase review)

Order matters more than dates. S25 comes before launch. Social work (S29 to S33) goes beyond the Stage 1 to 8 map and adds to risk R12, so start it only when pilot shops are active. Same capacity and Definition of Done as above.

| Sprint | Nominal dates | Theme |
|---|---|---|
| S25 | Nov 22 – Dec 3, 2027 | Correctness and security fixes |
| S26 | Dec 6 – Dec 17 | Standalone repositories and Docker |
| S27 | Dec 20 – Dec 31 | Delivery and operations |
| S28 | Jan 3 – Jan 14, 2028 | Discoverability, size budget, documentation |
| S29 | Jan 17 – Jan 28 | Follow, consent and feed |
| S30 | Jan 31 – Feb 11 | New arrivals |
| S31 | Feb 14 – Feb 25 | Community |
| S32 | Feb 28 – Mar 10 | Sponsored promotion |
| S33 | Mar 13 – Mar 24 | Deals, events and more categories |
| S34 | Mar 27 – Apr 7 | Design integration: shared components and the customer journey |
| S35 | Apr 10 – Apr 21 | Design integration: shop owner screens |
| S36 | Apr 24 – May 5 | Design integration: remaining screens, icons and visual checks |

### Sprint 25 — Correctness and security fixes ~21 pts
- S25-01 — Web voice recording is blocked by `Permissions-Policy: microphone=()` in `next.config.ts`; allow `self` and test in a browser (1)
- S25-02 — `alembic check` fails: `migrations/env.py` does not import the commission model, so autogenerate proposes dropping `commission_reviews`; fix it and the remaining drift, then run the check in CI (3)
- S25-03 — Webhook secrets travel in the query string (`sms-inbound`, `sms-dlr`) and Caddy logs request URIs; redact in the log format and rotate the secrets (2)
- S25-04 — Web Content-Security-Policy (planned for S11, still missing) (3)
- S25-05 — Edge or application rate limits for public endpoints; the Caddyfile has none (3)
- S25-06 — Metrics are per process while gunicorn runs several workers; aggregate them (3)
- S25-07 — Clear the Pillow advisory (CVE-2026-137940) and `pnpm audit` highs; make `pip-audit` blocking (3)
- S25-08 — Find the handle that keeps Jest open and remove `forceExit` (1)
- S25-09 — Speed up database tests (152 took about 290 s locally): template database or parallel run (2)

Exit: `alembic check` and audits pass in CI; voice records in a real browser.

### Sprint 26 — Standalone repositories and Docker ~20 pts
> Built 2026-12-30 on `chore/S26-standalone-docker`. Images are verified only by the `docker` workflow; check its run before closing.

- S26-01 — Per-app workflows, hooks, ignore files and settings (5)
- S26-02 — `tools/export-repo.mjs`, drift check and `standalone` workflow (5)
- S26-03 — Backend and web production images; mobile Metro and check image; `.dockerignore` (5)
- S26-04 — Root and per-app Compose with health checks, migrations, worker and file watch (5)

Exit: `docker` and `standalone` workflows green; `docker compose up --build --watch` works on a developer machine.

> **S26 follow-up 2026-12-31:** production wiring fixed and parts of S27-02, S27-04 and S27-05 pulled forward, see [`sprint-26-report.md`](sprint-26-report.md).

### Sprint 27 — Delivery and operations ~21 pts
- S27-01 — Create the three repositories from the export; branch protection, secrets, variables (3)
- S27-02 — Contract sync: backend publishes `openapi.json` and reserved slugs; web and mobile open an update PR (4)
- S27-03 — One source for shared packages after the split (publish to GitHub Packages), so i18n and validators cannot drift (5)
- S27-04 — Deploy workflows for staging and production with rollback (H-26) (5)
- S27-05 — Secret files for JWT and Passport keys in production Compose; worker health check from the heartbeat (2)
- S27-06 — Alert relay to the on-call phone (H-25) (2)

Exit: a tagged release reaches staging from each repository.

### Sprint 28 — Discoverability, size budget, documentation ~22 pts
- S28-01 — `robots.txt`, `sitemap.xml`, indexing policy (shop-features-backlog §3) (3)
- S28-02 — Locale-prefixed platform pages with `hreflang` (3)
- S28-03 — Service worker and offline page; documented in A7 but not built (5)
- S28-04 — Make room in the Android bundle (about 4,640 of 4,800 KB) before social screens (5)
- S28-05 — Documentation matches the code: README status, ADR index (0037, 0041–0043 missing), Ansible and workflows that do not exist, Redis rate limiting, route groups (3)
- S28-06 — Kinyarwanda for launch-critical screens (3,587 of 3,606 keys awaiting) (3)

### Sprint 29 — Follow, consent and feed ~21 pts
- S29-01 — ADR-0046: social objects, ranking, moderation, retention (2)
- S29-02 — Follow shops, device models and categories (4)
- S29-03 — Separate, revocable marketing consent per channel, with proof and source (4)
- S29-04 — Marketing send rules: none 19:00–07:00 without explicit agreement; free stop/unsubscribe words and links in at least two languages; stop within 24 h and confirm; sender and data source shown (RURA 001/R/STD-CMR/RURA/018, articles 7 and 9–15) (5)
- S29-05 — In-app feed, newest first, from followed items (web and mobile) (6)

Exit: a follower sees a shop's post; nobody gets a promotion without opting in.

Status: built on `feat/S29-follow-consent-feed` (see `sprint-29-report.md`). Sends stay off until H-104 and H-106.

### Sprint 30 — New arrivals ~22 pts
- S30-01 — Arrival posts by verified shops: phone, laptop, shoes, clothes; photos, price, stock, condition (5)
- S30-02 — Categories for footwear and clothing, as data (2)
- S30-03 — Upcoming drops with "Notify me" and a countdown (5)
- S30-04 — Notify matching followers (push and in-app first; frequency cap) (4)
- S30-05 — Restock and price-drop alerts on saved items (4)
- S30-06 — "You own an older model" suggestion from My Devices, opt-in only, linked to trade-in (2)

Status: built on `feat/S30-new-arrivals` (see `sprint-30-report.md`). Behind `SOCIAL_ENABLED`.

### Sprint 31 — Community ~22 pts
Delivered; see [sprint-31-report.md](sprint-31-report.md).
- S31-01 — Before-and-after repair stories, published only with the customer's consent, metadata stripped (6)
- S31-02 — Public questions and answers on posts, with report, block and a moderation queue; 24 h complaint acknowledgement (7)
- S31-03 — Saves, helpful marks and share cards for WhatsApp status (5)
- S31-04 — Shop page tab for posts with a small post view counter, keeping the no-JavaScript public page (4)

### Sprint 32 — Sponsored promotion ~21 pts
- S32-01 — Campaigns with budget, district and category targeting; no targeting from private device or repair data (7)
- S32-02 — Always labelled "Sponsored"; verified shops only; never outranks quality thresholds or hides reviews (business rule 5) (3)
- S32-03 — Staff approval and prohibited-content rules (4)
- S32-04 — Manual mobile-money billing and honest reports (views, taps, enquiries) (7)

### Sprint 33 — Deals, events and more categories ~22 pts
- S33-01 — Group deals: a price unlocks when enough buyers commit; no money held by Rekebo (7)
- S33-02 — Repair days and e-waste drop-off events with sign-up (5)
- S33-03 — Repairability notes per model from verified repairs, above the Stage 8 data bar (5)
- S33-04 — Cobbler and tailor repair requests through the existing quote flow (5)

### Sprint 34 — Design integration I: shared components and customer journey ~22 pts
Rules for S34 to S36: [`design-system.md`](../architecture/design-system.md). A screen is done when it uses tokens and shared components, has been checked in light and dark at 360 px wide, and its strings fit in Kinyarwanda, English and French.

- S34-01 — Screen inventory for web and mobile: which screens still style elements by hand (1)
- S34-02 — Shared web components: button, field, select, checkbox, card, badge, page header, empty, loading and error states (5)
- S34-03 — The same shared components on mobile (4)
- S34-04 — Find, shop page, request wizard and quote comparison (5)
- S34-05 — Repairs, devices, passport, messages, sign-in and account (5)
- S34-06 — Signed-in web navigation that fits a phone without sideways scrolling (2)

Exit: a customer can go from finding a shop to collecting a repair without meeting an old-style screen.

### Sprint 35 — Design integration II: shop owner screens ~21 pts
- S35-01 — Dashboard and weekly summary (4)
- S35-02 — Requests, quote builder and counter flow (6)
- S35-03 — Repair tickets and technician view, with stitched progress on web and mobile (5)
- S35-04 — Catalogue, verification, team, billing and payouts (6)

Exit: a pilot shop runs a normal day on the new design, on web and on a low-end Android phone.

### Sprint 36 — Design integration III: remaining screens and quality ~22 pts
- S36-01 — Admin, agent, fleet, marketplace, trade-in, inspection and community screens (9)
- S36-02 — Replace the 1.3 MB icon font with a small set of Rekebo icons (3)
- S36-03 — Mobile body font decision and removal of hard-coded colours (2)
- S36-04 — Screenshot tests for key screens in light and dark, and contrast checks in CI (5)
- S36-05 — Accessibility pass: WCAG 2.2 AA, 200% text, screen readers, reduced motion (3)

Exit: no screen has hand-picked colours; web and mobile size budgets and Lighthouse checks pass.

Later, only with evidence of demand: short video, live selling, creator referrals.

### New human tasks
| Id | Task | Blocks |
|---|---|---|
| H-103 | Revoke the GitHub token pasted in chat for this review, and every earlier one still open | Repository safety |
| H-104 | Counsel: how the RURA unsolicited-communications rules (article 6 is broadly worded) and Law 058/2021 apply to opted-in promotions and in-app posts | S29 sends |
| H-105 | Counsel: whether shops need an e-waste licence under RURA regulation 002 of 2018, or its successor | Refurbishing and drop-off events |
| H-106 | Approve WhatsApp marketing templates and check current Meta pricing and limits | WhatsApp promotions |
| H-116 | Check the Ubudozi name and sewn-crack mark for existing trademarks, and commission a final logo | Public brand claims |
| H-117 | Test the design on real low-end Android phones with shop owners and customers in Kigali | S36 exit |
