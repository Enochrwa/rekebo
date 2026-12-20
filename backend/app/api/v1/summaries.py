"""Weekly shop value summary and attribution view (S8-04). Owners and managers only: it holds
the shop's takings."""

from datetime import date, timedelta
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.deps import BusinessPrincipal, StaffPrincipal, require_membership, require_permission
from app.core.clock import utcnow
from app.db.session import DbSession
from app.modules.catalog import service as catalog
from app.modules.summaries import service
from app.modules.summaries.schemas import (
    AttributedJobOut,
    AttributionOut,
    GateOut,
    HistoryOut,
    MetricsOut,
    WeekOut,
)

router = APIRouter(tags=["summaries"])
Managers = Annotated[BusinessPrincipal, Depends(require_membership("owner", "manager"))]
LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$")]


def _week(
    week_start: date,
    metrics: dict[str, Any],
    *,
    finished: bool,
    row_id: UUID | None,
    notified: bool,
) -> WeekOut:
    return WeekOut(
        id=row_id,
        week_start=week_start,
        week_end=week_start + timedelta(days=6),
        finished=finished,
        metrics=MetricsOut(**metrics),
        notified=notified,
    )


@router.get("/businesses/{business_id}/summaries", response_model=HistoryOut)
async def summaries(
    business_id: UUID,
    p: Managers,
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=26)] = 8,
) -> HistoryOut:
    live = await service.live_week(session, p.business_id, utcnow())
    rows = await service.history(session, p.business_id, limit)
    return HistoryOut(
        current=_week(
            live["week_start"], live["metrics"], finished=False, row_id=None, notified=False
        ),
        weeks=[
            _week(
                r.week_start,
                {**{"open_disputes": 0}, **r.metrics},
                finished=True,
                row_id=r.id,
                notified=r.notified_at is not None,
            )
            for r in rows
        ],
    )


@router.get("/businesses/{business_id}/attribution", response_model=AttributionOut)
async def attribution(
    business_id: UUID,
    p: Managers,
    session: DbSession,
    lang: LangQ = "rw",
    since: date | None = None,
    until: date | None = None,
) -> AttributionOut:
    today = utcnow().date()
    end = until or today + timedelta(days=1)
    start = since or end - timedelta(days=30)
    data = await service.attribution(session, p.business_id, since=start, until=end)
    categories = {
        c.id: catalog.category_name(c, lang)
        for c in await catalog.get_categories(session, list({r.category_id for r in data["jobs"]}))
    }
    return AttributionOut(
        since=start,
        until=end,
        platform_jobs=data["platform_jobs"],
        shop_owned_jobs=data["shop_owned_jobs"],
        platform_value_rwf=data["platform_value_rwf"],
        shop_owned_value_rwf=data["shop_owned_value_rwf"],
        jobs=[
            AttributedJobOut(
                ticket_id=r.id,
                ticket_code=r.public_code,
                approved_at=r.approved_at,
                status=r.status,
                total_amount=int(r.total_amount),
                item=categories.get(r.category_id, ""),
                attribution=r.attribution,
                basis=r.attribution_basis,
            )
            for r in data["jobs"]
        ],
    )


Staff = Annotated[StaffPrincipal, Depends(require_permission("business.moderate"))]


@router.get("/admin/metrics/gate", response_model=GateOut)
async def gate(_: Staff, session: DbSession) -> GateOut:
    return GateOut(**await service.gate(session, now=utcnow()))
