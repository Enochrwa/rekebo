# Product requirements

Source: *Rekebo Business Description v1.0*. Priorities follow MoSCoW. "Stage" = build stage from business doc §14.1; "Sprint" = first sprint that delivers it (see `delivery/sprint-plan.md`).

## 1. Scope

**In scope for the first public release (end of Sprint 11):** Duka pages, discovery, structured requests, Honest Quote, repair tracking with evidence, reviews, manual Passport with QR, Technician Passport, WhatsApp/SMS notifications, admin verification console, field-agent tool, web + Android app, Kinyarwanda/English/French.

**Explicitly out until later stages:** payments and Hold, commission, Parts Radar, Second-Life marketplace, Cheki, Fleet, companion health agent, predictive alerts, public IMEI check, custom domains, mailboxes, lending signals, other countries.

## 2. Roles

Customer (guest or registered) · Shop owner · Manager · Technician · Cashier · Inspector (later) · Supplier (later) · Field agent · Admin/Trust moderator · Institution admin (later).

## 3. Epics and stories

| ID | Epic | Story (short) | MoSCoW | Stage | Sprint |
|---|---|---|---|---|---|
| E1 | Identity & access | Sign in with phone number and OTP (SMS or WhatsApp) | M | 1 | S1 |
| E1 | | Sessions persist on web and mobile; revoke devices | M | 1 | S1 |
| E1 | | Owner invites staff by phone; roles owner/manager/technician/cashier | M | 1 | S1 |
| E1 | | Consent ledger: purpose-specific, versioned, revocable | M | 1 | S1 |
| E1 | | Guest verifies phone only when saving/approving; guest history merges on sign-up | M | 2 | S4 |
| E2 | Duka | Create shop in <10 minutes from a phone (wizard: phone, name, pin, 3 photos, services) | M | 1 | S2 |
| E2 | | Public shop page at `rekebo.com/{slug}`: story, hours, map pin, WhatsApp/call buttons, badges | M | 1 | S2 |
| E2 | | Verification tiers Basic / Verified / Trusted, shown as badges | M | 1 | S3 |
| E2 | | Shop sets language of its page content; page SEO metadata and share card | S | 1 | S2 |
| E2 | | Premium subdomain `{slug}.rekebo.com` (resolver ready; paid later) | C | 4 | S13 |
| E3 | Catalogue & search | Add service/product from a phone photo; categories; price band | M | 1 | S3 |
| E3 | | Single search box ("iPhone screen Kimironko"); results with distance, verified, price band | M | 1 | S3 |
| E3 | | Kinyarwanda/French/English synonyms for categories and faults | S | 1 | S3 |
| E4 | Discovery | Districts, sectors, nearby (PostGIS); list view default, optional map | M | 1 | S3 |
| E5 | Requests & quotes | Structured request: device, fault, location, urgency, photo; guest allowed | M | 2 | S4 |
| E5 | | Request fan-out to eligible nearby shops with notification | M | 2 | S4 |
| E5 | | Honest Quote builder: labour, part + grade, time, warranty, validity; customer approves with one tap | M | 2 | S5 |
| E5 | | Quote snapshot becomes immutable on approval | M | 2 | S5 |
| E5 | | Customer compares quotes on five factors (part quality, time, warranty, reputation, distance) | M | 2 | S5 |
| E5 | | Shop creates request/quote on behalf of a walk-in customer | M | 2 | S5 |
| E6 | Repair tickets | Statuses: received → diagnosed → quote approved → parts ordered → repaired → tested → ready | M | 2 | S6 |
| E6 | | Evidence photos at key stages; status messages by customer's chosen channel | M | 2 | S6 |
| E6 | | Customer confirms collection; job summary + warranty card (QR) | M | 2 | S6/S8 |
| E7 | Trust & moderation | Reviews only after a completed, evidenced job; right of reply | M | 2 | S6 |
| E7 | | Report shop/review; admin console for verification queue, reports, bans | M | 1 | S3 |
| E7 | | Dispute opened with evidence bundle; human mediator workflow; 7-day target | S | 2 | S8 |
| E8 | Passport | Register device (brand, model, purchase info, receipt photo); IMEI/serial encrypted | M | 3 | S7 |
| E8 | | Service history from verified shops; owner notes labelled "Reported" | M | 3 | S7 |
| E8 | | QR public view (redacted); owner-controlled share grants with expiry | M | 3 | S7 |
| E8 | | Ownership transfer with new-owner acceptance; previous owner's personal data never transfers | S | 3 | S8 |
| E8 | | Truth Labels everywhere (Reported, Inspected, Manufacturer, Estimated) | M | 4 | S12 |
| E8 | | Reminders: warranty expiry, battery check (opt-in, SMS/WhatsApp/push) | S | 4 | S12 |
| E9 | Technician Passport | Portable record of completed jobs by category, owned by the technician | M | 3 | S8 |
| E10 | Notifications | One notification interface; channels: WhatsApp, SMS, push, in-app; preferences, quiet hours, one-tap stop | M | 2 | S4 |
| E11 | Field ops | Field-agent app mode: onboard shop with owner, photograph, verify premises, QR kit tracking | M | 1 | S3 |
| E11 | | Agent payout report per verified, active shop | S | 1 | S6 |
| E12 | Plans & entitlements | Plan data + capability flags; free limits (e.g. 3 quotes/month) enforced by capability, not plan name | M | 1 | S1 (model) / S13 (charging) |
| E12 | | Rekebo Proof guarantee (no pay until N genuine enquiries; free month if undelivered) | S | 4 | S13 |
| E12 | | Weekly shop value summary ("14 customers, RWF 412,000 in jobs") | S | 2 | S8 |
| E13 | Payments | PSP adapter (mobile money via licensed partner), deposits on milestones, double-entry ledger | S | 6 | S16–S18 |
| E13 | | 2% commission on platform-attributed payments; 0% on shop's own customers | S | 6 | S18 |
| E14 | Parts Radar | Supplier lists stock; technician searches model+part; last-confirmed time | S | 5 | S14–S15 |
| E15 | Second-Life | Graded listings A–D with seller-declared vs inspected disclosures | C | 5 | S19 |
| E15 | | Cheki inspector network and inspection fee split | C | 7 | S22 |
| E16 | Intelligence | Model profiles; Know-Your-Device; Repair-or-Replace Advisor; Recommendation Engine | S | 4–5 | S12, S15 |
| E17 | Fleet | Bulk registration from spreadsheet, group quotes, department reports | C | 7 | S21 |
| E18 | Impact | Impact Ledger (labelled estimate of e-waste avoided) | C | 4 | S12 |
| E19 | Platform | i18n rw/en/fr, offline queue, observability, backups, data-subject-rights flows | M | 1+ | S0–S11 |
| E20 | Voice (Sauti) | Speak a request in Kinyarwanda → structured request (pilot) | C | 4+ | S24 |

