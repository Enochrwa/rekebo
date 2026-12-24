"""S11-01 pen-test prep: an automated sweep of the whole HTTP surface.

Every operation in the OpenAPI document is called with no credentials. Anything not on the explicit
public list must refuse with 401. A new route that forgets its auth dependency fails this test, so
the public surface can only grow on purpose (add it to PUBLIC with a reason in review).
"""

import re
from uuid import UUID

import pytest

from tests.conftest import auth, sign_in

pytestmark = pytest.mark.db

ZERO = str(UUID(int=1))
# (method, path template) -> why it is public. Reviewed at the launch gate.
PUBLIC: dict[tuple[str, str], str] = {
    ("GET", "/v1/auth/csrf"): "issues the double-submit token",
    ("GET", "/v1/admin-areas"): "public reference data (districts, sectors)",
    ("GET", "/v1/categories"): "public reference data",
    ("GET", "/v1/device-models"): "public reference data",
    ("GET", "/v1/device-catalogue"): "published Know-Your-Device pages",
    ("GET", "/v1/device-catalogue/{slug}"): "published profile only; drafts are 404",
    ("GET", "/v1/health-questions"): "static question list, no data",
    (
        "POST",
        "/v1/advisor/repair-or-replace",
    ): "pure rules on typed figures; a device needs sign-in",
    ("GET", "/v1/impact"): "aggregate estimate, suppressed below ten devices",
    ("GET", "/v1/plans"): "price list: what is on sale, no shop or personal data",
    ("GET", "/v1/businesses/slug-check"): "availability check while choosing a shop address",
    ("GET", "/v1/conversations/quick-replies"): "static canned phrases",
    ("GET", "/v1/webhooks/whatsapp"): "provider verification handshake (shared secret)",
    ("POST", "/v1/webhooks/whatsapp"): "signature-verified provider callback",
    ("POST", "/v1/webhooks/sms-inbound"): "signature-verified provider callback",
    ("POST", "/v1/webhooks/sms-dlr"): "signature-verified provider callback",
    ("POST", "/v1/webhooks/psp/{provider_name}"): "signature-verified provider callback",
}
# Guest-capable routes: a signed-in user OR a phone-verified guest token / capability link is
# checked inside the service (covered by the guest-flow tests). They must still never 5xx.
GUEST_CAPABLE = (
    "/v1/guest/",
    "/v1/requests",
    "/v1/quotes/{quote_id}/approve",
    "/v1/quotes/{quote_id}/decline",
    "/v1/reviews",
    "/v1/conversations",
    "/v1/me/tickets/{ticket_id}/dispute",
    "/v1/me/disputes/",
)
PUBLIC_PREFIXES = (
    ("GET", "/v1/meta/"),  # health, readiness, client config
    ("POST", "/v1/auth/"),  # sign-in, refresh, logout use their own proofs
    ("GET", "/v1/geo/"),
    ("GET", "/v1/catalog"),
    ("GET", "/v1/discovery"),  # public search
    ("GET", "/v1/public/"),  # public shop pages, public Passport
    ("POST", "/v1/public/"),  # guest requests, tracked by capability token
    ("GET", "/v1/shops/"),
    ("GET", "/v1/lookups"),
)


def _fill(path: str) -> str:
    return re.sub(r"\{[^}]+\}", ZERO, path)


def _is_public(method: str, path: str) -> bool:
    if (method, path) in PUBLIC:
        return True
    return any(method == m and path.startswith(p) for m, p in PUBLIC_PREFIXES)


async def test_every_non_public_operation_refuses_anonymous_callers(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    spec = (await env.client.get("/v1/openapi.json")).json()
    leaks: list[str] = []
    checked = 0
    for path, item in spec["paths"].items():
        for method in item:
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            m = method.upper()
            if _is_public(m, path):
                continue
            checked += 1
            r = await env.client.request(m, _fill(path), json={} if m != "GET" else None)
            guest = m != "GET" and path.startswith(GUEST_CAPABLE)
            if r.status_code >= 500 or (not guest and r.status_code not in (401, 403)):
                leaks.append(f"{m} {path} -> {r.status_code}")
    assert checked > 100
    assert not leaks, "anonymous access:\n" + "\n".join(leaks)


async def test_ordinary_user_is_refused_on_every_admin_operation(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    user = await sign_in(env)
    spec = (await env.client.get("/v1/openapi.json")).json()
    bad: list[str] = []
    n = 0
    for path, item in spec["paths"].items():
        if not path.startswith("/v1/admin/"):
            continue
        for method in item:
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            n += 1
            r = await env.client.request(
                method.upper(),
                _fill(path),
                json={} if method != "get" else None,
                headers=auth(user),
            )
            if r.status_code != 403:
                bad.append(f"{method.upper()} {path} -> {r.status_code}")
    assert n > 20
    assert not bad, "\n".join(bad)


async def test_metrics_endpoint_needs_its_token(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(metrics_token="m" * 24)
    assert (await env.client.get("/metrics")).status_code == 401
    wrong = await env.client.get("/metrics", headers={"Authorization": "Bearer nope"})
    assert wrong.status_code == 401
    ok = await env.client.get("/metrics", headers={"Authorization": "Bearer " + "m" * 24})
    assert ok.status_code == 200 and "rekebo_outbox_pending" in ok.text
    assert "rekebo_http_requests_total" in ok.text


async def test_api_answers_carry_security_headers_and_no_server_banner(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    r = await env.client.get("/v1/meta/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
