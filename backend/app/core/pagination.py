"""Cursor pagination (api-design §1): `?limit=&cursor=` → `{items, next_cursor}`. Never offset."""

import base64
import json
from typing import Any

from pydantic import BaseModel

from app.core.errors import AppError

DEFAULT_LIMIT = 20
MAX_LIMIT = 100


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None = None


def clamp_limit(limit: int | None) -> int:
    if limit is None:
        return DEFAULT_LIMIT
    return max(1, min(limit, MAX_LIMIT))


def encode_cursor(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str | None) -> dict[str, Any] | None:
    if not cursor:
        return None
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        value = json.loads(base64.urlsafe_b64decode(padded.encode()))
    except (ValueError, json.JSONDecodeError) as exc:
        raise AppError("pagination.invalid_cursor", status=400, title="Invalid cursor") from exc
    if not isinstance(value, dict):
        raise AppError("pagination.invalid_cursor", status=400, title="Invalid cursor")
    return value
