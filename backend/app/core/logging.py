"""Structured logging with a PII scrubber (data classes C2/C3/C4 must never reach logs)."""

import logging
import re
from collections.abc import Mapping, MutableMapping
from typing import Any

import structlog

SENSITIVE_KEYS = frozenset(
    {
        "phone",
        "msisdn",
        "name",
        "display_name",
        "email",
        "address",
        "imei",
        "serial",
        "token",
        "access_token",
        "refresh_token",
        "authorization",
        "cookie",
        "password",
        "code",
        "otp",
        "secret",
        "api_key",
        "body",
        "message",
        "text",
    }
)
_E164 = re.compile(r"\+?\b2507\d{8}\b|\+\d{10,15}\b")
_REDACTED = "[redacted]"


def _scrub_value(value: Any) -> Any:
    if isinstance(value, str):
        return _E164.sub(_REDACTED, value)
    if isinstance(value, Mapping):
        return scrub(value)
    if isinstance(value, list | tuple):
        return [_scrub_value(v) for v in value]
    return value


def scrub(data: Mapping[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in data.items():
        out[key] = _REDACTED if key.lower() in SENSITIVE_KEYS else _scrub_value(value)
    return out


def pii_scrubber(
    _logger: Any, _method: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    scrubbed = scrub(event_dict)
    event_dict.clear()
    event_dict.update(scrubbed)
    return event_dict


def configure_logging(level: str = "INFO", json_output: bool = True) -> None:
    logging.basicConfig(format="%(message)s", level=level.upper())
    renderer: Any = (
        structlog.processors.JSONRenderer() if json_output else structlog.dev.ConsoleRenderer()
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.format_exc_info,
            pii_scrubber,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(level.upper())),
        cache_logger_on_first_use=True,
    )
