# ADR-0015: OpenAPI-first contract, additive versioning and client compatibility

- Status: Accepted (Sprint 0 may amend with pinned versions)
- Date: 2026-12-02

## Context
Mobile apps linger on old versions; two clients depend on one API.

## Decision
FastAPI-generated OpenAPI is committed and diffed (oasdiff) in CI; /v1 additive-only; breaking change = /v2 + ADR; generated TS client; /v1/meta/client-config provides min_supported_version and flags; cursor pagination and Idempotency-Key everywhere relevant.

## Consequences
+ Safe independent release of web and mobile. − Deprecation discipline required.
