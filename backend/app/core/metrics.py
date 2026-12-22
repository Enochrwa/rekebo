"""Prometheus text metrics without a client library (S11-03).

RED metrics (rate, errors, duration) per route *template* — never per raw path, so ids and
capability tokens cannot leak into labels or blow up cardinality — plus gauges that the scrape
handler fills from the database (outbox backlog, dead letters, failed messages).
"""

import threading
import time
from collections import defaultdict

from starlette.types import ASGIApp, Message, Receive, Scope, Send

BUCKETS = (0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)


class Registry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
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

    def inc(self, name: str, **labels: str) -> None:
        with self._lock:
            self.counters[(name, tuple(sorted(labels.items())))] += 1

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
