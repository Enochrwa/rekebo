# ADR-0014: Transactional outbox and Dramatiq jobs behind an interface

- Status: Accepted (Sprint 0 may amend with pinned versions)
- Date: 2026-12-02

## Context
Notifications, search indexing and analytics must be reliable and decoupled from request latency; broker choice should be reversible.

## Decision
Events are written to an outbox table in the same transaction; a dispatcher publishes to Dramatiq (Redis) consumers; consumers are idempotent; dead-letter table; core/jobs.py hides the library. Kubernetes and Kafka deferred.

## Consequences
+ No lost events, swappable queue. − Slight latency (seconds) for async effects.
