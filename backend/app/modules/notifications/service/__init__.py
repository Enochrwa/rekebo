"""Notifications public facade (S4-01, S4-06).

Rules, in order, for every proactive message:
1. a recorded opt-in for this phone and channel, else nothing is sent;
2. the recipient has not switched the topic off;
3. outside quiet hours, else the message is held until they end;
   (offers have their own consent and legal hours: see `marketing.py`)
4. channels are tried in the recipient's order; all failing means retry later.

This module never stores a phone number or a message body."""

import hashlib
import hmac
import json
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.channels import ChannelMessage, ChannelRegistry
from app.core.config import Settings
from app.core.errors import AppError
from app.core.message_templates import TEMPLATES, TOPICS
from app.core.security import Hasher
from app.db.outbox import enqueue
from app.modules.notifications import repo
from app.modules.notifications.models import (
    CHANNELS,
    InAppNotification,
    MarketingConsent,
    NotificationPreference,
)
from app.modules.notifications.repo import marketing as mrepo
from app.modules.notifications.service import marketing
from app.modules.notifications.service.quiet import is_quiet, quiet_ends_at

log = structlog.get_logger()

SEND_TOPIC = "notification.send"
PUSH_TOPIC = "push.send"  # handled by the push module
# WhatsApp allows free-form messages for 24 hours after a person's last message to us.
SERVICE_WINDOW = timedelta(hours=24)
REPLY_MEMORY = timedelta(days=3)
# A later webhook must never move a message backwards.
STATUS_RANK = {"queued": 0, "held": 0, "sent": 1, "failed": 2, "delivered": 3, "read": 4}


class DeliveryFailed(Exception):
    """Every usable channel refused the message; the outbox will retry."""


@dataclass(frozen=True)
class NotificationContext:
    settings: Settings
    hasher: Hasher
    channels: ChannelRegistry


@dataclass(frozen=True)
class Recipient:
    phone: str
    lang: str
    user_id: UUID | None = None


@dataclass(frozen=True)
class Preferences:
    channel_order: list[str]
    quiet_start_min: int
    quiet_end_min: int
    topics_off: list[str]
    opted_in: list[str]


DEFAULTS = Preferences(list(CHANNELS), 21 * 60, 7 * 60, [], [])


def phone_hash(ctx: NotificationContext, phone: str) -> bytes:
    return ctx.hasher.digest("notify-phone", phone)


def stop_token(ctx: NotificationContext, hashed: bytes) -> str:
    """Signed, PII-free, no-login capability: 'stop messaging this number'."""
    return f"{hashed.hex()}-{ctx.hasher.digest('stop', hashed.hex()).hex()[:32]}"


def marketing_stop_token(ctx: NotificationContext, hashed: bytes) -> str:
    """Like `stop_token`, but it ends offers only and leaves repair messages alone."""
    return f"m-{hashed.hex()}-{ctx.hasher.digest('stop-offers', hashed.hex()).hex()[:32]}"


def _parse_marketing_token(ctx: NotificationContext, token: str) -> bytes | None:
    if not token.startswith("m-"):
        return None
    body, _, signature = token[2:].partition("-")
    expected = ctx.hasher.digest("stop-offers", body).hex()[:32]
    try:
        hashed = bytes.fromhex(body)
    except ValueError:
        hashed = b""
    if not hashed or not hmac.compare_digest(signature.encode(), expected.encode()):
        raise AppError("notifications.stop_invalid", status=404, title="Unknown stop link")
    return hashed


def _parse_stop_token(ctx: NotificationContext, token: str) -> bytes:
    body, _, signature = token.partition("-")
    try:
        hashed = bytes.fromhex(body)
    except ValueError:
        hashed = b""
    expected = ctx.hasher.digest("stop", body).hex()[:32]
    if not hashed or not hmac.compare_digest(signature.encode(), expected.encode()):
        raise AppError("notifications.stop_invalid", status=404, title="Unknown stop link")
    return hashed


async def opt_in(
    session: AsyncSession,
    ctx: NotificationContext,
    *,
    phone: str,
    channels: list[str],
    source: str,
    now: datetime,
) -> None:
    for channel in channels:
        if channel in CHANNELS:
            await repo.add_opt_in(
                session,
                phone_hash=phone_hash(ctx, phone),
                channel=channel,
                source=source,
                now=now,
            )


