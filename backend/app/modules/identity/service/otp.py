"""Phone-OTP request/verify (S1-02). Rules from security-and-privacy §3:
6-digit code, 5 attempts, 5-minute expiry, generic responses (no account enumeration),
throttles per phone / per IP / daily budget per channel (SMS-pumping defence)."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.channels import ChannelMessage
from app.core.errors import AppError, Forbidden, TooManyRequests
from app.core.phone import normalise_phone
from app.core.security import constant_time_equals, new_otp_code
from app.db.uuid7 import uuid7
from app.modules.audit import service as audit
from app.modules.identity.models import OtpChallenge, User
from app.modules.identity.repo import otp as otp_repo
from app.modules.identity.repo import users as users_repo
from app.modules.identity.service import consents as consent_service
from app.modules.identity.service.context import IdentityContext
from app.modules.identity.service.sessions import TokenPair, start_session

log = structlog.get_logger()

RESEND_COOLDOWN = timedelta(seconds=30)
SUPPORTED_LANGS = ("rw", "en", "fr", "sw")


def parse_phone(raw: str, ctx: IdentityContext) -> str:
    e164 = normalise_phone(raw, ctx.settings.default_country_code)
    if e164 is None:
        raise AppError(
            "validation.failed",
            status=422,
            title="Validation failed",
            extra={"errors": [{"field": "phone", "code": "phone.invalid"}]},
        )
    return e164


def _code_hash(ctx: IdentityContext, challenge_id: UUID, identifier: str, code: str) -> bytes:
    return ctx.hasher.digest("otp", str(challenge_id), identifier, code)


def _resolve_channel(ctx: IdentityContext, requested: str) -> str:
    return "console" if ctx.settings.otp_channel == "console" else requested


async def _enforce_throttles(
    session: AsyncSession,
    ctx: IdentityContext,
    *,
    identifier: str,
    ip_hash: str | None,
    channel: str,
    now: datetime,
) -> None:
    s = ctx.settings
    if ip_hash:
        window = timedelta(seconds=s.otp_ip_window_seconds)
        recent = await otp_repo.recent_created_at(
            session, ip_hash=ip_hash, since=now - window, limit=s.otp_ip_limit
        )
        if len(recent) >= s.otp_ip_limit:
            raise TooManyRequests(
                "otp.ip_limited", retry_after=((recent[-1] + window) - now).total_seconds()
            )

    window = timedelta(seconds=s.otp_phone_window_seconds)
    recent = await otp_repo.recent_created_at(
        session, identifier=identifier, since=now - window, limit=s.otp_phone_limit
    )
    if recent and now - recent[0] < RESEND_COOLDOWN:
        raise TooManyRequests(
            "otp.too_soon", retry_after=((recent[0] + RESEND_COOLDOWN) - now).total_seconds()
        )
    if len(recent) >= s.otp_phone_limit:
        raise TooManyRequests(
            "otp.phone_limited", retry_after=((recent[-1] + window) - now).total_seconds()
        )

    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    sent_today = await otp_repo.count_for_channel_since(session, channel=channel, since=midnight)
    if sent_today >= s.otp_daily_budget_per_channel:
        log.warning("otp_daily_budget_exhausted", channel=channel)
        raise TooManyRequests(
            "otp.budget_exhausted",
            retry_after=((midnight + timedelta(days=1)) - now).total_seconds(),
        )


async def request_otp(
    session: AsyncSession,
    ctx: IdentityContext,
    *,
    phone: str,
    requested_channel: str,
    purpose: str,
    ip_hash: str | None,
    lang: str,
    now: datetime,
) -> int:
    """Create + deliver a challenge. Returns its lifetime in seconds. The API answers 202 whether
    or not an account exists for the number."""
    identifier = parse_phone(phone, ctx)
    channel_name = _resolve_channel(ctx, requested_channel)
    await _enforce_throttles(
        session, ctx, identifier=identifier, ip_hash=ip_hash, channel=channel_name, now=now
    )

    code = (
        ctx.settings.otp_dev_fixed_code
        if ctx.settings.is_dev and ctx.settings.otp_dev_fixed_code
        else new_otp_code()
    )
    challenge_id = uuid7()
    await otp_repo.add_challenge(
        session,
        OtpChallenge(
            id=challenge_id,
            identifier=identifier,
            purpose=purpose,
            channel=channel_name,
            code_hash=_code_hash(ctx, challenge_id, identifier, code),
            max_attempts=ctx.settings.otp_max_attempts,
            expires_at=now + timedelta(seconds=ctx.settings.otp_ttl_seconds),
            ip_hash=ip_hash,
            created_at=now,
        ),
    )
    message = ChannelMessage(
        recipient=identifier,
        template_key="auth.otp",
        variables={"code": code, "ttl_minutes": str(ctx.settings.otp_ttl_seconds // 60)},
        lang=lang if lang in SUPPORTED_LANGS else "rw",
    )
    result = await ctx.channels.get(channel_name).send(message)
    if not result.accepted:
        for fallback in ("whatsapp", "sms"):
            if fallback == channel_name or not ctx.channels.has(fallback):
                continue
            log.warning("otp_channel_fallback", failed=channel_name, using=fallback)
            result = await ctx.channels.get(fallback).send(message)
            if result.accepted:
                break
    if not result.accepted:
        # Roll the challenge back (no throttle penalty for a provider outage) and tell the client.
        log.error("otp_delivery_failed", channel=channel_name, error_code=result.error_code)
        raise AppError("otp.delivery_failed", status=503, title="Could not send the code")
    return ctx.settings.otp_ttl_seconds


async def _check_code(
    session: AsyncSession,
    ctx: IdentityContext,
    *,
    identifier: str,
    code: str,
    purpose: str,
    now: datetime,
) -> OtpChallenge:
    challenge = await otp_repo.latest_open_challenge(
        session, identifier=identifier, purpose=purpose, lock=True
    )
    if (
        challenge is None
        or challenge.expires_at <= now
        or challenge.attempts >= challenge.max_attempts
    ):
        raise AppError("otp.expired", status=401, title="Code expired or not requested")

    matches = constant_time_equals(
        challenge.code_hash, _code_hash(ctx, challenge.id, identifier, code)
    )
    if not matches:
        challenge.attempts += 1
        remaining = max(challenge.max_attempts - challenge.attempts, 0)
        # persist=True: the failed attempt is committed even though we return an error.
        raise AppError(
            "otp.invalid",
            status=401,
            title="Incorrect code",
            persist=True,
            extra={"attempts_remaining": remaining},
        )
    return challenge


async def verify_phone(
    session: AsyncSession,
    ctx: IdentityContext,
    *,
    phone: str,
    code: str,
    purpose: str,
    now: datetime,
) -> str:
    """Prove ownership of a number WITHOUT creating an account (guest flow, S4-03)."""
    identifier = parse_phone(phone, ctx)
    challenge = await _check_code(
        session, ctx, identifier=identifier, code=code, purpose=purpose, now=now
    )
    challenge.consumed_at = now
    return identifier


@dataclass(frozen=True)
class LoginResult:
    user: User
    tokens: TokenPair
    is_new_user: bool


async def verify_otp(
    session: AsyncSession,
    ctx: IdentityContext,
    *,
    phone: str,
    code: str,
    device_label: str | None,
    client: str | None,
    ip_hash: str | None,
    lang: str,
    consents: list[consent_service.ConsentRequest],
    age_confirmed: bool,
    now: datetime,
) -> LoginResult:
    identifier = parse_phone(phone, ctx)
    challenge = await _check_code(
        session, ctx, identifier=identifier, code=code, purpose="login", now=now
    )

    existing = await users_repo.find_by_identifier(session, kind="phone", value=identifier)
    is_new = existing is None
    if is_new:
        missing = await consent_service.missing_required_for_registration(
            session, consents, now=now
        )
        if missing or not age_confirmed:
            # Not persisted: the correct code stays usable once the client collects consent.
            raise AppError(
                "consent.required",
                status=422,
                title="Consent required to create an account",
                extra={
                    "required": [{"purpose": n.purpose, "version": n.version} for n in missing],
                    "age_confirmation_required": not age_confirmed,
                },
            )
        user, _ = await users_repo.add_user(
            session,
            lang=lang if lang in SUPPORTED_LANGS else "rw",
            country_code=ctx.settings.default_country_code,
            kind="phone",
            value=identifier,
            verified_at=now,
        )
    else:
        assert existing is not None
        user, ident = existing
        if user.status != "active":
            raise Forbidden("auth.account_unavailable")
        if ident.verified_at is None:
            ident.verified_at = now

    challenge.consumed_at = now

    if consents:
        await consent_service.apply(
            session,
            user.id,
            consents,
            evidence={
                "client": (client or "")[:80],
                "lang": lang,
                "age_confirmed": age_confirmed,
                "via": "otp_verify",
            },
            now=now,
            ip_hash=ip_hash,
        )

    tokens = await start_session(
        session, ctx, user, device_label=device_label, client=client, ip_hash=ip_hash, now=now
    )
    await audit.record(
        session,
        action="auth.register" if is_new else "auth.login",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        ip_hash=ip_hash,
        meta={"channel": challenge.channel, "session": str(tokens.session_id)},
    )
    return LoginResult(user=user, tokens=tokens, is_new_user=is_new)
