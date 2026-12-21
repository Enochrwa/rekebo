"""Error reporting to GlitchTip/Sentry with the same scrubbing as the logs (S11-03).

Off unless SENTRY_DSN is set. Nothing personal leaves the process: no default PII, request
bodies/cookies/headers dropped, user reduced to an opaque id, every string run through `scrub`.
"""

from typing import Any

from app.core.config import Settings
from app.core.logging import _scrub_value, scrub

_DROP_REQUEST_KEYS = ("data", "cookies", "headers", "query_string", "env")


def scrub_event(
    event: dict[str, Any], _hint: dict[str, Any] | None = None
) -> dict[str, Any] | None:
    request = event.get("request")
    if isinstance(request, dict):
        for key in _DROP_REQUEST_KEYS:
            request.pop(key, None)
        if "url" in request:
            request["url"] = _scrub_value(request["url"])
    user = event.get("user")
    if isinstance(user, dict):
        event["user"] = {"id": user["id"]} if "id" in user else {}
    for section in ("extra", "contexts", "tags"):
        if isinstance(event.get(section), dict):
            event[section] = scrub(event[section])
    for crumb in (
        (event.get("breadcrumbs") or {}).get("values", [])
        if isinstance(event.get("breadcrumbs"), dict)
        else []
    ):
        crumb.pop("data", None)
        if "message" in crumb:
            crumb["message"] = _scrub_value(crumb["message"])
    for exc in (event.get("exception") or {}).get("values", []):
        if "value" in exc:
            exc["value"] = _scrub_value(exc["value"])
        for frame in (exc.get("stacktrace") or {}).get("frames", []):
            frame.pop("vars", None)
    if "message" in event:
        event["message"] = _scrub_value(event["message"])
    return event


def init_error_reporting(settings: Settings) -> bool:
    if not settings.sentry_dsn:
        return False
    import sentry_sdk

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.app_env,
        release=settings.app_version,
        max_request_body_size="never",
        traces_sample_rate=settings.sentry_traces_sample_rate,
        before_send=scrub_event,  # type: ignore[arg-type]
    )
    return True