async def stop_by_token(
    session: AsyncSession, ctx: NotificationContext, *, token: str, now: datetime
) -> None:
    offers_only = _parse_marketing_token(ctx, token)
    hashed = offers_only or _parse_stop_token(ctx, token)
    if offers_only is None:
        await repo.revoke_opt_ins(
            session, phone_hash=hashed, channels=list(CHANNELS), source="stop_link", now=now
        )
    await stop_offers(session, ctx, phone_hash=hashed, source="stop_link", now=now)


async def stop_offers(
    session: AsyncSession,
    ctx: NotificationContext,
    *,
    phone_hash: bytes,
    source: str,
    now: datetime,
) -> bool:
    """End offers to a number and confirm it once (article 12). False if none were agreed."""
    stopped = await marketing.revoke_for_phone(
        session, phone_hash=phone_hash, source=source, now=now
    )
    values = {"link": f"{ctx.settings.web_public_url.rstrip('/')}/me/offers"}
    for user_id, consent_id in stopped:
        log_id = await _add_log(
            session,
            user_id=user_id,
            hashed=phone_hash,
            template_key=marketing.STOPPED_TEMPLATE,
            lang="en",
            status="queued",
            reason=None,
            values=values,
            dedupe_key=f"stopped:{consent_id}",
            now=now,
        )
        if log_id is not None:
            await _enqueue_send(session, log_id, values, user_id=user_id, available_at=None)
    return bool(stopped)


async def offer_consents(session: AsyncSession, *, user_id: UUID) -> list[MarketingConsent]:
    """Every grant the person ever made, newest first: the proof they may ask to see."""
    return await mrepo.history(session, user_id)


async def consenting_followers(session: AsyncSession, user_ids: list[UUID]) -> set[UUID]:
    return await mrepo.consenting_users(session, user_ids)


async def has_offer_consent(session: AsyncSession, ctx: NotificationContext, *, phone: str) -> bool:
    return bool(await mrepo.active_by_phone(session, phone_hash(ctx, phone)))


async def _add_log(
    session: AsyncSession,
    *,
    user_id: UUID | None,
    hashed: bytes,
    template_key: str,
    lang: str,
    status: str,
    reason: str | None,
    values: Mapping[str, str],
    dedupe_key: str,
    now: datetime,
    subject: str | None = None,
) -> UUID | None:
    return await repo.add_log(
        session,
        {
            "user_id": user_id,
            "phone_hash": hashed,
            "template_key": template_key,
            "lang": lang,
            "status": status,
            "reason": reason,
            "variables_hash": hashlib.sha256(
                json.dumps(dict(values), sort_keys=True).encode()
            ).hexdigest(),
            "dedupe_key": dedupe_key,
            "subject": subject,
            "created_at": now,  # the injected clock, so stats windows are consistent
            "updated_at": now,
        },
    )


async def _enqueue_send(
    session: AsyncSession,
    log_id: UUID,
    values: Mapping[str, str],
    *,
    user_id: UUID | None,
    available_at: datetime | None,
    request_id: UUID | None = None,
    context: Mapping[str, str] | None = None,
) -> None:
    await enqueue(
        session,
        SEND_TOPIC,
        {
            "log_id": str(log_id),
            "variables": dict(values),
            "user_id": str(user_id) if user_id else None,
            "request_id": str(request_id) if request_id else None,
            **({"context": dict(context)} if context else {}),
        },
        available_at=available_at,
    )


async def queue_offer(
    session: AsyncSession,
    ctx: NotificationContext,
    *,
    recipient: Recipient,
    variables: Mapping[str, str],
    post_id: UUID,
    now: datetime,
) -> str:
    """One promotion to one follower. Returns the resulting status."""
    if recipient.user_id is None:
        return "suppressed"
    hashed = phone_hash(ctx, recipient.phone)
    values = dict(variables)
    base = ctx.settings.web_public_url.rstrip("/")
    values["stop_link"] = f"{base}/stop/{marketing_stop_token(ctx, hashed)}"
    agreed = await marketing.usable(session, user_id=recipient.user_id, phone_hash=hashed)
    status, reason, available_at = "queued", None, None
    if not ctx.settings.marketing_sends_enabled:
        status, reason = "suppressed", "sends_disabled"
    elif not agreed:
        status, reason = "suppressed", "no_marketing_consent"
    elif (
        await mrepo.promotions_since(
            session,
            user_id=recipient.user_id,
            template_key=marketing.OFFER_TEMPLATE,
            since=now - timedelta(days=1),
        )
        >= ctx.settings.marketing_daily_cap
    ):
        status, reason = "suppressed", "frequency_cap"
    else:
        own = await marketing.own_quiet_hours(session, recipient.user_id)
        allowed = marketing.next_allowed(now, night_allowed=any(agreed.values()), own=own)
        if allowed > now:
            status, available_at = "held", allowed
    log_id = await _add_log(
        session,
        user_id=recipient.user_id,
        hashed=hashed,
        template_key=marketing.OFFER_TEMPLATE,
        lang=recipient.lang,
        status=status,
        reason=reason,
        values=values,
        dedupe_key=f"offer:{post_id}:{recipient.user_id}",
        now=now,
    )
    if log_id is None:
        return "duplicate"
    if status != "suppressed":
        await _enqueue_send(
            session,
            log_id,
            values,
            user_id=recipient.user_id,
            available_at=available_at,
            context={"post_id": str(post_id)},
        )
    return status


