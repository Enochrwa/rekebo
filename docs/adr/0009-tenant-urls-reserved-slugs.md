# ADR-0009: Tenant URLs, slugs and reserved names

- Status: Accepted (Sprint 0 may amend with pinned versions)
- Date: 2026-12-02

## Context
rekebo.com/{slug} shares a namespace with platform routes; subdomains and custom domains come later; URLs are printed on QR kits and cannot change.

## Decision
Path-based canonical URLs; subdomain via host rewrite; business_domains table. Slugs 3–32 chars, immutable except admin rename with permanent 301. Reserved list (routes, locales, countries, brand/offensive terms) enforced in DB and app; new top-level routes must update the list first. Locale never appears in shop URLs.

## Consequences
+ No URL migrations later. − Some good names are unavailable.
