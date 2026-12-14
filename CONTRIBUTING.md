# Contributing

Full rules live in [`docs/delivery/working-agreements.md`](docs/delivery/working-agreements.md). The short version:

- **Trunk-based.** `main` is always releasable and protected. Work on short-lived branches: `feat/S4-03-honest-quote`, `fix/…`, `chore/…`, `docs/…`. Keep branches under ~3 days.
- **Conventional Commits**: `feat(quotes): …`, `fix(identity): …`, `docs(adr): …`. Scope = module or app (`backend`, `frontend`, `mobile`, `infra`), always lowercase (`feat(s5): …`, not `feat(S5): …`).
- **Every PR**: tests, i18n keys instead of literal strings, no secrets, additive API changes, tenant-isolation test for new business-scoped tables.
- **Decisions that are expensive to reverse** need an ADR in `docs/adr/` *before* code.
- **Never** use real customer data outside the approved Rwanda-hosted environments; prototypes use synthetic data only.
