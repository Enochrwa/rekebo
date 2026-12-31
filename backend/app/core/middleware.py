"""Pure-ASGI middleware: request id + trace context propagation."""

import re
import time
import uuid

import structlog
from starlette.datastructures import MutableHeaders
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_TRACEPARENT = re.compile(r"^[0-9a-f]{2}-[0-9a-f]{32}-[0-9a-f]{16}-[0-9a-f]{2}$")
log = structlog.get_logger()
# Path segments that act as bearer capabilities must never reach the logs.
_CAPABILITY_PATH = re.compile(r"(/public/(?:requests/track|shared)/)[^/]+")


def loggable_path(path: str) -> str:
    return _CAPABILITY_PATH.sub(r"\1[redacted]", path)


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        incoming = request.headers.get("x-request-id", "")
        request_id = (
            incoming if re.fullmatch(r"[A-Za-z0-9_-]{8,64}", incoming) else uuid.uuid4().hex
        )
        traceparent = request.headers.get("traceparent", "")
        scope.setdefault("state", {})["request_id"] = request_id

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        started = time.perf_counter()
        status_holder = {"status": 500}

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                status_holder["status"] = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-Id"] = request_id
                if _TRACEPARENT.match(traceparent):
                    headers["traceparent"] = traceparent
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            log.info(
                "request",
                method=scope["method"],
                path=loggable_path(scope["path"]),
                status=status_holder["status"],
                duration_ms=round((time.perf_counter() - started) * 1000, 1),
            )
