# ADR-0010: Identifiers, money, time and phone conventions

- Status: Accepted (Sprint 0 may amend with pinned versions)
- Date: 2026-12-02

## Context
These conventions touch every table and client; changing them later forces migrations and app updates.

## Decision
UUIDv7 primary keys + separate unguessable 12-char public_code for QR/URLs; money as BIGINT whole units + ISO currency (no floats); timestamptz UTC; E.164 phones in user_identifiers; country_code on users/businesses/organizations/admin_areas; CHECK-constrained text instead of native enums.

## Consequences
+ Multi-country ready, index-friendly, safe to expose. − Slightly more columns up front.
