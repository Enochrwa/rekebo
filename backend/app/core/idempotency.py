"""`Idempotency-Key` support (api-design §1).

Usage inside an endpoint (same DB transaction as the work, so a rolled-back request leaves no
key behind and the client may safely retry with the same key):

    handle = await begin_idempotent(session, key=header, principal=..., fingerprint=...)
    if handle.replay: return JSONResponse(handle.replay.body, status_code=handle.replay.status_code)
    ... do the work ...
    await handle.complete(202, {...})
"""

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.platform import IdempotencyKey

KEY_PATTERN = re.compile(r"^[A-Za-z0-9_\-:.]{8,128}$")


@dataclass(frozen=True)
class Replay:
    status_code: int
    body: Any


class IdempotencyHandle:
    def __init__(self, session: AsyncSession, principal: str, key: str | None) -> None:
        self._session = session
        self._principal = principal
        self._key = key
        self.replay: Replay | None = None

    async def complete(self, status_code: int, body: Any) -> None:
        if self._key is None:
            return
        await self._session.execute(
            text(
                "UPDATE idempotency_keys SET status_code = :s, response = CAST(:r AS jsonb) "
                "WHERE principal = :p AND key = :k"
            ),
            {
                "s": status_code,
                "r": json.dumps(body),
                "p": self._principal,
                "k": self._key,
            },
        )


async def begin_idempotent(
    session: AsyncSession, *, key: str | None, principal: str, fingerprint: str
) -> IdempotencyHandle:
    handle = IdempotencyHandle(session, principal, key)
    if key is None:
        return handle
    if not KEY_PATTERN.fullmatch(key):
        raise AppError("idempotency.key_invalid", status=422, title="Invalid Idempotency-Key")
    request_hash = hashlib.sha256(fingerprint.encode()).digest()

    claimed = await session.execute(
        text(
            """
            INSERT INTO idempotency_keys (principal, key, request_hash)
            VALUES (:p, :k, :h)
            ON CONFLICT (principal, key) DO UPDATE
              SET request_hash = EXCLUDED.request_hash, status_code = NULL, response = NULL,
                  created_at = now(), expires_at = now() + interval '24 hours'
              WHERE idempotency_keys.expires_at < now()
            RETURNING 1
            """
        ),
        {"p": principal, "k": key, "h": request_hash},
    )
    if claimed.first() is not None:
        return handle  # first time we see this key (or the old one expired)

    existing = (
        await session.execute(
            select(IdempotencyKey).where(
                IdempotencyKey.principal == principal, IdempotencyKey.key == key
            )
        )
    ).scalar_one()
    if existing.request_hash != request_hash:
        raise AppError(
            "idempotency.key_reuse",
            status=422,
            title="Idempotency-Key reused with a different request",
        )
    if existing.status_code is None:
        raise AppError("idempotency.in_progress", status=409, title="Request still in progress")
    handle.replay = Replay(existing.status_code, existing.response)
    return handle


async def purge_expired(session: AsyncSession, *, now: datetime) -> int:
    """Retention: keys live 24 h (data-model §7)."""
    result = await session.execute(
        text("DELETE FROM idempotency_keys WHERE expires_at < :now"), {"now": now}
    )
    return int(result.rowcount or 0)  # type: ignore[attr-defined]