def _channel_order(row: NotificationPreference | None) -> list[str]:
    if row is None:
        return list(CHANNELS)
    return list(row.channel_order) + [c for c in CHANNELS if c not in row.channel_order]


async def stop_phone(
    session: AsyncSession,
    ctx: NotificationContext,
    *,
    phone: str,
    channels: list[str],
    source: str,
    now: datetime,
) -> None:
    await repo.revoke_opt_ins(
        session, phone_hash=phone_hash(ctx, phone), channels=channels, source=source, now=now
    )


async def preferences(
    session: AsyncSession, ctx: NotificationContext, *, user_id: UUID, phone: str | None
) -> Preferences:
    row = await repo.preference(session, user_id)
    opted = await repo.active_channels(session, phone_hash(ctx, phone)) if phone else []
    if row is None:
        return Preferences(
            list(CHANNELS), DEFAULTS.quiet_start_min, DEFAULTS.quiet_end_min, [], opted
        )
    return Preferences(
        list(row.channel_order),
        row.quiet_start_min,
        row.quiet_end_min,
        list(row.topics_off),
        opted,
    )


async def update_preferences(
    session: AsyncSession,
    ctx: NotificationContext,
    *,
    user_id: UUID,
    phone: str | None,
    opted_in: list[str],
    channel_order: list[str],
    quiet_start_min: int,
    quiet_end_min: int,
    topics_off: list[str],
    now: datetime,
) -> Preferences:
    unknown = set(topics_off) - set(TOPICS)
    if unknown or len(set(channel_order)) != len(channel_order):
        raise AppError("validation.failed", status=422, title="Unknown topic or repeated channel")
    row = await repo.preference(session, user_id)
    if row is None:
        row = NotificationPreference(user_id=user_id)
        session.add(row)
    row.channel_order = channel_order
    row.quiet_start_min = quiet_start_min
    row.quiet_end_min = quiet_end_min
    row.topics_off = sorted(set(topics_off))
    if phone:
        await opt_in(session, ctx, phone=phone, channels=opted_in, source="settings", now=now)
        removed = [c for c in CHANNELS if c not in opted_in]
        if removed:
            await stop_phone(
                session, ctx, phone=phone, channels=removed, source="settings", now=now
            )
    elif opted_in:
        raise AppError("notifications.no_phone", status=409, title="No verified phone")
    await session.flush()
    return await preferences(session, ctx, user_id=user_id, phone=phone)


async def queue(
    session: AsyncSession,
    ctx: NotificationContext,
    *,
    recipient: Recipient,
    template_key: str,
    variables: Mapping[str, str],
    dedupe_key: str,
    request_id: UUID | None,
    now: datetime,
    subject: str | None = None,
    context: Mapping[str, str] | None = None,
) -> str:
    """Decide what happens to one message and record it. Returns the resulting status."""
    template = TEMPLATES[template_key]
    if template.category == "marketing":  # would skip marketing consent and the legal hours
        raise ValueError("offers go through queue_offer")
    hashed = phone_hash(ctx, recipient.phone)
    values = dict(variables)
    if "stop_link" in template.params:
        base = ctx.settings.web_public_url.rstrip("/")
        values["stop_link"] = f"{base}/stop/{stop_token(ctx, hashed)}"
    prefs = (
        await preferences(session, ctx, user_id=recipient.user_id, phone=recipient.phone)
        if recipient.user_id
        else None
    )
    status, reason, available_at = "queued", None, None
    if not await repo.active_channels(session, hashed):
        status, reason = "suppressed", "no_opt_in"
    elif prefs and template.topic in prefs.topics_off:
        status, reason = "suppressed", "topic_off"
    else:
        start = prefs.quiet_start_min if prefs else DEFAULTS.quiet_start_min
        end = prefs.quiet_end_min if prefs else DEFAULTS.quiet_end_min
        if is_quiet(now, start, end):
            status, available_at = "held", quiet_ends_at(now, end)

    log_id = await _add_log(
        session,
        user_id=recipient.user_id,
        hashed=hashed,
        template_key=template_key,
        lang=recipient.lang,
        status=status,
        reason=reason,
        values=values,
        dedupe_key=dedupe_key,
        now=now,
        subject=subject,
    )
    if log_id is None:
        return "duplicate"
    if status != "suppressed":
        await _enqueue_send(
            session,
            log_id,
            values,
            user_id=recipient.user_id,
            available_at=available_at,
            request_id=request_id,
            context=context,
        )
    return status


