from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.billing.models import Plan, PlanCapability


async def plan_by_code(session: AsyncSession, code: str) -> Plan | None:
    return (await session.execute(select(Plan).where(Plan.code == code))).scalar_one_or_none()


async def capabilities(session: AsyncSession, plan_id: UUID) -> dict[str, object]:
    rows = await session.execute(
        select(PlanCapability.capability, PlanCapability.value).where(
            PlanCapability.plan_id == plan_id
        )
    )
    return {cap: value for cap, value in rows.all()}
