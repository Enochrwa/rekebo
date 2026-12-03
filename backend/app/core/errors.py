"""RFC 9457 problem+json errors with stable machine codes (clients translate by `code`)."""

import math
from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

PROBLEM_JSON = "application/problem+json"
log = structlog.get_logger()


class AppError(Exception):
    """Domain error. `code` is a stable dotted identifier, e.g. `quote.expired`."""

    def __init__(
        self,
        code: str,
        *,
        status: int = 400,
        title: str | None = None,
        detail: str | None = None,
        extra: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        persist: bool = False,
    ) -> None:
        super().__init__(code)
        self.code = code
        self.status = status
        self.title = title or code
        self.detail = detail
        self.extra = extra or {}
        self.headers = headers or {}
        # True ⇒ the request's DB transaction is COMMITTED even though an error is returned
        # (failed-OTP counters, refresh-reuse family revocation must not be rolled back).
        self.persist = persist


class NotFound(AppError):
    def __init__(self, code: str = "resource.not_found", detail: str | None = None) -> None:
        super().__init__(code, status=404, title="Not found", detail=detail)


class Forbidden(AppError):
    def __init__(self, code: str = "auth.forbidden", detail: str | None = None) -> None:
        super().__init__(code, status=403, title="Forbidden", detail=detail)


class Unauthorized(AppError):
    def __init__(
        self,
        code: str = "auth.unauthorized",
        detail: str | None = None,
        *,
        persist: bool = False,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            code,
            status=401,
            title="Unauthorized",
            detail=detail,
            persist=persist,
            extra=extra,
            headers={"WWW-Authenticate": "Bearer"},
        )


class Conflict(AppError):
    def __init__(self, code: str = "resource.conflict", detail: str | None = None) -> None:
        super().__init__(code, status=409, title="Conflict", detail=detail)


class TooManyRequests(AppError):
    """429 with `Retry-After` (api-design §1 rate limiting)."""

    def __init__(
        self, code: str = "rate_limited", *, retry_after: float, detail: str | None = None
    ) -> None:
        retry_after = max(1, math.ceil(retry_after))
        super().__init__(
            code,
            status=429,
            title="Too many requests",
            detail=detail,
            headers={"Retry-After": str(retry_after)},
            extra={"retry_after": retry_after},
        )


def problem(
    request: Request,
    *,
    status: int,
    code: str,
    title: str,
    detail: str | None = None,
    extra: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {
        "type": f"https://rekebo.com/problems/{code}",
        "title": title,
        "status": status,
        "code": code,
        "instance": request.url.path,
    }
    if detail:
        body["detail"] = detail
    body.update(extra or {})
    request_id = getattr(request.state, "request_id", None)
    if request_id:
        body["request_id"] = request_id
    return JSONResponse(body, status_code=status, media_type=PROBLEM_JSON, headers=headers)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:
        return problem(
            request,
            status=exc.status,
            code=exc.code,
            title=exc.title,
            detail=exc.detail,
            extra=exc.extra,
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {"field": ".".join(str(p) for p in e["loc"] if p != "body"), "code": e["type"]}
            for e in exc.errors()
        ]
        return problem(
            request,
            status=422,
            code="validation.failed",
            title="Validation failed",
            extra={"errors": errors},
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return problem(
            request, status=exc.status_code, code=f"http.{exc.status_code}", title=str(exc.detail)
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.error("unhandled_exception", exc_type=type(exc).__name__, exc_info=exc)
        return problem(request, status=500, code="internal.error", title="Internal error")
