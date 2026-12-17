# Architecture overview

## 1. System context

```
 Customers / Shops / Field agents / Admins
        │ web (PWA)         │ Android app           │ WhatsApp / SMS
        ▼                   ▼                       ▼
 ┌─────────────┐     ┌─────────────┐        ┌──────────────────┐
 │  frontend/  │     │  mobile/    │        │ WhatsApp Cloud   │
 │  Next.js    │     │  Expo RN    │        │ API · SMS aggreg.│
 └──────┬──────┘     └──────┬──────┘        └────────┬─────────┘
        │  generated OpenAPI client (packages/api-client)      │ webhooks
        └───────────────┬─────────────────────────────────────┘
                        ▼
              ┌────────────────────┐   edge: Caddy (TLS, rate limit, tenant host header)
              │  backend/  FastAPI │   modular monolith — one deployable
              │  modules + workers │
              └──┬─────────┬───────┘
     PostgreSQL+PostGIS   Redis      Object storage (S3 API)       External: PSP, maps tiles, ASR
     (RLS, outbox, ledger) (cache,    ├─ private bucket  (Rwanda)
                           rate lim.) └─ public bucket   (CDN-able, no personal data)
```

## 2. Architectural style

**Modular monolith**, one Python deployable (API + worker processes from the same image), strictly layered modules, communicating in-process through public facades and **domain events written to a transactional outbox**. Reasons: one founder can run it; consistency is easy; modules can later be extracted because their only coupling is facades and events (ADR-0002).

Per-module layout (identical everywhere, so tooling can enforce it):

```
modules/<name>/
  api/       FastAPI routers (thin: parse → call service → map response)
  schemas/   Pydantic request/response models (the OpenAPI contract)
  service/   Use-cases / domain logic; the module's public facade lives in service/__init__.py
  repo/      SQLAlchemy queries; only the module's own tables
  models/    SQLAlchemy ORM models
  events/    Domain events published/consumed by this module
  tests/
```

**Boundary rules (enforced in CI with import-linter):**
1. `api → service → repo → models` only; never upward.
2. A module may import another module's `service` facade or `events`, **never** its `repo`, `models` or `api`.
3. No cross-module foreign-key *joins* in repo code; cross-module reads go through facades (foreign keys in the database are fine).
4. Integrations (`app/integrations/*`) are adapters behind interfaces defined by the consuming module; swapping a vendor never touches business logic.

## 3. Modules (bounded contexts)

| Module | Owns | Key tables |
|---|---|---|
| `identity` | Users, identifiers, sessions, OTP, devices-of-login, consents | users, user_identifiers, sessions, otp_challenges, consents |
| `businesses` | Businesses (providers), memberships, verification tiers, plans link, domains | businesses, memberships, verification_events, business_domains |
| `catalog` | Services/products/parts, categories, checklists, grading scales | catalog_items, categories, checklists |
| `discovery` + `search` + `geo` | Admin-area hierarchy, geo queries, search index abstraction, synonyms | admin_areas, search_synonyms |
| `requests` | Structured requests, fan-out/eligibility, guest handling | requests, request_recipients |
| `quotes` | Honest Quote, comparison, immutable snapshots, attribution | quotes, quote_lines, quote_snapshots |
| `tickets` | Repair tickets, status events, evidence | tickets, ticket_events, ticket_media |
| `devices` | Device registry, models, ownership history, share grants | devices, device_models, device_ownerships, share_grants |
| `passport` | Append-only hash-chained events, QR public views, technician passport | passport_events, public_codes, technician_profiles |
| `reviews` / `disputes` | Reviews, replies, reports, disputes, mediation | reviews, reports, disputes |
| `conversations` | Customer–shop threads, messages, blocks, saved replies, inbound provider messages | conversations, conversation_messages, conversation_reads, conversation_blocks, conversation_saved_replies, inbound_messages |
| `notifications` | Channel-agnostic notifications, templates, preferences, delivery log, outbox consumer | notification_prefs, notification_log, templates |
| `billing` | Plans, entitlements, subscriptions, invoices (manual first) | plans, plan_capabilities, subscriptions, invoices |
| `payments` + `ledger` | PSP abstraction, payment intents, double-entry ledger | payment_intents, ledger_accounts, ledger_entries |
| `parts` / `marketplace` / `inspections` / `fleet` / `intelligence` / `impact` | Later stages (folders exist, empty) | — |
| `media` | Uploads, variants, EXIF stripping, storage tiering | media_assets |
| `audit` | Sensitive-action audit log | audit_log |
| `admin` | Back-office use-cases (verification queue, moderation) | — |

## 4. Request lifecycle

1. Edge (Caddy): TLS, HTTP/2–3, basic rate limiting, request-id, strips untrusted forwarded headers.
2. FastAPI middleware: `request_id` + W3C `traceparent`, locale (`Accept-Language`/user pref), structured logging context.
3. Dependency `current_principal`: validates access JWT → loads principal (user id, session id, scopes). Anonymous allowed on public endpoints.
4. For business-scoped routes (`/v1/businesses/{business_id}/…`): dependency `require_membership(role)` checks membership then opens the DB transaction with `SET LOCAL app.business_id = …` and `app.user_id = …` so **row-level security** is active (second line of defence).
5. Service executes the use-case inside one transaction; any events are inserted into `outbox` in the same transaction.
6. Response: typed Pydantic model; errors are RFC 9457 problem+json with stable machine `code` (the client translates it).
7. Worker: polls `outbox`, dispatches to subscribers (notifications, search indexing, analytics), at-least-once, with idempotent consumers and a dead-letter table.

## 5. Deployment topology

| Environment | Purpose | Data | Where |
|---|---|---|---|
| local | Developer machine | synthetic | Docker Compose |
| preview | Per-PR web preview (optional) | synthetic | free tier, frontend only against staging API |
| staging | Pre-release, pilot rehearsals, load tests | synthetic | Rwanda-hosted VPS (small) |
| production | Real users | real | Rwanda-hosted (primary) + second Rwanda provider for backups |

Single region (Rwanda) with vertical scaling first; horizontal API replicas behind Caddy second; read replica third; extraction of workers fourth. Kubernetes is **not** adopted until there are ≥3 services or a second engineer needs it (ADR-0014 note).

## 6. Data classification (drives hosting and logging)

| Class | Examples | Storage | May leave Rwanda? |
|---|---|---|---|
| C0 Public | Shop name, public page text, catalog item titles, shop logo/cover (EXIF stripped) | Public bucket, CDN | Yes |
| C1 Internal | Aggregate metrics, anonymised model statistics | DB, analytics | Yes (if truly anonymised) |
| C2 Personal | Phone, name, address, device ownership, quotes, messages | Postgres (Rwanda) | **No**, except message delivery via channel providers under authorisation (see review B1) |
| C3 Sensitive | IMEI/serial, receipts, ID documents for verification, evidence photos with personal content, payment references | Postgres field-encrypted / private bucket (Rwanda) | **No** |
| C4 Secrets | Keys, tokens, OTP hashes | Secret store, hashed | Never in logs or repos |

Logs, traces and error reports are **C1 only**: IDs and codes, never phone numbers, names, IMEIs or message bodies (log scrubbing is a tested requirement).
