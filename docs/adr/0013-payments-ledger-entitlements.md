# ADR-0013: Licensed PSP, double-entry ledger from day one, capability-based entitlements

- Status: Accepted (Sprint 0 may amend with pinned versions)
- Date: 2026-12-02

## Context
Rekebo must not hold funds; revenue lines multiply; plan names will change with pricing experiments.

## Decision
PaymentProvider interface with a BNR-licensed aggregator adapter first; ledger_accounts/ledger_entries with balance constraint created in S13 even before payments go live; plans are data and checks use capability keys (quotes.monthly_limit), never plan names; commission attribution stored immutably on quote snapshots (see product requirements §5).

## Consequences
+ Auditable money; pricing changes are data edits. − Ledger exists before it earns.
