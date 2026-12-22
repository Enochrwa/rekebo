# ADR 0030 — Hardening and operability for launch (Sprint 11)

- Status: accepted · Date: 2026-12-21

## Decisions
1. **Strict response headers on the API** (no-sniff, frame denial, `no-referrer`, a CSP of `default-src 'none'`, HSTS where cookies are secure, `no-store` unless a route says otherwise) and a **1 MiB JSON body limit** that answers 413 before reading the body. Uploads go straight to storage through presigned URLs, so the limit does not affect photos.
2. **Metrics without a client library.** `/metrics` (outside `/v1`) renders Prometheus text: request counts and latency per **route template** (never raw paths, so ids and capability tokens cannot enter labels), plus gauges read at scrape time from the database: outbox backlog and age, dead letters, message failures and sends, OTP volume. Guarded by a bearer token, hidden when no token is set outside dev, never published by the edge.
3. **Error reporting to GlitchTip** through the Sentry SDK, off unless a DSN is set. Events are scrubbed in `before_send`: no request body, cookies, headers or local variables; the user reduced to an opaque id; all strings pass the same scrubber as the logs.
4. **One scrubber.** The log scrubber now redacts by key fragment (token, secret, password, authorization, cookie, otpauth, signature, recovery) and by pattern inside free text (bearer, JWT, our refresh tokens, signed-URL parameters, otpauth links, recovery codes, phone numbers).
5. **Operations as code.** Compose files, Caddy, Prometheus rules, Alertmanager and a Grafana dashboard live in `infra/`; tests fail when an alert or dashboard references a metric nobody emits, when the production compose loses its lock-down, when the edge would publish `/metrics`, or when the image's server is not a dependency.
6. **Drills are scripts, not documents.** `restore-drill.sh` (dump → encrypt → checksum → tamper test → restore → compare every table and the schema version) and `migration-rehearsal.sh` (upgrade, downgrade one, upgrade, compare row counts) run locally and monthly in CI.
7. **Budgets in CI.** Public pages must export `unstable_runtimeJS: false`; shared app JS and CSS have gzip ceilings; Lighthouse runs nightly against staging; `axe-core` rules run in component tests.

## Consequences
- Production needs `METRICS_TOKEN` and should set `SENTRY_DSN`; the observability host and the paging relay are separate work ([human-tasks.md](../delivery/human-tasks.md) H-25).
- There is no deploy workflow yet; releases are manual commands until the hosts exist (H-26).