async def deliver(
    session: AsyncSession,
    ctx: NotificationContext,
    *,
    log_id: UUID,
    phone: str | None,
    variables: Mapping[str, str],
    now: datetime,
    text: str | None = None,
) -> datetime | None:
    """Send one queued message. Safe to call twice. `text` replaces the template on WhatsApp
    when the recipient's 24-hour window is open. Returns a later time when an offer may not
    leave yet; the caller queues it again for then."""
    entry = await repo.log_for_update(session, log_id)
    if entry is None or entry.status not in ("queued", "held"):
        return None
    if phone is None or not hmac.compare_digest(phone_hash(ctx, phone), entry.phone_hash):
        # A changed number has not agreed to anything recorded for the old one.
        entry.status, entry.reason = "suppressed", "no_phone"
        return None
    row = await repo.preference(session, entry.user_id) if entry.user_id else None
    order = _channel_order(row)
    if entry.template_key == marketing.STOPPED_TEMPLATE:
        usable = order
    elif entry.template_key == marketing.OFFER_TEMPLATE:
        if not ctx.settings.marketing_sends_enabled or entry.user_id is None:
            entry.status, entry.reason = "suppressed", "sends_disabled"
            return None
        agreed = await marketing.usable(session, user_id=entry.user_id, phone_hash=entry.phone_hash)
        if not agreed:  # stopped while the message was held
            entry.status, entry.reason = "suppressed", "no_marketing_consent"
            return None
        when = {
            channel: marketing.next_allowed(now, night_allowed=night, own=row)
            for channel, night in agreed.items()
        }
        usable = [c for c in order if when.get(c) == now]
        if not usable:
            entry.status = "held"
            return min(when.values())
    else:
        opted = await repo.active_channels(session, entry.phone_hash)
        usable = [c for c in order if c in opted]
        if not usable:  # stopped while the message was held
            entry.status, entry.reason = "suppressed", "no_opt_in"
            return None
    message = ChannelMessage(phone, entry.template_key, variables, entry.lang)
    error = "no_adapter"
    for channel in usable:
        name = channel
        if not ctx.channels.has(name):
            if not (ctx.settings.is_dev and ctx.channels.has("console")):
                continue
            name = "console"
        outgoing = message
        if text and channel == "whatsapp" and await window_open(session, entry.phone_hash, now):
            outgoing = replace(message, text=text)
        result = await ctx.channels.get(name).send(outgoing)
        if result.accepted:
            entry.status, entry.channel = "sent", channel
            entry.provider_ref, entry.sent_at, entry.reason = result.provider_ref, now, None
            return None
        error = result.error_code or "rejected"
        log.warning("notification_channel_failed", channel=channel, error_code=error)
    raise DeliveryFailed(error)


async def suppress(session: AsyncSession, *, log_id: UUID, reason: str) -> None:
    """A held message that stopped being worth sending."""
    entry = await repo.log_for_update(session, log_id)
    if entry is not None and entry.status in ("queued", "held"):
        entry.status, entry.reason = "suppressed", reason


async def record_inbound(
    session: AsyncSession, ctx: NotificationContext, *, phone: str, now: datetime
) -> None:
    await repo.open_window(session, phone_hash=phone_hash(ctx, phone), now=now)


async def window_open(session: AsyncSession, hashed: bytes, now: datetime) -> bool:
    last = await repo.last_inbound(session, hashed)
    return last is not None and now - last < SERVICE_WINDOW


async def reply_subject(
    session: AsyncSession, ctx: NotificationContext, *, provider_ref: str, phone: str
) -> str | None:
    """What a quoted reply is about: only for the phone the original message went to."""
    return await repo.subject_of_ref(
        session, provider_ref=provider_ref, phone_hash=phone_hash(ctx, phone)
    )


