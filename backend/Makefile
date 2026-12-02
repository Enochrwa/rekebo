.PHONY: dev test lint typecheck contracts openapi migrate

dev:        ; uv run fastapi dev app/main.py
test:       ; uv run pytest -q
lint:       ; uv run ruff check . && uv run ruff format --check .
typecheck:  ; uv run mypy
contracts:  ; uv run lint-imports
openapi:    ; uv run python scripts/export_openapi.py
migrate:    ; uv run alembic upgrade head
