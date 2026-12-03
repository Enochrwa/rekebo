"""Web session cookies. The refresh token never reaches JavaScript (httpOnly); CSRF uses a
double-submit pair: an httpOnly cookie plus the same value echoed in `X-CSRF-Token` (the value is
delivered in the JSON body, which works across the web and API origins)."""

import hmac

from fastapi import Request, Response

from app.core.config import Settings
from app.core.errors import AppError

REFRESH_COOKIE = "rekebo_rt"
CSRF_COOKIE = "rekebo_csrf"
CSRF_HEADER = "x-csrf-token"
COOKIE_PATH = "/v1/auth"


def is_web_client(request: Request) -> bool:
    return request.headers.get("x-client", "").lower().startswith("web/")


def set_session_cookies(
    response: Response, settings: Settings, *, refresh_token: str, csrf_token: str
) -> None:
    max_age = settings.refresh_token_ttl_days * 86400
    for name, value in ((REFRESH_COOKIE, refresh_token), (CSRF_COOKIE, csrf_token)):
        response.set_cookie(
            name,
            value,
            max_age=max_age,
            path=COOKIE_PATH,
            httponly=True,
            secure=settings.cookie_secure,
            samesite="lax",
        )


def clear_session_cookies(response: Response, settings: Settings) -> None:
    for name in (REFRESH_COOKIE, CSRF_COOKIE):
        response.delete_cookie(
            name,
            path=COOKIE_PATH,
            httponly=True,
            secure=settings.cookie_secure,
            samesite="lax",
        )


def require_csrf(request: Request) -> None:
    cookie = request.cookies.get(CSRF_COOKIE, "")
    header = request.headers.get(CSRF_HEADER, "")
    if not cookie or not header or not hmac.compare_digest(cookie, header):
        raise AppError("auth.csrf_failed", status=403, title="CSRF check failed")
