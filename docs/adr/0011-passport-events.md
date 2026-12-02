# ADR-0011: Append-only hash-chained Passport events without personal data

- Status: Accepted (Sprint 0 may amend with pinned versions)
- Date: 2026-12-02

## Context
Passport must be tamper-evident yet compatible with erasure rights; shops have no signing keys at MVP.

## Decision
passport_events with per-subject seq, prev_hash/hash over RFC 8785 canonical JSON, platform signature (signer_type=platform_on_behalf), payloads containing pseudonymous refs only, UPDATE/DELETE revoked, corrections as new events, versioned payload schemas, polymorphic subject_type.

## Consequences
+ Verifiable history, erasure-safe. − Free-text notes need a separate mutable table; shop-held keys are a later upgrade (field exists).
