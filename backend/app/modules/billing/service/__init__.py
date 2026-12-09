"""Entitlements (ADR-0013): checks use capability KEYS, never plan names.

await entitlements.limit(session, plan_id=…, capability="staff.members_max")  -> int | None
await entitlements.can(session, plan_id=…, capability="search.priority_boost") -> bool
await entitlements.require_below(session, plan_id=…, capability=…, current=n)   # raises 403
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.billing import repo

DEFAULT_PLAN_CODE = "pilot"


async def default_plan_id(session: AsyncSession) -> UUID:
    plan = await repo.plan_by_code(session, DEFAULT_PLAN_CODE)
    if plan is None:  # a deployment/seed error, not a user error
        raise RuntimeError("default plan 'free' is missing")
    return plan.id


async def plan_code(session: AsyncSession, *, plan_id: UUID) -> str:
    from app.modules.billing.models import Plan

    plan = await session.get(Plan, plan_id)
    return plan.code if plan else "unknown"


async def capabilities(session: AsyncSession, *, plan_id: UUID) -> dict[str, object]:
    return await repo.capabilities(session, plan_id)


async def limit(session: AsyncSession, *, plan_id: UUID, capability: str) -> int | None:
    """Numeric ceiling for `capability`; None means unlimited (also when the key is absent)."""
    value = (await repo.capabilities(session, plan_id)).get(capability)
    return value if isinstance(value, int) and not isinstance(value, bool) else None


async def can(session: AsyncSession, *, plan_id: UUID, capability: str) -> bool:
    value = (await repo.capabilities(session, plan_id)).get(capability)
    return bool(value) if value is not None else False


async def require_below(
    session: AsyncSession, *, plan_id: UUID, capability: str, current: int
) -> None:
    """Raise `entitlement.limit_reached` when adding one more would exceed the limit."""
    ceiling = await limit(session, plan_id=plan_id, capability=capability)
    if ceiling is not None and current >= ceiling:
        raise AppError(
            "entitlement.limit_reached",
            status=403,
            title="Plan limit reached",
            extra={"capability": capability, "limit": ceiling},
        )
