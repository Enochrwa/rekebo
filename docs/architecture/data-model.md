# Data model

Supersedes business-doc Appendix B (starter). Names are `snake_case`, tables plural. Every table has `id uuid pk (v7)`, `created_at`, `updated_at timestamptz`; soft-delete tables add `deleted_at`.

## 1. Conventions (one-way doors — see ADR-0010)

| Topic | Rule |
|---|---|
| IDs | UUIDv7 primary keys. Anything printed, scanned or shared (QR, links, warranty cards) uses a separate `public_code` (12-char Crockford base32, ≥60 bits, unique). Never expose sequential ids. |
| Money | `amount BIGINT` whole currency units + `currency CHAR(3)`; no floats; RWF today, UGX/KES/TZS ready. |
| Time | `timestamptz` UTC. Opening hours stored as local times + IANA timezone. |
| Phone | `E.164` normalised in `user_identifiers`. A user can have several identifiers (phone, WhatsApp id, email). Shared phones are allowed only through staff accounts, never shared logins. |
| Country | `country_code CHAR(2)` on users, businesses, organizations, admin_areas; default `RW`. |
| Languages | `lang` on user, business and request; user-generated text has `lang` plus optional `translations jsonb`. |
| Enums | Postgres `text` + CHECK constraint (not native enums) so values can be added without painful migrations; Python enums mirror them. |
| Tenancy | Business-owned rows carry `business_id`; RLS policy `business_id = current_setting('app.business_id')::uuid` (see §3). |
| PII | Only in mutable tables (users, user_identifiers, addresses, customers' names). **Never in `passport_events` payloads, logs or analytics.** |
| Schema changes | Expand → migrate → contract. Never rename/drop in the same release that stops using a column. |

## 2. Entity groups

**Identity** — `users(id, display_name, lang, country_code, status)`, `user_identifiers(user_id, kind[phone|whatsapp|email], value_normalised, verified_at, is_primary)`, `sessions(user_id, refresh_hash, family_id, device_label, last_seen, revoked_at)`, `otp_challenges(identifier, code_hash, channel, attempts, expires_at)`, `consents(subject_user_id, purpose, version, granted_at, revoked_at, evidence)`, `roles_platform(user_id, role)` for admin/agent/moderator.

**Providers** — `businesses(id, slug, name, category_id, country_code, location geography(Point), admin_area_id, lang, verification_tier, status, plan_id, public_code)`, `memberships(user_id, business_id, role)`, `business_hours`, `business_domains(business_id, host, kind[path|subdomain|custom], verified_at)`, `verification_events(business_id, tier, by_user_id, evidence_media_ids, at)`.

**Customers-side orgs** — `organizations(id, name, kind[school|clinic|ngo|office], country_code)`, `organization_members`. Used by Fleet (Stage 7) but exists now so device ownership is future-proof.

**Catalogue** — `categories(id, parent_id, kind[service|product|part|device], slug, names jsonb)`, `catalog_items(business_id, type, category_id, title, lang, price_min, price_max, currency, grade, stock, last_confirmed_at, compatible_model_ids[])`, `checklists`, `grading_scales` (category-neutral data; new categories need rows, not code).

**Geo** — `admin_areas(id, country_code, level, parent_id, name_rw, name_en, name_fr, geom, code)`.

**Requests & quotes** — `requests(id, requester_user_id, device_id?, category_id, fault_code?, description, lang, location, admin_area_id, urgency, status, created_by_business_id?)`, `request_recipients(request_id, business_id, notified_at, viewed_at, status)`, `quotes(request_id, business_id, status, valid_until)`, `quote_lines(quote_id, kind[labour|part|other], description, part_grade, amount, currency)`, `quote_snapshots(quote_id, body jsonb, attribution[platform|shop_owned], approved_by, approved_at, sha256)` — immutable (no UPDATE/DELETE grant).

**Tickets** — `tickets(quote_snapshot_id, business_id, customer_user_id, device_id, status, technician_user_id)`, `ticket_events(ticket_id, from_status, to_status, actor, note, at)`, `ticket_media(ticket_id, media_id, stage)`.

**Devices & Passport** — `device_models(id, brand, name, specs jsonb, support_until, strengths, limits)`, `devices(id, public_code, model_id, category_id, serial_enc, serial_blind_idx, imei_enc, imei_blind_idx, purchase jsonb, status)`, `device_ownerships(device_id, owner_type[user|organization], owner_id, valid_from, valid_to, transfer_id?)`, `share_grants(device_id, grantee_type, grantee_id, scope[], expires_at, revoked_at)`, `passport_events` (see §4), `technician_profiles(user_id, skills, certifications)` (owned by the user, portable across businesses).

**Trust** — `reviews(ticket_id, rating, text, lang, verified, reply_text)`, `reports(subject_type, subject_id, reason, reporter_user_id, status)`, `disputes(ticket_id, reason, status, mediator_user_id, resolution)`, `audit_log(actor, action, entity_type, entity_id, at, ip_hash, meta jsonb)`.

**Notifications** — `notification_prefs(user_id, channel_order[], quiet_hours, topics_off[])`, `templates(key, lang, channel, body, meta_template_id?)`, `notification_log(user_id, channel, template_key, status, provider_ref, at)` (no message bodies stored for C2 content beyond template key + variables hash).

**Billing & money** — `plans(id, code, price, currency, interval)`, `plan_capabilities(plan_id, capability, value jsonb)`, `subscriptions(business_id, plan_id, status, period_start, period_end)`, `invoices`, `ledger_accounts(id, owner_type, owner_id, kind[asset|liability|revenue|expense|clearing], currency)`, `ledger_entries(txn_id, account_id, direction[debit|credit], amount, currency, ref_type, ref_id, at)` with a constraint trigger: every `txn_id` balances to zero per currency. `payment_intents(business_id?, customer?, amount, status, provider, provider_ref, idempotency_key)`.

**Platform** — `outbox(id, topic, payload jsonb, created_at, processed_at, attempts)`, `dead_letters`, `idempotency_keys(key, principal, request_hash, response, expires_at)`, `feature_flags(key, rules jsonb)`, `media_assets(id, classification, bucket, key, sha256, owner_ref, variants jsonb, scanned_at)`.

## 3. Row-level security

- Application connects as role `rekebo_app` (**not** owner, no `BYPASSRLS`). Migrations run as `rekebo_migrator`. Back-office jobs use `rekebo_admin` via an explicit, audited code path.
- Per request/transaction: `SET LOCAL app.user_id = '…'; SET LOCAL app.business_id = '…';`
- Policies: business-scoped tables `USING (business_id = current_setting('app.business_id', true)::uuid)`; customer-scoped tables `USING (customer_user_id = current_setting('app.user_id', true)::uuid OR …membership clause…)`.
- **Test rule:** for every business-scoped table a generated test inserts rows for two businesses and proves each principal sees only its own, for SELECT/UPDATE/DELETE. CI fails if a table with a `business_id` column lacks a policy.

## 4. Passport events: append-only, tamper-evident, erasure-safe

```
passport_events(
  id uuid, subject_type text, subject_id uuid,         -- 'device' now; others later
  seq bigint,                                           -- per-subject sequence (unique with subject)
  type text, schema_version int,
  payload jsonb,                                        -- NO direct personal data; pseudonymous refs only
  truth_label text,                                     -- measured|inspected|reported|manufacturer|estimated
  recorded_by_type text, recorded_by_id uuid,           -- business | user | system
  signer_type text,                                     -- 'platform_on_behalf' now; 'tenant_key' later
  prev_hash bytea, hash bytea, signature bytea, key_id text,
  occurred_at timestamptz, recorded_at timestamptz
)
```

- `hash = SHA-256(prev_hash || canonical_json(event_without_hash_and_signature))` using RFC 8785 canonical JSON; verified by a nightly job and on public QR view.
- `UPDATE`/`DELETE` revoked from `rekebo_app`; corrections are new events of type `correction` referencing the old one.
- **Erasure strategy:** payloads reference `device_id`, `business_id` and pseudonymous `actor_ref` only. A deletion request removes/anonymises rows in `users`, `user_identifiers`, owner names and media; events remain valid because they never contained that data. Owner-added free-text notes live in a separate mutable `device_notes` table and are linked, not embedded.
- Event types (versioned): `registered`, `assessed`, `inspected`, `repaired`, `part_replaced`, `upgraded`, `transferred`, `warranty_added`, `correction`, `disposed`.

## 5. Sensitive-field encryption

IMEI/serial: AES-256-GCM, per-record data key wrapped by a key-encryption key (KEK) from the secret store (`key_id` stored for rotation). A **blind index** (`HMAC-SHA256(pepper, normalised value)`) enables exact-match lookups (duplicate/stolen checks) without decrypting. Neither the KEK nor the pepper lives in the database.

## 6. Search model

`catalog_items` and `businesses` feed a denormalised `search_documents` view (title, category path, synonyms, admin area, geohash, verification tier). v1 uses `pg_trgm` + `unaccent` + synonyms; the `SearchBackend` interface lets Meilisearch/Typesense replace it at Stage 5 without changing callers.

## 7. Data retention (defaults; confirm with counsel)

| Data | Retention |
|---|---|
| OTP challenges | 24 h |
| Sessions | 90 days after last use |
| Guest requests with no signup | 12 months then anonymised |
| Tickets, quotes, reviews | 7 years (tax/consumer disputes) — personal fields anonymised on erasure where law allows |
| Evidence photos | 24 months after ticket close |
| Chat text and photos | 24 months after the thread goes quiet (confirm with counsel) |
| Inbound provider message ids | 30 days |
| Audit log | 5 years |
| Logs | 30 days (scrubbed) |

## Sprint 5 as built (quotes)
Differences from the sketch above; see ADR-0022.
- `quotes`: `status` adds `declined`, `not_chosen`, `withdrawn`, `superseded`; `customer_ref` (RLS key as on `requests`), `revision`, `content_hash`, `sent_after_seconds`, `walk_in`, `supersedes_id`. Content is frozen by trigger once sent.
- `quote_lines`: `kind` labour/part/other, `part_grade` required exactly when `kind = part`, `amount = quantity × unit_amount` enforced by CHECK; editable only while the quote is a draft.
- `quote_snapshots`: one per request and per quote; JSONB body + SHA-256 + `attribution` (`platform`/`shop_owned`) and `attribution_basis`; no UPDATE/DELETE/TRUNCATE for any role.
- `requests.created_by_business_id` (walk-in), `requests.status` gains `approved`, `request_recipients.status` gains `selected`.

## Sprint 6B as built (conversations)
See ADR-0024. `conversations` (one per request and shop, keyed for RLS by `business_id` and `customer_ref`), `conversation_messages` (per-thread `seq`), `conversation_reads`, `conversation_blocks`, `conversation_saved_replies`, `inbound_messages` (provider id, hashed phone, outcome; no text), `whatsapp_windows` (last inbound per hashed phone). `reports` now also covers messages and may have a pseudonymous guest reporter.

## Sprint 7 as built

Tables added by migration `20261217_0010`: `device_models`, `devices`, `device_ownerships`, `device_notes`, `device_repairs`, `share_grants`, `device_transfers`, `passport_events`, `passport_verifications`. Identifier columns are `*_enc` (AES-GCM, record-bound), `*_blind_idx` (HMAC) and `enc_key_id`. `passport_events` is insert-only for all roles (trigger) and unique on `(subject_id, seq)`. Differences from §4/§5: one chain per device (`chain_seq`, `chain_head` on `devices`), and a `device_repairs` table that ties one request to one event so a replay cannot write twice. See [ADR-0025](../adr/0025-device-passport.md).

## Sprint 12 (migration 0014)
`device_model_profiles` (public when published), `health_checks`, `reminder_prefs`, `reminders` (private, forced row security). `device_models` gained row security: everyone reads, only the system role writes. See [ADR-0031](../adr/0031-intelligence-v1.md).

## Sprint 13 (migration 0015)
`billing_settings`, `billing_accounts`, `subscriptions`, `invoices`, `proof_windows`, `ledger_accounts`, `ledger_entries`. Shops read their own billing rows; only the system role writes. See [ADR-0032](../adr/0032-billing-manual-mobile-money.md).

**Parts Radar (S14)** — `supplier_profiles(business_id, status[pending|approved|rejected|suspended], about, delivers, delivery_note)`, `supplier_parts(business_id, category_id, title, brand, sku, part_grade, price, currency, stock_qty, warranty_days, status, last_confirmed_at)`, `supplier_part_models(part_id, device_model_id)`, `part_reports(part_id, reporter_business_id, reason, resolved_at)`, `part_searches(business_id, device_model_id, category_id, day, unmet)`, `part_search_usage`. All carry `business_id` with forced RLS; only the system role writes. See [ADR-0033](../adr/0033-parts-radar.md).

**Part requests (S15)** — `part_requests(business_id, category_id, device_model_id, title, quantity, max_price, status[open|reserved|collected|cancelled|expired], expires_at)`, `part_request_lines(business_id = supplier, requester_business_id, request_id, part_id, status[asked|held|chosen|collected|declined|released], price, held_qty, hold_until)`. Forced RLS; only the system role writes. See [ADR-0034](../adr/0034-reservations-and-recommendations.md).

## Sprint 16 (migration 0018)
`payment_intents` (one attempt per invoice open at a time; `business_id`, forced RLS, shop reads, system writes) and `payment_provider_events` (system only; unique `(provider, event_id)`). New ledger accounts: `psp_clearing`, `psp_fees`, `unapplied_receipts`. See [ADR-0035](../adr/0035-online-payment-collection.md).

**Commission (S18)** — `deposits.commission_bps, commission_basis` (frozen), `money_transfers.commission`, `commission_terms(business_id, version, rate_bps)`, `commission_reviews(business_id, ticket_id, status[open|upheld|rejected])`, `commission_rebates(business_id, review_id, amount, provider_ref)`. Forced RLS; only the system role writes. See [ADR-0037](../adr/0037-commission-payouts-stage-gate.md).

## Sprint 19 (migration 0021): Second-Life

| Table | Holds | Row security |
|---|---|---|
| `device_listings` | One used device for sale by a shop: declared checklist and grade, inspection, photos, optional Passport link and hand-over | Shop reads its own; only server code writes |
| `listing_reports` | One open report per person per listing | Same |

`media_assets.purpose` also allows `listing_photo` (public).

## Sprint 20 (migration 0022): trade-ins

| Table | Holds | Row security |
|---|---|---|
| `trade_ins` | A person's request for offers on a device: checklist, grade, district, optional upgrade target, state | Server code only |
| `trade_in_offers` | A shop's offer and any revised amount | Shop reads its own; only server code writes |

`share_grants.scope` also stores `value`; the API reports it as `value_included`. See [ADR-0039](../adr/0039-trade-in-and-device-value.md).

## Sprint 21 (migration 0023): Fleet
| Table | Holds | Access |
|---|---|---|
| `organizations`, `organization_members`, `organization_invitations`, `organization_departments` | The institution, its people and departments | Server code only |
| `fleet_devices` | The organisation's notes on a Passport it owns: tag, custodian, department, price, date | Server code only |
| `fleet_requests`, `fleet_request_lines` | A group repair request and one line per device | Server code only |
| `fleet_quotes`, `fleet_quote_lines` | A shop's price per line | Shop reads its own quotes; only server code writes |

## Follow, feed and offers consent (Sprint 29, migration 0027)

- `follows` (person-owned, forced RLS): `user_id`, `target_kind`, `target_id`, `promos_muted`.
- `shop_posts` (tenant, forced RLS): text, optional category and device model, up to 4 photos,
  `published | removed | hidden`.
- `post_reports` (system role only), `post_promotions` (counts only; shops read, never write).
- `marketing_consents`: one row per grant, revocable once by trigger, no delete.

## New arrivals (Sprint 30, migration 0028)

All five tables force RLS.

- `arrivals` (shop-owned): category, model, price, `lowest_price`, stock, sizes, photos, status,
  `released_at`, `announced_at`.
- `arrival_watches` (person-owned): a saved item or a drop reminder.
- `arrival_preferences` (person-owned): follower alerts, push, upgrade suggestions.
- `arrival_alerts` (person-owned): what was sent, for repeats and caps.
- `arrival_reports`: one per person and arrival.
