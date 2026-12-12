"""Row-level-security context helpers (ADR-0003).

Policies read `current_setting('app.business_id', true)` / `app.user_id`. The values are set with
`set_config(..., is_local := true)` so they vanish at transaction end and cannot leak across
pooled connections.
"""

from uuid import UUID

from sqlalchemy import text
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
