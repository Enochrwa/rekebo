"""City operations (Sprint 23, ADR-0043): counts per district, never a person.

Read-only except `set_plan`, so the reads can run on a replica. Callers set the context that
lets staff policies see across shops."""

from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.modules.cityops.models import CityPlan
from app.modules.cityops.service import pure

# Every area mapped to its district.
TREE = """
WITH RECURSIVE tree(id, district_id) AS (
  SELECT id, id FROM admin_areas WHERE level = 'district'
  UNION ALL SELECT a.id, t.district_id FROM admin_areas a JOIN tree t ON a.parent_id = t.id)
"""

SHOPS = (
    TREE
    + """
SELECT t.district_id,
  count(*) FILTER (WHERE b.status = 'active') AS active,
  count(*) FILTER (WHERE b.status = 'active'
    AND b.verification_tier IN ('verified','trusted')) AS verified,
  count(*) FILTER (WHERE b.status = 'active' AND (
    EXISTS (SELECT 1 FROM quotes q WHERE q.business_id = b.id AND q.sent_at >= :since)
    OR EXISTS (SELECT 1 FROM tickets k WHERE k.business_id = b.id AND k.created_at >= :since))
  ) AS working
FROM businesses b JOIN tree t ON t.id = b.admin_area_id GROUP BY t.district_id
"""
)

REQUESTS = """
WITH r AS (
  SELECT q0.id, q0.district_id, q0.created_at,
    (SELECT min(q.sent_at) FROM quotes q WHERE q.request_id = q0.id) AS first_quote
  FROM requests q0 WHERE q0.created_at >= :since AND q0.created_at < :now)
SELECT district_id, count(*) AS requests, count(first_quote) AS quoted,
  percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM first_quote - created_at) / 60)
    FILTER (WHERE first_quote IS NOT NULL) AS median_minutes
FROM r GROUP BY district_id
"""

JOBS = (
    TREE
    + """
SELECT t.district_id, count(*) AS completed FROM tickets k
JOIN businesses b ON b.id = k.business_id JOIN tree t ON t.id = b.admin_area_id
WHERE k.collected_at >= :since GROUP BY t.district_id
"""
)

DISPUTES = (
    TREE
    + """
SELECT t.district_id, count(*) AS disputes FROM disputes d
JOIN businesses b ON b.id = d.business_id JOIN tree t ON t.id = b.admin_area_id
WHERE d.status IN ('open','in_mediation','proposed') GROUP BY t.district_id
"""
)

INSPECTORS = """
SELECT district_id, count(*) AS inspectors FROM inspectors
WHERE status = 'approved' AND certified_until > :now GROUP BY district_id
"""

COLUMNS = (
    "active",
    "verified",
    "working",
    "requests",
    "quoted",
    "completed",
    "disputes",
    "inspectors",
)


async def overview(session: AsyncSession, *, days: int, now: datetime) -> list[dict[str, Any]]:
    params = {"since": now - timedelta(days=days), "now": now}
    areas = await session.execute(
        text(
            "SELECT id, name_rw, name_en, name_fr FROM admin_areas "
            "WHERE level = 'district' ORDER BY name_en"
        )
    )
    out: dict[UUID, dict[str, Any]] = {
        a.id: {
            "district_id": a.id,
            "names": {"rw": a.name_rw, "en": a.name_en, "fr": a.name_fr},
            "median_minutes": None,
            "stage": None,
            "shop_target": 0,
            **dict.fromkeys(COLUMNS, 0),
        }
        for a in areas.all()
    }
    for query in (SHOPS, REQUESTS, JOBS, DISPUTES, INSPECTORS):
        for row in (await session.execute(text(query), params)).all():
            values = dict(row._mapping)
            found = out.get(values.pop("district_id"))
            if found is None:
                continue
            median = values.pop("median_minutes", None)
            if median is not None:
                found["median_minutes"] = round(float(median))
            found.update(values)
    for plan in (await session.scalars(select(CityPlan))).all():
        if plan.district_id in out:
            out[plan.district_id].update(stage=plan.stage, shop_target=plan.shop_target)
    for d in out.values():
        d["flags"] = pure.flags(
            stage=d["stage"],
            target=d["shop_target"],
            active=d["active"],
            requests=d["requests"],
            quoted=d["quoted"],
            median=d["median_minutes"],
        )
    return list(out.values())


async def trend(
    session: AsyncSession, district_id: UUID, *, weeks: int, now: datetime
) -> list[dict[str, Any]]:
    """Rolling seven-day buckets ending now, oldest first."""
    rows = await session.execute(
        text(
            TREE
            + """
SELECT w.start,
  (SELECT count(*) FROM requests r WHERE r.district_id = :d
    AND r.created_at >= w.start AND r.created_at < w.start + interval '7 days') AS requests,
  (SELECT count(*) FROM requests r WHERE r.district_id = :d
    AND r.created_at >= w.start AND r.created_at < w.start + interval '7 days'
    AND EXISTS (SELECT 1 FROM quotes q WHERE q.request_id = r.id AND q.sent_at IS NOT NULL)
  ) AS quoted,
  (SELECT count(*) FROM tickets k JOIN businesses b ON b.id = k.business_id
    JOIN tree t ON t.id = b.admin_area_id WHERE t.district_id = :d
    AND k.collected_at >= w.start AND k.collected_at < w.start + interval '7 days') AS completed,
  (SELECT count(*) FROM businesses b JOIN tree t ON t.id = b.admin_area_id
    WHERE t.district_id = :d AND b.created_at >= w.start
    AND b.created_at < w.start + interval '7 days') AS new_shops
FROM generate_series(CAST(:first AS timestamptz), CAST(:last AS timestamptz),
  interval '7 days') AS w(start) ORDER BY w.start
"""
        ),
        {"d": district_id, "first": now - timedelta(weeks=weeks), "last": now - timedelta(weeks=1)},
    )
    return [dict(r._mapping) for r in rows.all()]


async def set_plan(
    session: AsyncSession,
    district_id: UUID,
    *,
    stage: str,
    shop_target: int,
    staff_id: UUID,
    now: datetime,
) -> None:
    """Requires the system context."""
    level = await session.scalar(
        text("SELECT level FROM admin_areas WHERE id = :d"), {"d": district_id}
    )
    if level != "district":
        raise NotFound("cityops.not_found")
    row = await session.scalar(select(CityPlan).where(CityPlan.district_id == district_id))
    if row is None:
        row = CityPlan(district_id=district_id)
        session.add(row)
    row.stage, row.shop_target = stage, shop_target
    row.updated_by_user_id, row.updated_at = staff_id, now
    await session.flush()