## 4. Reconciled stage map (resolves document inconsistency A1/A2)

| Stage | Ships | Revenue line switched on | Gate (from business doc) |
|---|---|---|---|
| 1 Foundation | Duka, listings, discovery, WhatsApp/call buttons, admin verification | — | 30 shops active weekly; first customer enquiries |
| 2 Requests & quotes | Requests, Honest Quote, tickets, reviews | — | 40% of enquiries get ≥3 quotes; median response <2 h |
| 3 Passport (manual) | Devices, service history, QR, Technician Passport | — | 500 devices; 100 verified service events |
| 4 Intelligence v1 | Model profiles, Truth Labels, reminders, plans/entitlements | Business subscriptions (manual mobile-money invoice), device-owner premium | Device-owner retention >25% monthly |
| 5 Commerce & parts | Parts Radar, supplier onboarding, referrals, trade-in request, Second-Life (graded) | Supplier plans, repair referrals | 50 suppliers; 200 verified used-device sales |
| 6 Payments & Hold | PSP, deposits, ledger, commission | Payment commission | Completion >90%; disputes <2% |
| 7 Fleet & Cheki | Fleet plans, inspector network | Fleet, inspection fees | 10 institutions; inspector audits passed |
| 8 Advanced | Companion agent, predictive alerts, regional Passport, public IMEI check (legal permitting) | Pay-per-report, data products | Enough data to publish model statistics responsibly |

Payments (Stage 6) are scheduled **before** Second-Life listings (Stage 5 second half) because commission is the largest revenue line and PSP licensing has the longest lead time; the gate order from the business document is otherwise preserved.

## 5. Business rules that must exist before billing code

1. **Attribution.** A customer is *platform-attributed* to a shop if their first contact with that shop came from a Rekebo request, search result, Passport recommendation or referral link, within 30 days before the job's approval. A customer is *shop-owned* if they arrived by the shop's own QR/WhatsApp link, or already had a completed job with that shop in the previous 12 months. Shop-owned = 0% commission. Both flags are written once, immutably, on the quote snapshot.
2. **Quote snapshot.** On approval, store line items, part grades, warranty, validity, shop identity, and attribution flag in an immutable record; later edits create a new quote.
3. **Reviews** require: completed ticket + at least one evidence photo + customer confirmation of collection. Shops may reply, not delete.
4. **Verified badge** is awarded only by a field agent or admin after identity and premises checks; cannot be bought.
5. **Paid promotion** is always labelled and never overrides quality thresholds or hides reviews.
6. **Free-tier limits** are capability flags (`quotes.monthly_limit`), never "if plan == free".
7. **Passport sharing** is an explicit grant: grantee, scope (identity / health / history / value), expiry, revocable; public QR shows only redacted information.

## 6. Non-functional requirements

| Area | Requirement |
|---|---|
| Performance | Public Duka page ≤150 KB transferred where possible; LCP ≤2.5 s on mid-range Android over throttled 4G; API p95 ≤300 ms (reads), ≤600 ms (writes) at pilot load |
| Availability | 99.5% monthly at pilot; 99.9% target from Stage 6; RPO ≤15 min, RTO ≤4 h |
| Connectivity | Core flows usable on 2G/3G; offline action queue with idempotent replay; SMS/WhatsApp fallback |
| Accessibility | WCAG 2.2 AA targets; 48 px touch targets; screen-reader labels; scalable text; dark mode |
| Languages | Kinyarwanda, English, French at launch; Kiswahili-ready (ICU messages, no concatenated strings) |
| Security | OWASP ASVS L2 for web/API; encryption in transit and at rest; field-level encryption for IMEI/serial |
| Privacy | Law 058/2021 compliance; consent per purpose; data minimisation; breach notification ≤48 h |
| Scale (design) | 8,000 businesses, 450,000 device owners, 28.8 bn RWF/yr payments by Year 5 — fits a single well-tuned PostgreSQL primary with read replicas; no early sharding |
| Observability | Structured logs with request ids, traces, RED metrics per module, error tracking without personal data |
| Maintainability | Module boundaries enforced by tooling; ≥80% coverage on domain services; 100% of tenant-scoped tables covered by isolation tests |
