# ADR-0002: Modular monolith in FastAPI

- Status: Accepted (Sprint 0 may amend with pinned versions)
- Date: 2026-12-02

## Context
Document §11 proposes a modular monolith. One founder; strong consistency needs (ledger, quotes snapshots); no proven scaling hotspots.

## Decision
Single deployable (API + workers from one image). Modules with api/schemas/service/repo/models/events; cross-module calls only via service facades and domain events; boundaries enforced by import-linter.

## Consequences
+ Simple ops, easy transactions. + Extraction later along module seams. − Discipline required; CI enforces it.
