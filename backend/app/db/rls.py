"""Row-level-security context helpers (ADR-0003).

Policies read `current_setting('app.business_id', true)` / `app.user_id`. The values are set with
`set_config(..., is_local := true)` so they vanish at transaction end and cannot leak across
pooled connections.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, PendingRollbackError
from sqlalchemy.ext.asyncio import AsyncSession


async def set_rls_context(
    session: AsyncSession,
    *,
    user_id: UUID | None = None,
    business_id: UUID | None = None,
    platform_roles: frozenset[str] | None = None,
) -> None:
    """`platform_roles` is only ever passed by `require_permission` / `require_agent_access`, i.e.
    from roles taken out of a verified token. When omitted the transaction keeps any roles it
    already had (switching business inside an admin request must not drop them)."""
    await session.execute(
        text("SELECT set_config('app.user_id', :u, true), set_config('app.business_id', :b, true)"),
        {"u": str(user_id) if user_id else "", "b": str(business_id) if business_id else ""},
    )
    if platform_roles is not None:
        await session.execute(
            text("SELECT set_config('app.platform_roles', :r, true)"),
            {"r": ",".join(sorted(platform_roles))},
        )


async def set_customer_ref(session: AsyncSession, customer_ref: str) -> None:
    """RLS key for the customer side of requests: `u:<user id>` or `g:<phone HMAC>`."""
    await session.execute(
        text("SELECT set_config('app.customer_ref', :c, true)"), {"c": customer_ref}
    )


@asynccontextmanager
async def system_context(session: AsyncSession) -> AsyncIterator[None]:
    """Trusted server work (background handlers, merge after a verified OTP). Restores the
    previous platform roles on exit, so a request never keeps the elevated setting. No access
    token can carry 'system'."""
    previous = (
        await session.execute(text("SELECT current_setting('app.platform_roles', true)"))
    ).scalar()
    await session.execute(text("SELECT set_config('app.platform_roles', 'system', true)"))
    try:
        yield
        # Pending ORM changes must reach the database while the role is still set.
        await session.flush()
    finally:
        with suppress(DBAPIError, PendingRollbackError):
            await session.execute(
                text("SELECT set_config('app.platform_roles', :r, true)"), {"r": previous or ""}
            )
