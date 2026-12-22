"""Second factor for platform staff (S11-02, ADR-0029): TOTP, single-use recovery codes, step-up.

Flow: sign in with the phone code as always → the session has no MFA stamp → staff routes answer
`403 mfa.enrolment_required` (no factor yet) or `403 mfa.step_up_required` (factor exists) →
the client posts the 6-digit code (or a recovery code) → the device's session family is stamped and
staff routes open for `mfa_window_seconds`. The stamp rides along every refresh, so a person is
asked once per window per device, not once per token.

Safety properties: the secret is envelope-encrypted; a code is accepted once (`last_used_step`);
five wrong codes in a row lock the factor for five minutes (the failure is committed even though
the request errors); a lost phone is recovered with a backup code or by another admin
(`admin_reset`), never by SMS alone.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import totp
from app.core.errors import AppError, Conflict, Forbidden, NotFound, Unauthorized
from app.db.rls import system_context
from app.modules.audit import service as audit
from app.modules.identity.models import MfaFactor
from app.modules.identity.repo import mfa as repo
from app.modules.identity.repo import users as users_repo
from app.modules.identity.service.context import IdentityContext

PLATFORM_ROLES = frozenset({"admin", "moderator", "agent"})
_SECRET_CONTEXT = "mfa_factors.secret:"  # noqa: S105 (AAD label, not a secret)


@dataclass(frozen=True)
class MfaStatus:
    enrolled: bool
    required: bool
    verified: bool
    recovery_codes_left: int
    locked_until: datetime | None


@dataclass(frozen=True)
class Enrolment:
    secret: str
    otpauth_uri: str


def _cipher(ctx: IdentityContext):  # type: ignore[no-untyped-def]
    if ctx.cipher is None:  # pragma: no cover - wired in create_app
        raise RuntimeError("field cipher missing from the identity context")
    return ctx.cipher


def is_staff(roles: frozenset[str]) -> bool:
    return bool(roles & PLATFORM_ROLES)


def is_fresh(ctx: IdentityContext, mfa_at: datetime | None, now: datetime) -> bool:
    return mfa_at is not None and now - mfa_at <= timedelta(seconds=ctx.settings.mfa_window_seconds)


async def status(
    session: AsyncSession,
    ctx: IdentityContext,
    *,
    user_id: UUID,
    roles: frozenset[str],
    mfa_at: datetime | None,
    now: datetime,
) -> MfaStatus:
    factor = await repo.factor_of(session, user_id)
    enrolled = factor is not None and factor.confirmed_at is not None
    return MfaStatus(
        enrolled=enrolled,
        required=ctx.settings.mfa_required_for_staff and is_staff(roles),
        verified=is_fresh(ctx, mfa_at, now),
        recovery_codes_left=await repo.recovery_codes_left(session, user_id) if enrolled else 0,
        locked_until=factor.locked_until
        if factor and factor.locked_until and factor.locked_until > now
        else None,
    )


async def require_step_up(
    session: AsyncSession,
    ctx: IdentityContext,
    *,
    user_id: UUID,
    roles: frozenset[str],
    mfa_at: datetime | None,
    now: datetime,
) -> None:
    """Gate for staff routes. Passes for non-staff, when enforcement is off, or when verified."""
    if not (ctx.settings.mfa_required_for_staff and is_staff(roles)):
        return
    if is_fresh(ctx, mfa_at, now):
        return
    factor = await repo.factor_of(session, user_id)
    if factor is not None and factor.confirmed_at is not None:
        raise Forbidden("mfa.step_up_required")
    raise Forbidden("mfa.enrolment_required")


async def require_recent_if_enrolled(
    session: AsyncSession,
    ctx: IdentityContext,
    *,
    user_id: UUID,
    mfa_at: datetime | None,
    now: datetime,
) -> None:
    """Sensitive self-service actions (data export, account deletion): anyone who has turned
    a second factor on is asked for it again, so a stolen unlocked phone cannot take their data."""
    factor = await repo.factor_of(session, user_id)
    if factor is not None and factor.confirmed_at is not None and not is_fresh(ctx, mfa_at, now):
        raise Forbidden("mfa.step_up_required")


async def begin_enrolment(
    session: AsyncSession,
    ctx: IdentityContext,
    *,
    user_id: UUID,
    account_label: str,
    ip_hash: str | None,
    now: datetime,
) -> Enrolment:
    factor = await repo.factor_of(session, user_id, lock=True)
    if factor is not None and factor.confirmed_at is not None:
        raise Conflict("mfa.already_enrolled")
    secret = totp.new_secret()
    blob = _cipher(ctx).encrypt(secret, context=_SECRET_CONTEXT + str(user_id))
    if factor is None:
        await repo.add_factor(
            session,
            MfaFactor(user_id=user_id, kind="totp", secret_enc=blob, key_id=_cipher(ctx).key_id),
        )
    else:  # an abandoned enrolment: start over with a fresh secret
        factor.secret_enc, factor.key_id = blob, _cipher(ctx).key_id
        factor.failed_attempts, factor.locked_until, factor.last_used_step = 0, None, -1
    await audit.record(
        session,
        action="mfa.enrolment_started",
        entity_type="user",
        entity_id=user_id,
        actor_user_id=user_id,
        ip_hash=ip_hash,
    )
    return Enrolment(secret=secret, otpauth_uri=totp.otpauth_uri(secret, account=account_label))


def _recovery_hash(ctx: IdentityContext, user_id: UUID, code: str) -> bytes:
    return ctx.hasher.digest("mfa-recovery", str(user_id), totp.normalise_recovery_code(code))


async def _fresh_recovery_codes(
    session: AsyncSession, ctx: IdentityContext, user_id: UUID
) -> list[str]:
    codes = [totp.new_recovery_code() for _ in range(ctx.settings.mfa_recovery_codes)]
    await repo.replace_recovery_codes(
        session, user_id, [_recovery_hash(ctx, user_id, c) for c in codes]
    )
    return codes


def _secret_of(ctx: IdentityContext, factor: MfaFactor) -> str:
    secret: str = _cipher(ctx).decrypt(
        factor.secret_enc, key_id=factor.key_id, context=_SECRET_CONTEXT + str(factor.user_id)
    )
    return secret


async def _check_code(ctx: IdentityContext, factor: MfaFactor, code: str, *, now: datetime) -> bool:
    """Counts the failure on the factor row; the caller raises with persist=True."""
    if factor.locked_until and factor.locked_until > now:
        raise AppError(
            "mfa.locked",
            status=429,
            title="Too many wrong codes",
            headers={"Retry-After": str(int((factor.locked_until - now).total_seconds()) + 1)},
            persist=True,
        )
    step = totp.verify(
        _secret_of(ctx, factor),
        code,
        now=now.timestamp(),
        after_step=factor.last_used_step,
    )
    if step is None:
        factor.failed_attempts += 1
        if factor.failed_attempts >= ctx.settings.mfa_max_failures:
            factor.failed_attempts = 0
            factor.locked_until = now + timedelta(seconds=ctx.settings.mfa_lock_seconds)
        return False
    factor.last_used_step = step
    factor.failed_attempts = 0
    factor.locked_until = None
    return True


async def confirm_enrolment(
    session: AsyncSession,
    ctx: IdentityContext,
    *,
    user_id: UUID,
    family_id: UUID,
    code: str,
    ip_hash: str | None,
    now: datetime,
) -> list[str]:
    factor = await repo.factor_of(session, user_id, lock=True)
    if factor is None:
        raise NotFound("mfa.not_started")
    if factor.confirmed_at is not None:
        raise Conflict("mfa.already_enrolled")
    if not await _check_code(ctx, factor, code, now=now):
        await audit.record(
            session,
            action="mfa.enrolment_failed",
            entity_type="user",
            entity_id=user_id,
            actor_user_id=user_id,
            ip_hash=ip_hash,
        )
        raise Unauthorized("mfa.code_invalid", persist=True)
    factor.confirmed_at = now
    codes = await _fresh_recovery_codes(session, ctx, user_id)
    await repo.stamp_family(session, user_id=user_id, family_id=family_id, now=now)
    await audit.record(
        session,
        action="mfa.enrolled",
        entity_type="user",
        entity_id=user_id,
        actor_user_id=user_id,
        ip_hash=ip_hash,
    )
    return codes


async def verify(
    session: AsyncSession,
    ctx: IdentityContext,
    *,
    user_id: UUID,
    family_id: UUID,
    code: str | None,
    recovery_code: str | None,
    ip_hash: str | None,
    now: datetime,
) -> int | None:
    """Step-up. Returns the number of recovery codes left when one was used, else None."""
    factor = await repo.factor_of(session, user_id, lock=True)
    if factor is None or factor.confirmed_at is None:
        raise Conflict("mfa.not_enrolled")
    left: int | None = None
    if recovery_code:
        if factor.locked_until and factor.locked_until > now:
            raise AppError("mfa.locked", status=429, persist=True)
        ok = await repo.use_recovery_code(
            session, user_id, _recovery_hash(ctx, user_id, recovery_code), now=now
        )
        if not ok:
            factor.failed_attempts += 1
            if factor.failed_attempts >= ctx.settings.mfa_max_failures:
                factor.failed_attempts = 0
                factor.locked_until = now + timedelta(seconds=ctx.settings.mfa_lock_seconds)
            await audit.record(
                session,
                action="mfa.failed",
                entity_type="user",
                entity_id=user_id,
                actor_user_id=user_id,
                ip_hash=ip_hash,
                meta={"method": "recovery"},
            )
            raise Unauthorized("mfa.code_invalid", persist=True)
        factor.failed_attempts, factor.locked_until = 0, None
        left = await repo.recovery_codes_left(session, user_id)
        await audit.record(
            session,
            action="mfa.recovery_used",
            entity_type="user",
            entity_id=user_id,
            actor_user_id=user_id,
            ip_hash=ip_hash,
            meta={"left": left},
        )
    else:
        if not code or not await _check_code(ctx, factor, code, now=now):
            await audit.record(
                session,
                action="mfa.failed",
                entity_type="user",
                entity_id=user_id,
                actor_user_id=user_id,
                ip_hash=ip_hash,
                meta={"method": "totp"},
            )
            raise Unauthorized("mfa.code_invalid", persist=True)
        await audit.record(
            session,
            action="mfa.verified",
            entity_type="user",
            entity_id=user_id,
            actor_user_id=user_id,
            ip_hash=ip_hash,
        )
    await repo.stamp_family(session, user_id=user_id, family_id=family_id, now=now)
    return left


async def regenerate_recovery_codes(
    session: AsyncSession,
    ctx: IdentityContext,
    *,
    user_id: UUID,
    code: str,
    ip_hash: str | None,
    now: datetime,
) -> list[str]:
    factor = await repo.factor_of(session, user_id, lock=True)
    if factor is None or factor.confirmed_at is None:
        raise Conflict("mfa.not_enrolled")
    if not await _check_code(ctx, factor, code, now=now):
        raise Unauthorized("mfa.code_invalid", persist=True)
    codes = await _fresh_recovery_codes(session, ctx, user_id)
    await audit.record(
        session,
        action="mfa.recovery_regenerated",
        entity_type="user",
        entity_id=user_id,
        actor_user_id=user_id,
        ip_hash=ip_hash,
    )
    return codes


async def disable(
    session: AsyncSession,
    ctx: IdentityContext,
    *,
    user_id: UUID,
    roles: frozenset[str],
    code: str,
    ip_hash: str | None,
    now: datetime,
) -> None:
    """People who are not platform staff may turn the factor off again (with a current code).
    Staff may not: their second factor is a condition of the role."""
    if is_staff(roles) and ctx.settings.mfa_required_for_staff:
        raise Forbidden("mfa.required_for_role")
    factor = await repo.factor_of(session, user_id, lock=True)
    if factor is None or factor.confirmed_at is None:
        raise Conflict("mfa.not_enrolled")
    if not await _check_code(ctx, factor, code, now=now):
        raise Unauthorized("mfa.code_invalid", persist=True)
    await repo.delete_factor(session, user_id)
    await repo.clear_stamps(session, user_id)
    await audit.record(
        session,
        action="mfa.disabled",
        entity_type="user",
        entity_id=user_id,
        actor_user_id=user_id,
        ip_hash=ip_hash,
    )


async def admin_reset(
    session: AsyncSession,
    *,
    target_user_id: UUID,
    admin_id: UUID,
    reason: str,
    ip_hash: str | None,
) -> None:
    """Lost phone and no recovery codes: an admin (who has just passed MFA themselves) clears the
    factor. The person must enrol again at next sign-in; every device loses its stamp now."""
    if target_user_id == admin_id:
        raise Forbidden("mfa.cannot_reset_self")
    if await users_repo.get_user(session, target_user_id) is None:
        raise NotFound("user.not_found")
    # The rows belong to the colleague (row-level security), so the admin acts as the system.
    async with system_context(session):
        await repo.delete_factor(session, target_user_id)
    await repo.clear_stamps(session, target_user_id)
    await audit.record(
        session,
        action="mfa.admin_reset",
        entity_type="user",
        entity_id=target_user_id,
        actor_user_id=admin_id,
        actor_type="admin",
        ip_hash=ip_hash,
        meta={"reason": reason[:200]},
    )
