"""Prometheus text metrics without a client library (S11-03).

RED metrics (rate, errors, duration) per route *template* — never per raw path, so ids and
capability tokens cannot leak into labels or blow up cardinality — plus gauges that the scrape
handler fills from the database (outbox backlog, dead letters, failed messages).
"""

import fcntl
import json
import os
import threading
import time
import uuid
from collections import defaultdict
from contextlib import suppress
from pathlib import Path
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

BUCKETS = (0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)


FLUSH_SECONDS = 2.0
_ARCHIVE = "archive.json"


class Registry:
    """Counts for this process. With `share()` they are also written to a directory, and
    `/metrics` adds up every process's file: gunicorn answers a scrape from one worker only."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._dir: Path | None = None
        self._dirty = False
        self._flusher_pid = 0
        self._file_name = ""
        self.requests: dict[tuple[str, str, str], int] = defaultdict(int)
        self.duration: dict[tuple[str, str], list[int]] = defaultdict(
            lambda: [0] * (len(BUCKETS) + 1)
        )
        self.duration_sum: dict[tuple[str, str], float] = defaultdict(float)
        self.counters: dict[tuple[str, tuple[tuple[str, str], ...]], int] = defaultdict(int)

    def observe(self, method: str, route: str, status: int, seconds: float) -> None:
        klass = f"{status // 100}xx"
        with self._lock:
            self.requests[(method, route, klass)] += 1
            key = (method, route)
            counts = self.duration[key]
            for i, bound in enumerate(BUCKETS):
                if seconds <= bound:
                    counts[i] += 1
            counts[-1] += 1  # +Inf
            self.duration_sum[key] += seconds
            self._dirty = True
        self._ensure_flusher()

    def inc(self, name: str, **labels: str) -> None:
        with self._lock:
            self.counters[(name, tuple(sorted(labels.items())))] += 1
            self._dirty = True
        self._ensure_flusher()

    # --- sharing between processes (S25-06) -----------------------------------------------

    def share(self, directory: str) -> None:
        path = Path(directory)
        path.mkdir(parents=True, exist_ok=True)
        self._dir = path

    def _ensure_flusher(self) -> None:
        """Start the writer thread lazily, after any fork, once per process."""
        if self._dir is None or self._flusher_pid == os.getpid():
            return
        with self._lock:
            if self._flusher_pid == os.getpid():
                return
            self._flusher_pid = os.getpid()
            # A new name per process: a reused pid must not overwrite a dead worker's counts.
            self._file_name = f"{os.getpid()}-{uuid.uuid4().hex[:8]}.json"
        threading.Thread(target=self._flush_forever, daemon=True, name="metrics-flush").start()

    def _flush_forever(self) -> None:
        while True:
            time.sleep(FLUSH_SECONDS)
            with suppress(OSError):  # a full or read-only disk must not stop the thread
                self.flush()

    def _snapshot(self) -> dict[str, Any]:
        with self._lock:
            self._dirty = False
            return {
                "requests": [[*k, v] for k, v in self.requests.items()],
                "duration": [[*k, v, self.duration_sum[k]] for k, v in self.duration.items()],
                "counters": [[n, list(labels), v] for (n, labels), v in self.counters.items()],
            }

    def _absorb(self, data: dict[str, Any]) -> None:
        for method, route, klass, count in data["requests"]:
            self.requests[(method, route, klass)] += count
        for method, route, counts, total in data["duration"]:
            key = (method, route)
            self.duration[key] = [a + b for a, b in zip(self.duration[key], counts, strict=True)]
            self.duration_sum[key] += total
        for name, labels, count in data["counters"]:
            self.counters[(name, tuple((k, v) for k, v in labels))] += count

    def flush(self) -> None:
        if self._dir is None or not self._file_name or not self._dirty:
            return
        _write(self._dir / self._file_name, self._snapshot())

    def aggregated(self) -> "Registry":
        """Every process's counts added together. Files of finished processes are folded into
        one archive, so counters never go backwards and the directory stays small."""
        if self._dir is None:
            return self
        self._ensure_flusher()
        self.flush()
        total, archive = Registry(), Registry()
        with (self._dir / ".lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            saved = _read(self._dir / _ARCHIVE)
            if saved:
                archive._absorb(saved)
            finished: list[Path] = []
            for file in self._dir.glob("*-*.json"):
                data = _read(file)
                if data is None:
                    continue
                if _alive(int(file.name.split("-", 1)[0])):
                    total._absorb(data)
                else:
                    archive._absorb(data)
                    finished.append(file)
            if finished:
                _write(self._dir / _ARCHIVE, archive._snapshot())
                for file in finished:
                    file.unlink(missing_ok=True)
        total._absorb(archive._snapshot())
        return total

    def render(self, gauges: dict[str, float] | None = None) -> str:
        def lab(**kv: str) -> str:
            return ",".join(f'{k}="{v}"' for k, v in kv.items())

        out: list[str] = ["# TYPE rekebo_http_requests_total counter"]
        with self._lock:
            for (m, r, k), n in sorted(self.requests.items()):
                out.append(
                    f"rekebo_http_requests_total{{{lab(method=m, route=r, **{'class': k})}}} {n}"
                )
            out.append("# TYPE rekebo_http_request_seconds histogram")
            for (m, r), counts in sorted(self.duration.items()):
                for bound, c in zip(BUCKETS, counts, strict=False):
                    le = lab(method=m, route=r, le=str(bound))
                    out.append(f"rekebo_http_request_seconds_bucket{{{le}}} {c}")
                base = lab(method=m, route=r)
                inf = lab(method=m, route=r, le="+Inf")
                out.append(f"rekebo_http_request_seconds_bucket{{{inf}}} {counts[-1]}")
                out.append(f"rekebo_http_request_seconds_count{{{base}}} {counts[-1]}")
                out.append(
                    f"rekebo_http_request_seconds_sum{{{base}}} {self.duration_sum[(m, r)]:.6f}"
                )
            for (name, labels), n in sorted(self.counters.items()):
                rendered = ",".join(f'{k}="{v}"' for k, v in labels)
                out.append(f"{name}{{{rendered}}} {n}" if rendered else f"{name} {n}")
        for name, value in sorted((gauges or {}).items()):
            out.append(f"# TYPE {name} gauge")
            out.append(f"{name} {value}")
        return "\n".join(out) + "\n"


def _write(path: Path, data: dict[str, Any]) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data))
    temporary.replace(path)  # readers see the old file or the new one, never half


def _read(path: Path) -> dict[str, Any] | None:
    try:
        data: dict[str, Any] = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    return data


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


registry = Registry()


class MetricsMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = time.perf_counter()
        status = {"v": 500}

        async def wrapped(message: Message) -> None:
            if message["type"] == "http.response.start":
                status["v"] = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, wrapped)
        finally:
            route = scope.get("route")
            template = getattr(route, "path", None) or "unmatched"
            if template != "/metrics":
                registry.observe(
                    scope["method"], template, status["v"], time.perf_counter() - started
                )