async def recent_subjects(
    session: AsyncSession, ctx: NotificationContext, *, phone: str, now: datetime
) -> list[str]:
    return await repo.recent_subjects(
        session, phone_hash=phone_hash(ctx, phone), since=now - REPLY_MEMORY
    )


async def give_up(session: AsyncSession, *, log_id: UUID) -> None:
    entry = await repo.log_for_update(session, log_id)
    if entry is not None and entry.status in ("queued", "held"):
        entry.status, entry.reason = "failed", "retries_exhausted"


async def requeue(session: AsyncSession, *, log_id: UUID) -> None:
    """For replaying a dead letter: make a failed message sendable again."""
    entry = await repo.log_for_update(session, log_id)
    if entry is not None and entry.status == "failed" and entry.reason == "retries_exhausted":
        entry.status, entry.reason = "queued", None


async def record_delivery_status(session: AsyncSession, *, provider_ref: str, status: str) -> None:
    if status not in STATUS_RANK:
        return
    for entry in await repo.logs_by_ref(session, provider_ref):
        if STATUS_RANK[status] > STATUS_RANK.get(entry.status, 0):
            entry.status = status


async def delivery_stats(
    session: AsyncSession, *, since: datetime
) -> list[tuple[str | None, str, int]]:
    return await repo.stats(session, since=since)


async def notify_in_app(
    session: AsyncSession,
    *,
    user_id: UUID,
    kind: str,
    params: dict[str, object],
    dedupe_key: str,
    push: bool = True,
    push_after: datetime | None = None,
) -> None:
    """Requires the RLS system context. A new in-app notification also nudges the person's
    phones (topic `push.send`): only ids travel in the event, never names or amounts."""
    created = await repo.add_in_app(
        session, user_id=user_id, kind=kind, params=params, dedupe=dedupe_key
    )
    if created and push:
        ids = {k: v for k, v in params.items() if k.endswith("_id") and isinstance(v, str)}
        await enqueue(
            session,
            PUSH_TOPIC,
            {"user_id": str(user_id), "kind": kind, "ids": ids, "dedupe": dedupe_key},
            available_at=push_after,
        )


@dataclass(frozen=True)
class PushRules:
    topics_off: list[str]
    quiet_start_min: int
    quiet_end_min: int


async def push_rules(session: AsyncSession, *, user_id: UUID) -> PushRules:
    """The person's own switches, for the push handler (it never sees a phone number)."""
    row = await repo.preference(session, user_id)
    if row is None:
        return PushRules([], DEFAULTS.quiet_start_min, DEFAULTS.quiet_end_min)
    return PushRules(list(row.topics_off), row.quiet_start_min, row.quiet_end_min)


def is_quiet_now(rules: PushRules, now: datetime) -> datetime | None:
    """When the quiet hours end, if `now` falls inside them."""
    if is_quiet(now, rules.quiet_start_min, rules.quiet_end_min):
        return quiet_ends_at(now, rules.quiet_end_min)
    return None


async def inbox(
    session: AsyncSession, *, user_id: UUID, before: UUID | None, limit: int
) -> tuple[list[InAppNotification], int]:
    items = await repo.in_app_page(session, user_id=user_id, before=before, limit=limit)
    return items, await repo.unread_count(session, user_id)


async def mark_read(
    session: AsyncSession, *, user_id: UUID, notification_id: UUID | None, now: datetime
) -> None:
    await repo.mark_read(session, user_id=user_id, notification_id=notification_id, now=now)


__all__ = [
    "PUSH_TOPIC",
    "SEND_TOPIC",
    "DeliveryFailed",
    "MarketingConsent",
    "NotificationContext",
    "Preferences",
    "PushRules",
    "Recipient",
    "consenting_followers",
    "deliver",
    "delivery_stats",
    "give_up",
    "has_offer_consent",
    "inbox",
    "is_quiet_now",
    "mark_read",
    "marketing",
    "marketing_stop_token",
    "notify_in_app",
    "offer_consents",
    "opt_in",
    "phone_hash",
    "preferences",
    "push_rules",
    "queue",
    "queue_offer",
    "recent_subjects",
    "record_delivery_status",
    "record_inbound",
    "reply_subject",
    "requeue",
    "stop_by_token",
    "stop_offers",
    "stop_phone",
    "stop_token",
    "suppress",
    "update_preferences",
    "window_open",
]
