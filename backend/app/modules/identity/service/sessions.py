"""Sessions and tokens (S1-03): EdDSA access JWT, opaque rotating refresh, reuse detection."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, Forbidden, NotFound, Unauthorized
from app.core.security import (
    TokenError,
    hash_refresh_token,
    new_refresh_token,
)
from app.db.uuid7 import uuid7
from app.modules.audit import service as audit
from app.modules.identity.models import AuthSession, User
from app.modules.identity.repo import sessions as repo
from app.modules.identity.repo import users as users_repo
from app.modules.identity.service.context import IdentityContext

TOUCH_AFTER = timedelta(minutes=5)


@dataclass(frozen=True)
class Principal:
    """Authenticated caller. Business roles are NOT here — they are checked per request
    against memberships (api-design §2.6). Platform roles come from the signed token."""

    user_id: UUID
    session_id: UUID
    roles: frozenset[str]
    # When this device last proved its second factor (S11-02); None = never in this session.
    mfa_at: datetime | None = None


@dataclass(frozen=True)
class TokenPair:
    access_token: str
    expires_in: int
    refresh_token: str
    session_id: UUID


async def start_session(
    session: AsyncSession,
    ctx: IdentityContext,
    user: User,
    *,
    device_label: str | None,
    client: str | None,
    ip_hash: str | None,
    now: datetime,
) -> TokenPair:
    family_id = uuid7()
    refresh = new_refresh_token()
    await repo.add(
        session,
        AuthSession(
            id=uuid7(),
            user_id=user.id,
            family_id=family_id,
            refresh_hash=hash_refresh_token(refresh),
            device_label=(device_label or None) and device_label[:80],
            client=(client or None) and client[:80],
            ip_hash=ip_hash,
            family_created_at=now,
            last_seen_at=now,
            created_at=now,
            expires_at=now + timedelta(days=ctx.settings.refresh_token_ttl_days),
        ),
    )
    return await _pair(session, ctx, user.id, family_id, refresh, now)


async def _pair(
    session: AsyncSession,
    ctx: IdentityContext,
    user_id: UUID,
    family_id: UUID,
    refresh: str,
    now: datetime,
) -> TokenPair:
    roles = await users_repo.platform_roles_of(session, user_id)
    token, _ = ctx.keyring.issue_access_token(
        user_id=user_id,
        session_id=family_id,
        roles=roles,
        ttl_seconds=ctx.settings.access_token_ttl_seconds,
        now=now,
    )
    return TokenPair(
        access_token=token,
        expires_in=ctx.settings.access_token_ttl_seconds,
        refresh_token=refresh,
        session_id=family_id,
    )


async def refresh(
    session: AsyncSession,
    ctx: IdentityContext,
    *,
    refresh_token: str,
    client: str | None,
    ip_hash: str | None,
    now: datetime,
) -> tuple[TokenPair, UUID]:
    row = await repo.get_by_refresh_hash(session, hash_refresh_token(refresh_token), lock=True)
    if row is None:
        raise Unauthorized("auth.refresh_invalid")
    if row.revoked_at is not None:
        raise Unauthorized("auth.session_revoked")

    if row.rotated_at is not None:
        # This token was already exchanged. Within the grace window it is a benign race
        # (two tabs); beyond it, the old token has leaked → burn the whole family.
        if now - row.rotated_at <= timedelta(seconds=ctx.settings.refresh_reuse_grace_seconds):
            raise AppError(
                "auth.refresh_in_flight",
                status=409,
                title="Refresh already in progress",
                headers={"Retry-After": "1"},
            )
        await repo.revoke_family(session, family_id=row.family_id, reason="reuse_detected", now=now)
        await audit.record(
            session,
            action="auth.refresh_reuse_detected",
            entity_type="session",
            entity_id=row.family_id,
            actor_user_id=row.user_id,
            actor_type="system",
            ip_hash=ip_hash,
            meta={"client": (client or "")[:80]},
        )
        raise Unauthorized("auth.refresh_reused", persist=True)

    if row.expires_at <= now:
        await repo.revoke_family(session, family_id=row.family_id, reason="expired", now=now)
        raise Unauthorized("auth.session_expired", persist=True)

    user = await users_repo.get_user(session, row.user_id)
    if user is None or user.status != "active":
        await repo.revoke_family(session, family_id=row.family_id, reason="admin", now=now)
        raise Forbidden("auth.account_unavailable")

    new_token = new_refresh_token()
    row.rotated_at = now
    await repo.add(
        session,
        AuthSession(
            id=uuid7(),
            user_id=row.user_id,
            family_id=row.family_id,
            parent_id=row.id,
            mfa_verified_at=row.mfa_verified_at,
            refresh_hash=hash_refresh_token(new_token),
            device_label=row.device_label,
            client=(client or row.client or None) and (client or row.client or "")[:80],
            ip_hash=ip_hash or row.ip_hash,
            family_created_at=row.family_created_at,
            last_seen_at=now,
            created_at=now,
            expires_at=now + timedelta(days=ctx.settings.refresh_token_ttl_days),
        ),
    )
    pair = await _pair(session, ctx, row.user_id, row.family_id, new_token, now)
    return pair, row.user_id


async def authenticate_access_token(
    session: AsyncSession, ctx: IdentityContext, token: str, *, now: datetime
) -> Principal:
    """Verify the JWT, then confirm its session family is still live (so logout / 'revoke this
    device' take effect immediately instead of after ≤15 minutes)."""
    try:
        claims = ctx.keyring.verify_access_token(token, now=now)
    except TokenError as exc:
        code = "auth.token_expired" if exc.reason == "expired" else "auth.token_invalid"
        raise Unauthorized(code) from exc
    found = await repo.head_with_user_status(
        session, family_id=claims.session_id, user_id=claims.user_id
    )
    if found is None:
        raise Unauthorized("auth.session_revoked")
    head, status = found
    if status != "active":
        raise Unauthorized("auth.session_revoked")
    if now - head.last_seen_at > TOUCH_AFTER:
        head.last_seen_at = now
    return Principal(
        user_id=claims.user_id,
        session_id=claims.session_id,
        roles=claims.roles,
        mfa_at=head.mfa_verified_at,
    )


async def logout_family(
    session: AsyncSession,
    *,
    user_id: UUID,
    family_id: UUID,
    reason: str,
    now: datetime,
    ip_hash: str | None,
) -> None:
    changed = await repo.revoke_family(session, family_id=family_id, reason=reason, now=now)
    if changed:
        await audit.record(
            session,
            action=f"auth.{reason}",
            entity_type="session",
            entity_id=family_id,
            actor_user_id=user_id,
            ip_hash=ip_hash,
        )


async def logout_by_refresh_token(
    session: AsyncSession, *, refresh_token: str, now: datetime, ip_hash: str | None
) -> None:
    """Sign-out with only the refresh token (the access token may already be expired)."""
    row = await repo.get_by_refresh_hash(session, hash_refresh_token(refresh_token))
    if row is not None:
        await logout_family(
            session,
            user_id=row.user_id,
            family_id=row.family_id,
            reason="logout",
            now=now,
            ip_hash=ip_hash,
        )


async def list_sessions(
    session: AsyncSession, *, user_id: UUID, now: datetime
) -> list[AuthSession]:
    return await repo.live_heads(session, user_id=user_id, now=now)


async def revoke_session(
    session: AsyncSession, *, user_id: UUID, family_id: UUID, now: datetime, ip_hash: str | None
) -> None:
    heads = await repo.live_heads(session, user_id=user_id, now=now)
    if not any(h.family_id == family_id for h in heads):
        raise NotFound("session.not_found")
    await logout_family(
        session,
        user_id=user_id,
        family_id=family_id,
        reason="user_revoked",
        now=now,
        ip_hash=ip_hash,
    )


async def revoke_other_sessions(
    session: AsyncSession, *, user_id: UUID, keep_family: UUID, now: datetime, ip_hash: str | None
) -> int:
    heads = await repo.live_heads(session, user_id=user_id, now=now)
    targets = [h for h in heads if h.family_id != keep_family]
    await repo.revoke_all_for_user(
        session, user_id=user_id, reason="user_revoked", now=now, except_family=keep_family
    )
    if targets:
        await audit.record(
            session,
            action="auth.user_revoked_others",
            entity_type="session",
            actor_user_id=user_id,
            ip_hash=ip_hash,
            meta={"sessions": len(targets)},
        )
    return len(targets)
