"""Retention (data-model §7): OTP challenges 24 h, expired sessions after a short grace.

Run by `scripts/purge_expired.py` (cron / compose job now, Dramatiq schedule in Sprint 4).
"""

from datetime import datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models import AuthSession, OtpChallenge

OTP_RETENTION = timedelta(hours=24)
SESSION_GRACE = timedelta(days=7)  # rows stay briefly past expiry so reuse is still detectable


async def purge_expired(session: AsyncSession, *, now: datetime) -> dict[str, int]:
    otp = await session.execute(
        delete(OtpChallenge).where(OtpChallenge.created_at < now - OTP_RETENTION)
    )
    sessions = await session.execute(
        delete(AuthSession).where(AuthSession.expires_at < now - SESSION_GRACE)
    )
    return {
        "otp_challenges": int(otp.rowcount or 0),  # type: ignore[attr-defined]
        "sessions": int(sessions.rowcount or 0),  # type: ignore[attr-defined]
    }
