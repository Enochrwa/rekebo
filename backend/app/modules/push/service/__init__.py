"""Push: register phones, and tell them (S9-04).

A push is only ever a nudge to open the app: the words are generic (see `copy`), the person's
topic switches and quiet hours still apply, and a token the provider says is dead is revoked."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.core.push import DEVICE_GONE, PushGateway, PushMessage
from app.db.rls import system_context
from app.db.uuid7 import uuid7
from app.modules.push import repo
from app.modules.push.models import MAX_LIVE_TOKENS, PushToken
from app.modules.push.service import copy
from app.modules.push.service.routes import path_for

log = structlog.get_logger()

SEND_TOPIC = "push.send"


@dataclass(frozen=True)
class Outcome:
    sent: int = 0
    revoked: int = 0
    failed: int = 0


async def register(
    session: AsyncSession,
    *,
    user_id: UUID,
    token: str,
    platform: str,
    app_version: str,
    locale: str,
    now: datetime,
) -> PushToken:
    """Idempotent. A token seen again moves to whoever holds the phone now (a shared or resold
    phone must stop notifying the previous person) and is un-revoked."""
    # The token may belong to someone else right now, whom row security hides from this caller;
    # every change happens inside the system context (entering it would flush a change made before).
    async with system_context(session):
        row = await repo.by_token(session, token)
        if row is None:
            row = PushToken(
                id=uuid7(),
                user_id=user_id,
                token=token,
                platform=platform,
                app_version=app_version,
                locale=locale,
                last_seen_at=now,
            )
            session.add(row)
        else:
            row.user_id = user_id
            row.platform, row.app_version, row.locale = platform, app_version, locale
            row.last_seen_at, row.revoked_at, row.last_error = now, None, None
    live = await repo.live_for_user(session, user_id)
    if len(live) > MAX_LIVE_TOKENS:  # keep the newest; the phone that registered now stays
        stale = [t.id for t in live if t.id != row.id][: len(live) - MAX_LIVE_TOKENS]
        await repo.revoke_many(session, stale, now=now, error="limit")
    return row


async def list_live(session: AsyncSession, user_id: UUID) -> list[PushToken]:
    return await repo.live_for_user(session, user_id)


async def revoke(session: AsyncSession, *, user_id: UUID, token_id: UUID, now: datetime) -> None:
    row = await repo.get_for_user(session, user_id, token_id)
    if row is None:
        raise NotFound("push.token_not_found")
    await repo.revoke_many(session, [row.id], now=now)


def build_messages(
    tokens: list[PushToken], *, kind: str, ids: Mapping[str, object]
) -> list[PushMessage]:
    path = path_for(kind, ids)
    out = []
    for token in tokens:
        title, body = copy.words(kind, token.locale)
        out.append(
            PushMessage(
                token=token.token,
                title=title,
                body=body,
                data={"kind": kind, "path": path},
                channel_id=copy.channel_of(kind),
            )
        )
    return out


async def deliver(
    session: AsyncSession,
    gateway: PushGateway,
    *,
    user_id: UUID,
    kind: str,
    ids: Mapping[str, object],
    now: datetime,
) -> Outcome:
    """Send one notification to every live phone of one person. Needs the system RLS context."""
    tokens = await repo.live_for_user(session, user_id)
    if not tokens:
        return Outcome()
    receipts = await gateway.send(build_messages(tokens, kind=kind, ids=ids))
    gone = [t.id for t, r in zip(tokens, receipts, strict=True) if r.error_code == DEVICE_GONE]
    failed = [
        t.id
        for t, r in zip(tokens, receipts, strict=True)
        if not r.accepted and r.error_code != DEVICE_GONE
    ]
    await repo.revoke_many(session, gone, now=now, error=DEVICE_GONE)
    errors = {r.error_code for r in receipts if not r.accepted and r.error_code} - {DEVICE_GONE}
    if failed:
        await repo.note_error(session, failed, sorted(errors)[0] if errors else "rejected")
    return Outcome(
        sent=sum(1 for r in receipts if r.accepted), revoked=len(gone), failed=len(failed)
    )


__all__ = ["SEND_TOPIC", "Outcome", "build_messages", "deliver", "list_live", "register", "revoke"]
