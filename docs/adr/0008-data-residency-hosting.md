# ADR-0008: Rwanda-hosted production; synthetic data elsewhere

- Status: Accepted (Sprint 0 may amend with pinned versions)
- Date: 2026-12-02

## Context
Law 058/2021 restricts storing personal data outside Rwanda without authorisation. Rwanda has local data centres (TrAC, PAIX, ADC, MTN/Liquid) but no hyperscaler on-ramp.

## Decision
Production DB, API, workers, private storage and backups on Rwanda providers. Foreign free tiers only for synthetic data or C0 content. Authenticated API is not proxied through a foreign CDN until counsel approves. Messaging vendors (WhatsApp/SMS) need authorisation or legal opinion (long-lead L-04).

## Consequences
+ Compliance by design. − Higher cost and more ops than hyperscaler PaaS; provider selection in S0.
