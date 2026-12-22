"""S11-01/S11-03: response headers, request limits, metrics, scrubbing of logs and error events."""

import base64
import json

import pytest
from app.core.errors_report import scrub_event
from app.core.headers import BodyLimitMiddleware, SecurityHeadersMiddleware
from app.core.logging import scrub
from app.core.metrics import Registry
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient


def _app() -> FastAPI:
    app = FastAPI()

    @app.post("/echo")
    async def echo(body: dict) -> dict:  # type: ignore[type-arg]
        return body

    @app.get("/x")
    async def x() -> dict[str, int]:
        return {"a": 1}

    app.add_middleware(BodyLimitMiddleware, max_bytes=100)
    app.add_middleware(SecurityHeadersMiddleware, hsts=True)
    return app


async def test_security_headers_on_every_answer() -> None:
    async with AsyncClient(transport=ASGITransport(app=_app()), base_url="http://t") as c:
        r = await c.get("/x")
    h = r.headers
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in h["content-security-policy"]
    assert h["cache-control"] == "no-store" and h["referrer-policy"] == "no-referrer"
    assert "max-age=31536000" in h["strict-transport-security"]


async def test_oversized_bodies_are_refused_before_processing() -> None:
    async with AsyncClient(transport=ASGITransport(app=_app()), base_url="http://t") as c:
        big = await c.post("/echo", json={"pad": "x" * 500})
        ok = await c.post("/echo", json={"pad": "x"})
    assert big.status_code == 413 and big.json()["code"] == "request.too_large"
    assert ok.status_code == 200


def test_metrics_render_uses_templates_and_gauges() -> None:
    reg = Registry()
    reg.observe("GET", "/v1/shops/{id}", 200, 0.03)
    reg.observe("GET", "/v1/shops/{id}", 503, 3.0)
    text = reg.render({"rekebo_outbox_pending": 4})
    assert 'route="/v1/shops/{id}",class="2xx"} 1' in text
    assert 'class="5xx"} 1' in text
    assert "rekebo_outbox_pending 4" in text
    assert 'le="+Inf"} 2' in text


@pytest.mark.parametrize(
    "secret",
    [
        "Bearer abcdefghijklmnop1234",
        ".".join(
            base64.urlsafe_b64encode(part).decode().rstrip("=")
            for part in (b'{"alg":"HS256"}', b'{"sub":"1234567890"}', b"abcdEFGH1234")
        ),
        "rk1_AbCdEfGhIjKlMnOpQrStUv",
        "https://s3/x?X-Amz-Signature=deadbeef1234&a=1",
        "otpauth://totp/Rekebo:+250788123456?secret=JBSWY3DPEHPK3PXP",
        "recovery abcde-fghjk used",
        "call +250788123456 now",
    ],
)
def test_log_scrubber_removes_credentials_from_free_text(secret: str) -> None:
    out = json.dumps(scrub({"event": secret}))
    for needle in ("abcdefghijklmnop1234", "eyJzdWIi", "AbCdEfGhIj", "deadbeef", "JBSWY3DP"):
        assert needle not in out
    assert "788123456" not in out and "fghjk" not in out


def test_log_scrubber_redacts_sensitive_keys_by_fragment() -> None:
    out = scrub(
        {"x_guest_token": "abc", "mfa_recovery_codes": ["a"], "refresh": "v", "route": "/ok"}
    )
    assert out["x_guest_token"] == "[redacted]" and out["mfa_recovery_codes"] == "[redacted]"
    assert out["route"] == "/ok"


def test_error_events_are_stripped_before_leaving_the_process() -> None:
    event = {
        "request": {
            "url": "https://api/x?token=abc123",
            "data": {"phone": "+250788123456"},
            "cookies": {"a": "b"},
            "headers": {"authorization": "Bearer xxxxxxxxxx"},
        },
        "user": {"id": "u1", "ip_address": "1.2.3.4", "email": "a@b.c"},
        "exception": {
            "values": [
                {
                    "value": "failed for +250788123456",
                    "stacktrace": {"frames": [{"vars": {"code": "123456"}}]},
                }
            ]
        },
        "breadcrumbs": {"values": [{"message": "Bearer abcdefghijkl", "data": {"body": "x"}}]},
        "extra": {"phone": "+250788123456", "ok": 1},
    }
    out = scrub_event(event)
    blob = json.dumps(out)
    assert out["request"].keys() == {"url"} and out["user"] == {"id": "u1"}
    for needle in ("250788123456", '123456"', "abc123", "abcdefghijkl", "a@b.c", "1.2.3.4"):
        assert needle not in blob
    assert out["extra"]["ok"] == 1
