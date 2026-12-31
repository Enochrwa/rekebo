"""Liveness of the worker processes (S27-05).

The backend image's health check asks the API over HTTP, which a worker never answers, so each
worker leaves a heartbeat file instead. `python -m app.workers.health` exits 1 when the file is
missing or old. The file is per container: the database heartbeat (ADR-0043) is one row for all
of them and could not say which process stopped.
"""

import argparse
import os
import sys
import time
from contextlib import suppress
from pathlib import Path

DEFAULT_PATH = "/tmp/rekebo-worker.heartbeat"  # noqa: S108 - the container's own tmpfs
# Longer than a slow sweep, short enough to notice a stuck loop within a few minutes.
DEFAULT_MAX_AGE_SECONDS = 180.0


def heartbeat_path() -> Path:
    return Path(os.environ.get("WORKER_HEARTBEAT_FILE") or DEFAULT_PATH)


def beat() -> None:
    """A heartbeat that cannot be written must never stop the work itself."""
    with suppress(OSError):
        heartbeat_path().touch()


def is_alive(max_age: float = DEFAULT_MAX_AGE_SECONDS, *, now: float | None = None) -> bool:
    try:
        written = heartbeat_path().stat().st_mtime
    except OSError:
        return False
    return (time.time() if now is None else now) - written <= max_age


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Is this worker alive?")
    parser.add_argument("--max-age", type=float, default=DEFAULT_MAX_AGE_SECONDS)
    args = parser.parse_args(argv)
    if is_alive(args.max_age):
        return 0
    print("worker heartbeat is missing or stale", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
