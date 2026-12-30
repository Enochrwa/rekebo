"""Voice requests (Sauti pilot, S24, ADR-0044): quota, measurement and the pilot verdict.

Everything runs as the system role; the router passes in the signed-in user's id."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFound
from app.modules.voice.models import VoiceAttempt
from app.modules.voice.service.parser import Found, parse

PURPOSE = "voice_processing"
LANGUAGES = ("rw", "en", "fr")
FIELDS = ("category", "fault", "district", "urgency")
KEEP = timedelta(days=180)

# Proposed pilot exit bar (ADR-0044); the founder confirms or changes it (H-99).
MIN_SAMPLES = 100
MIN_UNDERSTOOD_PCT = 80
MIN_CLEAN_PCT = 70
MAX_P95_MS = 8000


async def used_today(session: AsyncSession, *, now: datetime, user_id: UUID | None = None) -> int:
    stmt = select(func.count()).select_from(VoiceAttempt)
    stmt = stmt.where(VoiceAttempt.created_at > now - timedelta(days=1))
    if user_id:
        stmt = stmt.where(VoiceAttempt.user_id == user_id)
    return int((await session.execute(stmt)).scalar_one())


async def reserve(
    session: AsyncSession,
    *,
    user_id: UUID,
    language: str,
    provider: str,
    size: int,
    daily_limit: int,
    global_limit: int,
    now: datetime,
) -> UUID:
    """Count the attempt before paying for it. The lock stops parallel calls beating the cap."""
    await session.execute(text("SELECT pg_advisory_xact_lock(hashtext('voice_quota'))"))
    if await used_today(session, now=now, user_id=user_id) >= daily_limit:
        raise AppError("voice.daily_limit", status=429, title="Daily voice limit reached")
    if await used_today(session, now=now) >= global_limit:
        raise AppError("voice.busy", status=429, title="Voice is busy, type instead")
    row = VoiceAttempt(
        user_id=user_id,
        language=language,
        provider=provider,
        audio_bytes=size,
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    await session.flush()
    return row.id


async def finish(
    session: AsyncSession,
    attempt_id: UUID,
    *,
    status: str,
    latency_ms: int,
    found: list[str],
    now: datetime,
) -> None:
    row = await session.get(VoiceAttempt, attempt_id)
    if row is not None:
        row.status, row.latency_ms, row.found, row.updated_at = status, latency_ms, found, now


async def record_outcome(
    session: AsyncSession, attempt_id: UUID, *, user_id: UUID, corrected: list[str], now: datetime
) -> None:
    """The customer sent the request. Only the names of the fields they changed are kept."""
    row = await session.get(VoiceAttempt, attempt_id)
    if row is None or row.user_id != user_id or row.status != "ok":
        raise NotFound("voice.not_found")
    if row.submitted_at is None:  # the first answer counts; a retry changes nothing
        row.corrected = sorted(set(corrected) & set(row.found))
        row.submitted_at, row.updated_at = now, now


@dataclass(frozen=True)
class Pilot:
    attempts: int
    understood_pct: int | None
    submitted: int
    clean_pct: int | None
    p95_ms: int | None
    corrections: dict[str, int]
    by_language: dict[str, int]
    verdict: str


def _pct(part: int, whole: int) -> int | None:
    return round(100 * part / whole) if whole else None


def judge(attempts: int, understood: int | None, clean: int | None, p95: int | None) -> str:
    if attempts < MIN_SAMPLES or understood is None or clean is None or p95 is None:
        return "collecting"
    good = understood >= MIN_UNDERSTOOD_PCT and clean >= MIN_CLEAN_PCT and p95 <= MAX_P95_MS
    return "passing" if good else "failing"


async def pilot(session: AsyncSession, *, days: int, now: datetime) -> Pilot:
    since = {"since": now - timedelta(days=days)}
    r: Any = (
        await session.execute(
            text(
                "SELECT count(*) AS n, "
                "count(*) FILTER (WHERE status = 'ok' AND 'category' = ANY(found)) AS understood, "
                "count(submitted_at) AS submitted, "
                "count(*) FILTER (WHERE submitted_at IS NOT NULL AND cardinality(corrected) = 0) "
                "AS clean, "
                "percentile_disc(0.95) WITHIN GROUP (ORDER BY latency_ms) AS p95 "
                "FROM voice_attempts WHERE created_at > :since AND status <> 'pending'"
            ),
            since,
        )
    ).one()
    corrections = dict.fromkeys(FIELDS, 0)
    for row in await session.execute(
        text(
            "SELECT f, count(*) AS n FROM voice_attempts, unnest(corrected) AS f "
            "WHERE created_at > :since GROUP BY f"
        ),
        since,
    ):
        corrections[row.f] = row.n
    by_language = dict.fromkeys(LANGUAGES, 0)
    for row in await session.execute(
        text(
            "SELECT language, count(*) AS n FROM voice_attempts "
            "WHERE created_at > :since GROUP BY language"
        ),
        since,
    ):
        by_language[row.language] = row.n
    understood = _pct(r.understood, r.n)
    clean = _pct(r.clean, r.submitted)
    return Pilot(
        attempts=r.n,
        understood_pct=understood,
        submitted=r.submitted,
        clean_pct=clean,
        p95_ms=r.p95,
        corrections=corrections,
        by_language=by_language,
        verdict=judge(r.n, understood, clean, r.p95),
    )


async def sweep(session: AsyncSession, *, now: datetime) -> int:
    """Close attempts a crash left open and drop old measurements."""
    await session.execute(
        text(
            "UPDATE voice_attempts SET status = 'failed', updated_at = :now "
            "WHERE status = 'pending' AND created_at < :stale"
        ),
        {"now": now, "stale": now - timedelta(hours=1)},
    )
    result = await session.execute(
        text("DELETE FROM voice_attempts WHERE created_at < :old"), {"old": now - KEEP}
    )
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


__all__ = [
    "FIELDS",
    "LANGUAGES",
    "PURPOSE",
    "Found",
    "Pilot",
    "finish",
    "judge",
    "parse",
    "pilot",
    "record_outcome",
    "reserve",
    "sweep",
    "used_today",
]
