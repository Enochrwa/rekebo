# Architecture Decision Records

Format: Context → Decision → Consequences. Never edit an accepted ADR's decision; supersede it with a new ADR that links back.

| ADR | Title |
|---|---|
| [0001](0001-monorepo-layout.md) | Monorepo with backend, frontend, mobile and shared packages |
| [0002](0002-modular-monolith.md) | Modular monolith in FastAPI |
| [0003](0003-postgres-postgis-rls.md) | PostgreSQL + PostGIS, shared schema, row-level security |
| [0004](0004-nextjs-web.md) | Next.js App Router for web |
| [0005](0005-expo-react-native.md) | Expo (New Architecture) for mobile |
| [0006](0006-identity-phone-otp.md) | Own phone-OTP identity |
| [0007](0007-storage-tiering.md) | Object-storage tiering |
| [0008](0008-data-residency-hosting.md) | Rwanda-hosted production |
| [0009](0009-tenant-urls-reserved-slugs.md) | Tenant URLs and reserved slugs |
| [0010](0010-conventions-ids-money-time.md) | IDs, money, time, phone conventions |
| [0011](0011-passport-events.md) | Hash-chained Passport events |
| [0012](0012-i18n.md) | Kinyarwanda-first i18n |
| [0013](0013-payments-ledger-entitlements.md) | PSP, ledger, entitlements |
| [0014](0014-jobs-outbox.md) | Outbox and jobs |
| [0015](0015-api-contract-versioning.md) | API contract and versioning |
| [0016](0016-maps-geo.md) | Maps and geo |
| [0017](0017-identity-implementation.md) | Identity implementation: sessions, OTP throttling, CSRF, transactions |
| [0018](0018-businesses-media-public-page.md) | Businesses, media pipeline, public page; Python 3.13 |
| [0019](0019-pilot-plan-slug-policy-boundaries.md) | Pilot vs free plan, layered slug policy, slug-change window, boundary import |
| [0020](0020-platform-roles-verification-search.md) | Platform roles in RLS, verification model, search design |
| [0021](0021-notifications-requests-workers.md) | Notifications, outbox workers, guest requests and fan-out |
| [0022](0022-honest-quote.md) | Honest Quote: quotes, immutable approval snapshot, attribution |
| [0023](0023-repair-tickets-evidence-reviews.md) | Repair tickets, evidence photos, gated reviews, warranty card |
| [0024](0024-conversations.md) | Conversations: threads, channel bridge, safety and retention |
| [0025](0025-device-passport.md) | Device Passport: encrypted identifiers, signed hash chain, redacted public page, share grants |
| [0026](0026-disputes-technician-passport-data-rights.md) | Disputes and mediation, Technician Passport, weekly shop summary, data-subject rights |
| [0027](0027-mobile-offline-push-deeplinks.md) | Mobile offline outbox, push notifications (Expo/FCM), Android app links, update gate |
| [0028](0028-mobile-shop-mode-resumable-uploads-conflicts.md) | Shop mode, resumable uploads and conflict handling on the phone |
| [0029](0029-staff-second-step.md) | Second step (authenticator app) for platform staff |
| [0030](0030-operations-hardening.md) | Hardening and operability for launch: headers, limits, metrics, error reporting, drills, budgets |
| [0031](0031-intelligence-v1.md) | Intelligence v1: model profiles, truth labels, health checks, reminders, impact estimates |
| [0032](0032-billing-manual-mobile-money.md) | Subscriptions by manual mobile money, Rekebo Proof, shop subdomains |
| [0033](0033-parts-radar.md) | Parts Radar I: supplier onboarding, parts list with compatible models and last-confirmed time |
| [0034](0034-reservations-and-recommendations.md) | Requests and reservations, six-factor recommendation, repair-or-replace advice |
| [0035](0035-online-payment-collection.md) | Online payment collection: provider port, sandbox, signed callbacks, ledger postings |
| [0036](0036-deposits-reconciliation.md) | Deposits held by the provider, dispute settlement, reconciliation |
| [0037](0037-commission-payouts-stage-gate.md) | Commission on released deposits, payout reports and the Stage 6 gate |
| [0038](0038-second-life-listings.md) | Second-Life I: graded used-device listings, declared vs inspected, verified sales |
| [0039](0039-trade-in-and-device-value.md) | Second-Life II: trade-in offers, device value ranges, resale share view |
| [0040](0040-fleet-organisations.md) | Fleet: organisations, bulk import, group quotes, department reports |
| [0041](0041-cheki-independent-inspections.md) | Cheki independent inspections (proposed) |
| [0042](0042-field-agent-payouts.md) | Field-agent payouts |
| [0043](0043-read-replica-and-city-operations.md) | Read replica and city operations |
| [0044](0044-sauti-voice-pilot.md) | Sauti voice requests pilot |
| [0045](0045-android-companion-feasibility.md) | Android companion agent feasibility |
| [0046](0046-follow-feed-and-offers-consent.md) | Follow, feed, shop posts and consent to offers (proposed) |
| [0047](0047-new-arrivals-and-alerts.md) | New arrivals, drops, saved items and alerts (proposed) |
