# backend

Python 3.13 · FastAPI · modular monolith (API + workers). Scaffolded in Sprint 0 (S0-04/S0-05).

- Architecture: [../docs/architecture/overview.md](../docs/architecture/overview.md)
- Data model: [../docs/architecture/data-model.md](../docs/architecture/data-model.md)
- API conventions: [../docs/architecture/api-design.md](../docs/architecture/api-design.md)
- Module rules (enforced by import-linter): api → service → repo → models; cross-module only via `service` facades and `events`.
