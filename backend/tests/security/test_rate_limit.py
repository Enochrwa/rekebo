"""S25-05: the outer ceiling on every endpoint."""

import httpx
import pytest
from app.core.config import Settings
from app.core.rate_limit import Limits, MemoryCounter, RateLimitMiddleware, RedisCounter
from starlette.responses import PlainTextResponse

LIMITS = Limits(read=3, write=2, auth=1, webhook=4, user=5)


async def _ok(scope, receive, send) -> None:  # type: ignore[no-untyped-def]
    await PlainTextResponse("ok")(scope, receive, send)


def _client(address: str = "203.0.113.7", now: list[float] | None = None, **over: object):  # type: ignore[no-untyped-def]
    clock = (lambda: now[0]) if now else (lambda: 1_000_000.0)
    options: dict[str, object] = {
        "limits": LIMITS,
        "counter": MemoryCounter(clock),
        "trusted_proxy_count": 0,
        "verify_user": lambda token: token.removeprefix("good-") if "good-" in token else None,
        "internal_token": "i" * 32,
        "clock": clock,
        **over,
    }
    app = RateLimitMiddleware(_ok, **options)  # type: ignore[arg-type]
    transport = httpx.ASGITransport(app=app, client=(address, 1))
    return httpx.AsyncClient(transport=transport, base_url="http://test")


async def _codes(c: httpx.AsyncClient, n: int, method: str = "GET", path: str = "/v1/x", **kw):  # type: ignore[no-untyped-def]
    return [(await c.request(method, path, **kw)).status_code for _ in range(n)]


async def test_anonymous_reads_are_limited_and_told_when_to_retry() -> None:
    async with _client() as c:
        assert await _codes(c, 4) == [200, 200, 200, 429]
        r = await c.get("/v1/x")
    assert r.json()["code"] == "rate_limited"
    assert r.headers["content-type"] == "application/problem+json"
    assert 1 <= int(r.headers["retry-after"]) <= 61


async def test_a_new_window_starts_again() -> None:
    now = [1_000_000.0]
    async with _client(now=now) as c:
        assert (await _codes(c, 4))[-1] == 429
        now[0] += 60
        assert await _codes(c, 1) == [200]


async def test_writes_sign_in_and_webhooks_have_their_own_budgets() -> None:
    async with _client() as c:
        assert await _codes(c, 3, "POST") == [200, 200, 429]
        assert await _codes(c, 2, "POST", "/v1/auth/otp/request") == [200, 429]
        assert await _codes(c, 5, "POST", "/v1/webhooks/sms-dlr") == [200] * 4 + [429]


async def test_signed_in_people_behind_one_address_do_not_share_a_budget() -> None:
    async with _client() as c:
        a = {"Authorization": "Bearer good-alice"}
        b = {"Authorization": "Bearer good-bob"}
        assert await _codes(c, 6, headers=a) == [200] * 5 + [429]
        assert await _codes(c, 1, headers=b) == [200]


async def test_a_forged_token_buys_nothing() -> None:
    async with _client() as c:
        codes = [
            (await c.get("/v1/x", headers={"Authorization": f"Bearer junk{i}"})).status_code
            for i in range(4)
        ]
    assert codes == [200, 200, 200, 429]


async def test_health_checks_preflights_and_the_web_server_are_never_refused() -> None:
    async with _client() as c:
        assert await _codes(c, 9, path="/v1/meta/health") == [200] * 9
        assert await _codes(c, 9, "OPTIONS") == [200] * 9
        assert await _codes(c, 9, headers={"X-Internal-Token": "i" * 32}) == [200] * 9
        assert (await _codes(c, 4, headers={"X-Internal-Token": "wrong"}))[-1] == 429


async def test_the_address_comes_from_the_trusted_proxy_only() -> None:
    async with _client(trusted_proxy_count=1) as c:
        for i in range(3):
            await c.get("/v1/x", headers={"X-Forwarded-For": f"10.0.0.{i}, 198.51.100.1"})
        spoofed = await c.get("/v1/x", headers={"X-Forwarded-For": "10.9.9.9, 198.51.100.1"})
        other = await c.get("/v1/x", headers={"X-Forwarded-For": "198.51.100.2"})
    assert (spoofed.status_code, other.status_code) == (429, 200)


async def test_redis_being_down_falls_back_to_counting_in_the_process() -> None:
    counter = RedisCounter("redis://127.0.0.1:1/0")
    assert [await counter.hit("k", 60) for _ in range(3)] == [1, 2, 3]


async def test_memory_counter_stays_bounded() -> None:
    counter = MemoryCounter(max_keys=10)
    for i in range(100):
        await counter.hit(f"k{i}", 60)
    assert len(counter._counts) <= 10


def test_production_needs_to_know_about_the_proxy() -> None:
    # Called directly: a whole production configuration is beside the point here.
    unsafe = Settings(app_env="test").model_copy(update={"app_env": "production"})
    with pytest.raises(ValueError, match="TRUSTED_PROXY_COUNT"):
        unsafe._guard_rate_limits()
    unsafe.model_copy(update={"trusted_proxy_count": 1})._guard_rate_limits()
    with pytest.raises(ValueError, match="INTERNAL_API_TOKEN"):
        Settings(app_env="test", internal_api_token="short")


@pytest.mark.db
async def test_the_application_applies_the_limits(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(rate_limit_enabled=True, rate_limit_read=2)
    codes = [(await env.client.get("/v1/meta/client-config")).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
