# Contributing to rekebo frontend

- Trunk-based: branch `feat|fix|chore|docs/<task-id>-slug`, open a PR, squash merge.
- Conventional Commits (checked in CI and by `pre-commit install --install-hooks`).
- Never commit secrets. A secret scan runs on every push.
- All user-facing strings are i18n keys (rw/en/fr).

This folder is developed inside the Rekebo monorepo and can be exported to its own
repository with `node tools/export-repo.mjs frontend <destination>` from the monorepo root.
