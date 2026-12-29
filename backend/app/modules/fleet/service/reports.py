"""Department reports: what is held, what is in for work, what it has cost and what keeps
breaking. Spend is what the chosen shop quoted for work it then reported done; Rekebo never
sees the payment."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.rls import system_context
from app.modules.devices import service as devices
from app.modules.fleet import repo
from app.modules.fleet.models import FleetLine, FleetQuote, FleetQuoteLine, FleetRequest
from app.modules.fleet.service import pure
from app.modules.fleet.service.inventory import DeviceRow, rows_of
from app.modules.fleet.service.organisations import require

# Rwanda keeps one offset all year, so a day is a fixed window.
KIGALI = timezone(timedelta(hours=2))


@dataclass
class Group:
    """One department or one kind of device."""

    key: UUID | None
    devices: int = 0
    disposed: int = 0
    in_request: int = 0
    repairs: int = 0
    spend: int = 0


@dataclass
class Report:
    since: date
    until: date
    total: Group
    departments: list[Group] = field(default_factory=list)
    categories: list[Group] = field(default_factory=list)
    # Repaired often enough to weigh against replacing.
    watch: list[DeviceRow] = field(default_factory=list)


async def _spend(
    session: AsyncSession, organisation_id: UUID, start: datetime, end: datetime
) -> list[tuple[FleetLine, int]]:
    rows = await session.execute(
        select(FleetLine, FleetQuoteLine.amount)
        .join(FleetRequest, FleetRequest.id == FleetLine.request_id)
        .join(FleetQuote, FleetQuote.id == FleetRequest.accepted_quote_id)
        .join(
            FleetQuoteLine,
            (FleetQuoteLine.quote_id == FleetQuote.id) & (FleetQuoteLine.line_id == FleetLine.id),
        )
        .where(
            FleetRequest.organization_id == organisation_id,
            FleetLine.status.in_(("done", "confirmed")),
            FleetLine.done_at >= start,
            FleetLine.done_at < end,
        )
    )
    return [(line, int(amount or 0)) for line, amount in rows.all()]


async def report(
    session: AsyncSession,
    *,
    organisation_id: UUID,
    user_id: UUID,
    since: date,
    until: date,
) -> Report:
    org, _ = await require(session, organisation_id, user_id)
    start = datetime.combine(since, time.min, KIGALI)
    end = datetime.combine(until + timedelta(days=1), time.min, KIGALI)
    rows = await rows_of(session, org)
    async with system_context(session):
        spend = await _spend(session, org.id, start, end)
        order = [d.id for d in await repo.departments(session, org.id)]
    repairs: dict[UUID, int] = {}
    for device_id, when, _ in await devices.standing_repairs(session, [r.device.id for r in rows]):
        if start <= when < end:
            repairs[device_id] = repairs.get(device_id, 0) + 1

    total = Group(None)
    by_department: dict[UUID | None, Group] = {d: Group(d) for d in order}
    by_category: dict[UUID | None, Group] = {}
    for row in rows:
        department = row.meta.department_id if row.meta else None
        groups = (
            total,
            by_department.setdefault(department, Group(department)),
            by_category.setdefault(row.device.category_id, Group(row.device.category_id)),
        )
        for group in groups:
            if row.device.status == "disposed":
                group.disposed += 1
            else:
                group.devices += 1
            group.in_request += int(row.in_request)
            group.repairs += repairs.get(row.device.id, 0)
    categories: Mapping[UUID, UUID] = await devices.categories_of(
        session, [line.device_id for line, _ in spend]
    )
    for line, amount in spend:
        total.spend += amount
        by_department.setdefault(line.department_id, Group(line.department_id)).spend += amount
        category = categories.get(line.device_id)
        by_category.setdefault(category, Group(category)).spend += amount
    return Report(
        since=since,
        until=until,
        total=total,
        departments=list(by_department.values()),
        categories=sorted(by_category.values(), key=lambda g: -g.devices),
        watch=sorted(
            (r for r in rows if r.repairs >= pure.REPEAT_REPAIRS and r.device.status == "active"),
            key=lambda r: -r.repairs,
        )[:20],
    )


def report_csv(data: Report, names: Mapping[UUID, str], *, none_label: str) -> str:
    """Departments, then the total."""
    header = ("department", "devices", "disposed", "in_request", "repairs", "spend_rwf")
    rows = [
        (
            names.get(g.key, none_label) if g.key else none_label,
            g.devices,
            g.disposed,
            g.in_request,
            g.repairs,
            g.spend,
        )
        for g in data.departments
    ]
    t = data.total
    rows.append(("TOTAL", t.devices, t.disposed, t.in_request, t.repairs, t.spend))
    return pure.to_csv(header, rows)


def devices_csv(
    rows: list[DeviceRow], categories: Mapping[UUID, str], departments: Mapping[UUID, str]
) -> str:
    """The device register. Serials and IMEIs stay out: a file travels further than a screen."""
    header = (
        "asset_tag",
        "category",
        "brand",
        "model",
        "department",
        "custodian",
        "status",
        "acquired_on",
        "price_rwf",
        "repairs",
        "passport_code",
    )
    out = []
    for r in rows:
        meta = r.meta
        out.append(
            (
                meta.asset_tag if meta else None,
                categories.get(r.device.category_id, ""),
                r.device.brand,
                r.device.model_name,
                departments.get(meta.department_id) if meta and meta.department_id else None,
                meta.custodian if meta else None,
                r.device.status,
                r.ownership.acquired_on,
                r.ownership.price_amount,
                r.repairs,
                r.device.public_code,
            )
        )
    return pure.to_csv(header, out)
