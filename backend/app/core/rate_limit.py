"""Application rate limits for every public and signed-in endpoint (S25-05).

Per-endpoint throttles (sign-in codes, MFA, voice quota) stay where they are. This is the outer
ceiling that stops scraping and floods, so its numbers are generous on purpose.

- A request with a valid access token is counted **per person**. Mobile carriers put many
  customers behind one address, and signed-in people must not share each other's budget.
- Everything else is counted per client address. A forged token does not help: only a token
  with a good signature changes the bucket.
- Counts live in Redis when it is configured, so all processes and hosts share them. If Redis is
  unreachable each process counts on its own: the limit gets looser, the site stays up.

Fixed one-minute windows: simple, one round trip, and a burst of twice the limit across a window
edge is acceptable for a flood ceiling.
"""

import hmac
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

import structlog
from starlette.datastructures import Headers
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.client_ip import client_ip
from app.core.metrics import registry

log = structlog.get_logger()

WINDOW_SECONDS = 60
INTERNAL_HEADER = "x-internal-token"
# Health checks and the metrics scrape must never be refused.
_EXEMPT = frozenset({"/v1/meta/health", "/v1/meta/ready", "/metrics"})
# Endpoints that cost money (messages) or guess secrets, counted separately and more tightly.
_AUTH_PREFIXES = ("/v1/auth/", "/v1/guest/")
_WEBHOOK_PREFIX = "/v1/webhooks/"
_SAFE_METHODS = frozenset({"GET", "HEAD"})
_REDIS_RETRY_SECONDS = 30.0


@dataclass(frozen=True)
class Limits:
    """Requests per minute."""

    read: int  # anonymous GET/HEAD, per address
    write: int  # anonymous POST/PATCH/PUT/DELETE, per address
    auth: int  # sign-in and guest verification, per address
    webhook: int  # provider callbacks, per address
    user: int  # signed in, per person


class Counter(Protocol):
    async def hit(self, key: str, ttl: int) -> int: ...


class MemoryCounter:
    """Per-process counts. Expired windows are dropped, so memory stays bounded."""

    def __init__(self, clock: Callable[[], float] = time.time, max_keys: int = 50_000) -> None:
        self._clock = clock
        self._max_keys = max_keys
        self._counts: dict[str, tuple[int, float]] = {}

    async def hit(self, key: str, ttl: int) -> int:
        now = self._clock()
        count, expires = self._counts.get(key, (0, now + ttl))
        if expires <= now:
            count, expires = 0, now + ttl
        if len(self._counts) >= self._max_keys and key not in self._counts:
            self._counts = {k: v for k, v in self._counts.items() if v[1] > now}
            if len(self._counts) >= self._max_keys:  # a flood of addresses: start again
                self._counts.clear()
        self._counts[key] = (count + 1, expires)
        return count + 1


class RedisCounter:
    """Shared counts, with the per-process counter as the fallback."""

    def __init__(self, url: str) -> None:
        from redis.asyncio import Redis

        self._redis = Redis.from_url(url, socket_timeout=0.2, socket_connect_timeout=0.2)
        self._fallback = MemoryCounter()
        self._down_until = 0.0

    async def hit(self, key: str, ttl: int) -> int:
        if time.monotonic() >= self._down_until:
            try:
                async with self._redis.pipeline(transaction=True) as pipe:
                    pipe.incr(key)
                    pipe.expire(key, ttl)
                    count, _ = await pipe.execute()
                return int(count)
            except Exception as exc:  # any Redis failure: keep serving
                self._down_until = time.monotonic() + _REDIS_RETRY_SECONDS
                log.warning("rate_limit_store_unavailable", error=type(exc).__name__)
        return await self._fallback.hit(key, ttl)


class RateLimitMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        limits: Limits,
        counter: Counter,
        trusted_proxy_count: int,
        verify_user: Callable[[str], str | None],
        internal_token: str | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.app = app
        self.limits = limits
        self.counter = counter
        self.trusted_proxy_count = trusted_proxy_count
        self.verify_user = verify_user
        self.internal_token = internal_token
        self.clock = clock

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] == "OPTIONS" or scope["path"] in _EXEMPT:
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        if self._is_internal(headers):
            await self.app(scope, receive, send)
            return
        bucket, who, limit = self._classify(scope, headers)
        now = self.clock()
        window = int(now // WINDOW_SECONDS)
        count = await self.counter.hit(f"rl:{bucket}:{who}:{window}", WINDOW_SECONDS * 2)
        if count <= limit:
            await self.app(scope, receive, send)
            return
        retry_after = max(1, int((window + 1) * WINDOW_SECONDS - now) + 1)
        registry.inc("rekebo_rate_limited_total", bucket=bucket)
        response = JSONResponse(
            {
                "type": "https://rekebo.com/problems/rate_limited",
                "title": "Too many requests",
                "status": 429,
                "code": "rate_limited",
                "retry_after": retry_after,
            },
            status_code=429,
            headers={"Retry-After": str(retry_after)},
            media_type="application/problem+json",
        )
        await response(scope, receive, send)

    def _is_internal(self, headers: Headers) -> bool:
        """The web server renders public pages for everyone from one address."""
        supplied = headers.get(INTERNAL_HEADER)
        return bool(
            self.internal_token
            and supplied
            and hmac.compare_digest(supplied.encode(), self.internal_token.encode())
        )

    def _classify(self, scope: Scope, headers: Headers) -> tuple[str, str, int]:
        path: str = scope["path"]
        address = client_ip(Request(scope), self.trusted_proxy_count) or "unknown"
        if path.startswith(_WEBHOOK_PREFIX):
            return "webhook", address, self.limits.webhook
        scheme, _, token = headers.get("authorization", "").partition(" ")
        if scheme.lower() == "bearer" and (user := self.verify_user(token.strip())):
            return "user", user, self.limits.user
        if path.startswith(_AUTH_PREFIXES):
            return "auth", address, self.limits.auth
        if scope["method"] in _SAFE_METHODS:
            return "read", address, self.limits.read
        return "write", address, self.limits.write
