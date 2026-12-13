# infra

Docker, Caddy, observability, OpenTofu, Ansible, ops scripts. See [../docs/architecture/infrastructure-and-devops.md](../docs/architecture/infrastructure-and-devops.md).

Rule: production holds personal data only on Rwanda-hosted infrastructure (ADR-0008).

## Background workers (Sprint 4)
The backend image runs three process types: the API, `python -m app.workers.runner` (outbox dispatcher) and `dramatiq app.workers.broker` (consumers, with `JOBS_BACKEND=dramatiq`). The API alone delivers no messages outside local development. See `docs/delivery/sprint-4-report.md`.
