"""Marketing consent: what a person agreed to, the proof of it, and when an offer may be sent
(S29-03, S29-04, ADR-0046).

The rules follow RURA regulation 001/R/STD-CMR/RURA/018 as the sprint plan records it; counsel
must confirm them (H-104) before `MARKETING_SENDS_ENABLED` is set.

- No offer between 19:00 and 07:00 Africa/Kigali unless the person separately agreed to that.
- The person's own quiet hours, when they set them, apply as well.
- A stop takes effect at once: a held message is checked again when it is about to leave."""

import hashlib
import hmac
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import Hasher
from app.modules.notifications import repo
from app.modules.notifications.models import CHANNELS, MarketingConsent, NotificationPreference
from app.modules.notifications.repo import marketing as mrepo
from app.modules.notifications.service.quiet import is_quiet, quiet_ends_at

OFFER_TEMPLATE = "promo.offer"
STOPPED_TEMPLATE = "promo.stopped"
LEGAL_NIGHT_START, LEGAL_NIGHT_END = 19 * 60, 7 * 60


def night_ends_at(now: datetime) -> datetime | None:
    """07:00 Kigali when `now` is in the night, for anything a person did not ask for."""
    if is_quiet(now, LEGAL_NIGHT_START, LEGAL_NIGHT_END):
        return quiet_ends_at(now, LEGAL_NIGHT_END)
    return None


# The exact words shown beside the checkboxes. Changing them needs a new version: each consent
# row stores the version, language and hash of what the person actually saw.
WORDING_VERSION = 1
WORDING: dict[str, tuple[str, str]] = {
    "en": (
        "I agree that Rekebo may send me offers from the shops I follow, on the channels I "
        "choose, using the phone number I signed in with. This is optional and does not change "
        "my repair messages. I can stop at any time, free of charge.",
        "Also allow offers between 19:00 and 07:00.",
    ),
    "fr": (
        "J'accepte que Rekebo m'envoie les offres des ateliers que je suis, sur les canaux que "
        "je choisis, au numéro avec lequel je me connecte. C'est facultatif et ne change pas les "
        "messages sur mes réparations. Je peux arrêter à tout moment, gratuitement.",
        "Autoriser aussi les offres entre 19 h et 7 h.",
    ),
}


@dataclass(frozen=True)
class Wording:
    version: int
    lang: str
    text: str
    night_text: str

    @property
    def sha256(self) -> str:
        return hashlib.sha256(f"{self.text}\n{self.night_text}".encode()).hexdigest()


def wording(lang: str) -> Wording:
    """Kinyarwanda falls back to English until the copywriter supplies it; the row records the
    language that was really shown."""
    shown = lang if lang in WORDING else "en"
    return Wording(WORDING_VERSION, shown, *WORDING[shown])


async def grant(
    session: AsyncSession,
    hasher: Hasher,
    *,
    user_id: UUID,
    phone: str | None,
    channels: list[str],
    night_allowed: bool,
    version: int,
    lang: str,
    source: str,
    ip_hash: str | None,
    now: datetime,
) -> None:
    """Make the person's marketing consent equal to `channels`. Unchanged grants are left alone;
    anything else is revoked and, if still wanted, granted again with fresh proof."""
    if channels and phone is None:
        raise AppError("notifications.no_phone", status=409, title="No verified phone")
    shown = wording(lang)
    if channels and version != shown.version:
        raise AppError(
            "marketing.wording_outdated", status=409, title="The consent text has changed"
        )
    digest = hasher.digest("notify-phone", phone) if phone else b""
    current = {row.channel: row for row in await mrepo.active(session, user_id)}
    for channel in CHANNELS:
        row = current.get(channel)
        wanted = channel in channels
        if (
            row is not None
            and wanted
            and row.night_allowed == night_allowed
            and row.wording_version == shown.version
            and hmac.compare_digest(row.phone_hash, digest)
        ):
            continue
        if row is not None:
            await mrepo.revoke(
                session, ids=[row.id], source="changed" if wanted else source, now=now
            )
        if wanted:
            session.add(
                MarketingConsent(
                    user_id=user_id,
                    phone_hash=digest,
                    channel=channel,
                    night_allowed=night_allowed,
                    wording_version=shown.version,
                    wording_lang=shown.lang,
                    wording_sha256=shown.sha256,
                    source=source,
                    ip_hash=ip_hash,
                    granted_at=now,
                )
            )
    await session.flush()


async def usable(session: AsyncSession, *, user_id: UUID, phone_hash: bytes) -> dict[str, bool]:
    """Channel -> whether night sending was agreed, for consents given for THIS number."""
    return {
        row.channel: row.night_allowed
        for row in await mrepo.active(session, user_id)
        if hmac.compare_digest(row.phone_hash, phone_hash)
    }


def next_allowed(
    now: datetime, *, night_allowed: bool, own: NotificationPreference | None
) -> datetime:
    """The first moment from `now` at which an offer may leave."""
    moment = now
    for _ in range(4):  # two windows can push each other forward once or twice
        before = moment
        if not night_allowed and is_quiet(moment, LEGAL_NIGHT_START, LEGAL_NIGHT_END):
            moment = quiet_ends_at(moment, LEGAL_NIGHT_END)
        if own is not None and is_quiet(moment, own.quiet_start_min, own.quiet_end_min):
            moment = quiet_ends_at(moment, own.quiet_end_min)
        if moment == before:
            break
    return moment


async def own_quiet_hours(session: AsyncSession, user_id: UUID) -> NotificationPreference | None:
    return await repo.preference(session, user_id)


async def revoke_for_phone(
    session: AsyncSession, *, phone_hash: bytes, source: str, now: datetime
) -> list[tuple[UUID, str]]:
    """A stop by link or reply. Returns (user id, one revoked consent id) per person affected."""
    rows = await mrepo.active_by_phone(session, phone_hash)
    await mrepo.revoke(session, ids=[r.id for r in rows], source=source, now=now)
    return sorted({r.user_id: str(r.id) for r in rows}.items())


__all__ = [
    "OFFER_TEMPLATE",
    "STOPPED_TEMPLATE",
    "WORDING_VERSION",
    "Wording",
    "grant",
    "next_allowed",
    "own_quiet_hours",
    "revoke_for_phone",
    "usable",
    "wording",
]
