#!/usr/bin/env bash
# Release on the app host with a way back (S27-04).
#   infra/scripts/deploy.sh v1.2.0 [previous-tag]
# Order: preflight, pull, migrate, start and wait for health, smoke test. If the new release does
# not become healthy and a previous tag is known, that tag is started again. Migrations are
# expand-only (docs/runbooks/deploy.md), so the old code runs on the new schema.
# Back up the database first: infra/backup/backup.sh.
set -euo pipefail

tag="${1:?usage: deploy.sh <release-tag> [previous-tag]}"
here="$(cd "$(dirname "$0")/.." && pwd)"
env_file="${REKEBO_ENV_FILE:-/etc/rekebo/prod.env}"
state="${REKEBO_STATE_FILE:-/var/lib/rekebo/release}"
smoke_url="${SMOKE_URL:-}"
previous="${2:-$(cat "$state" 2>/dev/null || true)}"

compose() { docker compose --env-file "$env_file" -f "$here/docker/compose.prod.yml" "$@"; }

start() {
  compose up -d --remove-orphans --wait --wait-timeout "${WAIT_TIMEOUT:-180}" || return 1
  if [ -n "$smoke_url" ]; then
    curl -fsS --retry 10 --retry-delay 3 --retry-all-errors "$smoke_url" >/dev/null || return 1
  fi
}

export RELEASE_TAG="$tag"
# Nothing running has changed until `start`, so a failure here needs no rollback.
compose pull
compose --profile release run --rm --no-deps preflight
compose --profile release run --rm migrate

if start; then
  mkdir -p "$(dirname "$state")"
  echo "$tag" >"$state"
  echo "released $tag"
  exit 0
fi

echo "release $tag is not healthy" >&2
compose ps >&2 || true
if [ -z "$previous" ] || [ "$previous" = "$tag" ]; then
  echo "no previous release recorded: follow docs/runbooks/rollback.md" >&2
  exit 1
fi
echo "rolling back to $previous" >&2
export RELEASE_TAG="$previous"
if start; then
  echo "rolled back to $previous" >&2
else
  echo "rollback to $previous also failed: follow docs/runbooks/rollback.md" >&2
fi
exit 1
