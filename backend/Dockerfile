# Targets: `dev` (auto-reload, test tools) and `prod` (default).
FROM python:3.13-slim AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv PATH=/opt/venv/bin:$PATH
WORKDIR /srv
RUN useradd --system --create-home --uid 10001 rekebo

FROM base AS builder
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

FROM base AS dev
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen
COPY --chown=rekebo . .
RUN mkdir -p .data && chown -R rekebo /srv
USER rekebo
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--reload", "--host", "0.0.0.0", "--port", "8000"]

FROM base AS prod
COPY --from=builder /opt/venv /opt/venv
# gunicorn runs several workers: they add their metrics up through this directory (S25-06).
ENV METRICS_DIR=/tmp/rekebo-metrics
COPY --chown=rekebo . .
USER rekebo
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=4s --retries=5 \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://localhost:8000/v1/meta/health', timeout=3)"]
CMD ["gunicorn", "app.main:app", "-k", "uvicorn.workers.UvicornWorker", "-b", "0.0.0.0:8000", "--workers", "2", "--graceful-timeout", "30", "--max-requests", "2000", "--max-requests-jitter", "200"]
