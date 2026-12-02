"""Consent ledger (S1-04): purpose-specific, versioned, revocable (Law 058/2021 mapping)."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.audit import service as audit
from app.modules.identity.models import PrivacyNoticeVersion
from app.modules.identity.repo import consents as repo


@dataclass(frozen=True)
class ConsentRequest:
    purpose: str
    version: int
    granted: bool = True


@dataclass(frozen=True)
class ConsentStatus:
    purpose: str
    required: bool
    current_version: int
    granted: bool
    granted_version: int | None
    granted_at: datetime | None
    up_to_date: bool


async def current_purposes(session: AsyncSession, *, now: datetime) -> list[PrivacyNoticeVersion]:
    return await repo.current_notices(session, now=now)


async def status_for(session: AsyncSession, user_id: UUID, *, now: datetime) -> list[ConsentStatus]:
    notices = await repo.current_notices(session, now=now)
    active = await repo.active_consents(session, user_id)
    out: list[ConsentStatus] = []
    for n in notices:
        c = active.get(n.purpose)
        out.append(
            ConsentStatus(
                purpose=n.purpose,
                required=n.required,
                current_version=n.version,
                granted=c is not None,
                granted_version=c.version if c else None,
                granted_at=c.granted_at if c else None,
                up_to_date=c is not None and c.version >= n.version,
            )
        )
    return out


async def pending_required(
    session: AsyncSession, user_id: UUID, *, now: datetime
) -> list[ConsentStatus]:
    """Required purposes the user has not accepted at the current version (re-prompt list)."""
    return [
        s for s in await status_for(session, user_id, now=now) if s.required and not s.up_to_date
    ]


async def missing_required_for_registration(
    session: AsyncSession, provided: list[ConsentRequest], *, now: datetime
) -> list[PrivacyNoticeVersion]:
    notices = await repo.current_notices(session, now=now)
    granted = {c.purpose: c.version for c in provided if c.granted}
    return [n for n in notices if n.required and granted.get(n.purpose, 0) < n.version]


async def apply(
    session: AsyncSession,
    user_id: UUID,
    requests: list[ConsentRequest],
    *,
    evidence: dict[str, object],
    now: datetime,
    ip_hash: str | None = None,
) -> None:
    """Grant/revoke consents. Idempotent: re-granting the current version is a no-op."""
    notices = {n.purpose: n for n in await repo.current_notices(session, now=now)}
    active = await repo.active_consents(session, user_id)
    for req in requests:
        notice = notices.get(req.purpose)
        if notice is None:
            raise AppError(
                "consent.unknown_purpose",
                status=422,
                title="Unknown consent purpose",
                extra={"purpose": req.purpose},
            )
        existing = active.get(req.purpose)
        if req.granted:
            if req.version != notice.version:
                raise AppError(
                    "consent.version_stale",
                    status=409,
                    title="Consent text has changed",
                    extra={"purpose": req.purpose, "current_version": notice.version},
                )
            if existing is not None and existing.version == notice.version:
                continue
            if existing is not None:
                await repo.revoke(session, consent_id=existing.id, now=now)
            await repo.grant(
                session,
                user_id=user_id,
                purpose=req.purpose,
                version=notice.version,
                evidence=evidence,
                now=now,
            )
            await audit.record(
                session,
                action="consent.granted",
                entity_type="consent",
                actor_user_id=user_id,
                ip_hash=ip_hash,
                meta={"purpose": req.purpose, "version": notice.version},
            )
        else:
            if notice.required:
                raise AppError(
                    "consent.required_cannot_revoke",
                    status=422,
                    title="Required consent cannot be withdrawn here",
                    extra={"purpose": req.purpose},
                )
            if existing is None:
                continue
            await repo.revoke(session, consent_id=existing.id, now=now)
            await audit.record(
                session,
                action="consent.revoked",
                entity_type="consent",
                actor_user_id=user_id,
                ip_hash=ip_hash,
                meta={"purpose": req.purpose, "version": existing.version},
            )
