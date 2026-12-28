"""An organisation's devices: adding one, importing a spreadsheet, taking one in, letting one go.

The device and its Passport are the ordinary ones, held as `o:<organisation id>`; only the
department, asset tag and who keeps it are written here."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, Conflict, NotFound
from app.db.rls import system_context
from app.modules.catalog import service as catalog
from app.modules.devices import service as devices
from app.modules.fleet import repo
from app.modules.fleet.models import Department, FleetDevice, Organization
from app.modules.fleet.service import pure
from app.modules.fleet.service.organisations import require


def owner_ref(organisation_id: UUID) -> str:
    return f"o:{organisation_id}"


@dataclass(frozen=True)
class ImportRow:
    """One spreadsheet line, as typed."""

    category: str = ""
    brand: str = ""
    model: str = ""
    serial: str = ""
    imei: str = ""
    asset_tag: str = ""
    department: str = ""
    custodian: str = ""
    acquired_on: str = ""
    price: str = ""


@dataclass(frozen=True)
class RowError:
    row: int  # 1 is the first data row
    field: str
    code: str


@dataclass
class ImportResult:
    dry_run: bool
    total: int
    created: int = 0
    departments_added: list[str] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)


@dataclass(frozen=True)
class DeviceRow:
    device: Any
    ownership: Any
    meta: FleetDevice | None
    in_request: bool
    repairs: int
    last_repair_at: datetime | None


async def _held(session: AsyncSession, org: Organization) -> dict[UUID, tuple[Any, Any]]:
    rows = await devices.register_of(session, owner_ref(org.id))
    return {d.id: (d, o) for d, o in rows}


async def _department_of(
    session: AsyncSession, org: Organization, department_id: UUID | None
) -> UUID | None:
    if department_id is None:
        return None
    found = await session.get(Department, department_id)
    if found is None or found.organization_id != org.id:
        raise NotFound("fleet.department_not_found")
    return found.id


async def _tag_free(
    session: AsyncSession, org: Organization, tag: str | None, *, device_id: UUID | None = None
) -> None:
    """A tag belongs to one device the organisation holds now. Notes left behind by a device
    that has gone are dropped so its tag can be used again."""
    if not tag:
        return
    held = await _held(session, org)
    for other_id, meta in (await repo.fleet_devices(session, org.id)).items():
        if other_id == device_id or (meta.asset_tag or "").lower() != tag.lower():
            continue
        if other_id in held:
            raise Conflict("fleet.asset_tag_used")
        await session.delete(meta)
        await session.flush()


async def _keep(
    session: AsyncSession,
    org: Organization,
    device_id: UUID,
    *,
    department_id: UUID | None,
    asset_tag: str | None,
    custodian: str | None,
) -> FleetDevice:
    meta = await repo.fleet_device(session, org.id, device_id)
    if meta is None:
        meta = FleetDevice(organization_id=org.id, device_id=device_id)
        session.add(meta)
    meta.department_id, meta.asset_tag, meta.custodian = department_id, asset_tag, custodian
    await session.flush()
    return meta


async def _create(
    session: AsyncSession,
    ctx: devices.DevicesContext,
    org: Organization,
    *,
    user_id: UUID,
    category_id: UUID,
    data: dict[str, Any],
    now: datetime,
    tags: set[str] | None = None,
) -> Any:
    """`tags` are those in use: a caller adding many reads the register once."""
    tag = (data.get("asset_tag") or "").strip() or None
    if tags is None:
        await _tag_free(session, org, tag)
    elif tag and tag.lower() in tags:
        raise Conflict("fleet.asset_tag_used")
    department_id = await _department_of(session, org, data.get("department_id"))
    device = await devices.register(
        session,
        ctx,
        owner_ref=owner_ref(org.id),
        user_id=user_id,
        category_id=category_id,
        data={
            k: data.get(k)
            for k in ("model_id", "brand", "model_name", "imei", "serial", "acquired_on")
        }
        | {"price_amount": data.get("price_amount")},
        now=now,
        organisation_limit=org.device_limit,
    )
    await _keep(
        session,
        org,
        device.id,
        department_id=department_id,
        asset_tag=tag,
        custodian=(data.get("custodian") or "").strip() or None,
    )
    return device


async def add_device(
    session: AsyncSession,
    ctx: devices.DevicesContext,
    *,
    organisation_id: UUID,
    user_id: UUID,
    category_id: UUID,
    data: dict[str, Any],
    now: datetime,
) -> Any:
    """`category_id` was already checked to be a device category."""
    org, _ = await require(session, organisation_id, user_id, *pure.WRITERS, lock=True)
    async with system_context(session):
        return await _create(
            session, ctx, org, user_id=user_id, category_id=category_id, data=data, now=now
        )


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold()


async def _category_index(session: AsyncSession) -> dict[str, UUID]:
    """Every way a spreadsheet may name a kind of device: its slug or its name in any language."""
    index: dict[str, UUID] = {}
    for category in await catalog.device_categories(session):
        for name in (category.slug, category.slug.replace("-", " "), *category.names.values()):
            index[_norm(name)] = category.id
    return index


_LIMITS = {"brand": 40, "model": 60, "asset_tag": 40, "department": 60, "custodian": 60}


async def import_devices(
    session: AsyncSession,
    ctx: devices.DevicesContext,
    *,
    organisation_id: UUID,
    user_id: UUID,
    rows: list[ImportRow],
    dry_run: bool,
    skip_invalid: bool,
    now: datetime,
) -> ImportResult:
    """All or nothing unless `skip_invalid`. A dry run does the whole import and undoes it, so
    what it reports is exactly what the real one would do."""
    org, _ = await require(session, organisation_id, user_id, *pure.WRITERS, lock=True)
    result = ImportResult(dry_run=dry_run, total=len(rows))
    async with system_context(session):
        categories = await _category_index(session)
        departments = {_norm(d.name): d.id for d in await repo.departments(session, org.id)}
        held = await _held(session, org)
        serials = {
            (d.category_id, d.serial_blind_idx) for d, _ in held.values() if d.serial_blind_idx
        }
        tags: set[str] = set()
        for device_id, meta in (await repo.fleet_devices(session, org.id)).items():
            if not meta.asset_tag:
                continue
            if device_id in held:
                tags.add(meta.asset_tag.lower())
            else:  # left behind by a device that has gone
                await session.delete(meta)
        await session.flush()
        whole = await session.begin_nested()
        for number, row in enumerate(rows, start=1):
            long = [f for f, n in _LIMITS.items() if len(getattr(row, f).strip()) > n]
            if long:
                result.errors.append(RowError(number, long[0], "fleet.too_long"))
                continue
            category_id = categories.get(_norm(row.category))
            if category_id is None:
                result.errors.append(RowError(number, "category", "fleet.category_unknown"))
                continue
            try:
                acquired_on = pure.parse_date(row.acquired_on)
            except ValueError:
                result.errors.append(RowError(number, "acquired_on", "fleet.date_invalid"))
                continue
            try:
                price = pure.parse_amount(row.price)
            except ValueError:
                result.errors.append(RowError(number, "price", "fleet.price_invalid"))
                continue
            key = (category_id, devices.serial_key(ctx, row.serial))
            if key[1] is not None and key in serials:
                result.errors.append(RowError(number, "serial", "fleet.row_duplicate"))
                continue
            one = await session.begin_nested()
            try:
                department = " ".join(row.department.split())
                department_id = departments.get(_norm(department))
                added: Department | None = None
                if department and department_id is None:
                    if len(departments) >= pure.DEPARTMENTS_MAX:
                        raise AppError("fleet.departments_full", status=422)
                    added = Department(organization_id=org.id, name=department)
                    session.add(added)
                    await session.flush()
                    department_id = added.id
                await _create(
                    session,
                    ctx,
                    org,
                    user_id=user_id,
                    category_id=category_id,
                    data={
                        "brand": row.brand,
                        "model_name": row.model,
                        "serial": row.serial,
                        "imei": row.imei,
                        "asset_tag": row.asset_tag,
                        "custodian": row.custodian,
                        "department_id": department_id,
                        "acquired_on": acquired_on,
                        "price_amount": price,
                    },
                    now=now,
                    tags=tags,
                )
                await one.commit()
            except AppError as error:
                await one.rollback()
                column = {
                    "device.imei_invalid": "imei",
                    "device.serial_invalid": "serial",
                    "device.identifier_in_use": "imei" if row.imei.strip() else "serial",
                    "device.date_in_future": "acquired_on",
                    "fleet.asset_tag_used": "asset_tag",
                    "fleet.departments_full": "department",
                }.get(error.code, "row")
                result.errors.append(RowError(number, column, error.code))
                continue
            result.created += 1
            if row.asset_tag.strip():
                tags.add(row.asset_tag.strip().lower())
            if added is not None:
                departments[_norm(added.name)] = added.id
                result.departments_added.append(added.name)
            if key[1] is not None:
                serials.add(key)
        refused = bool(result.errors) and not skip_invalid
        if dry_run or refused:
            await whole.rollback()
            if refused and not dry_run:
                result.created, result.departments_added = 0, []
        else:
            await whole.commit()
    return result


async def device_rows(
    session: AsyncSession, *, organisation_id: UUID, user_id: UUID
) -> list[DeviceRow]:
    """Everything the organisation holds now, newest first."""
    org, _ = await require(session, organisation_id, user_id)
    return await rows_of(session, org)


async def rows_of(session: AsyncSession, org: Organization) -> list[DeviceRow]:
    async with system_context(session):
        held = await _held(session, org)
        meta = await repo.fleet_devices(session, org.id)
        busy = await repo.devices_in_live_requests(session, list(held))
        repairs: dict[UUID, list[datetime]] = {}
        for device_id, when, _ in await devices.standing_repairs(session, list(held)):
            repairs.setdefault(device_id, []).append(when)
    return [
        DeviceRow(
            device=device,
            ownership=ownership,
            meta=meta.get(device_id),
            in_request=device_id in busy,
            repairs=len(repairs.get(device_id, [])),
            last_repair_at=max(repairs.get(device_id, []), default=None),
        )
        for device_id, (device, ownership) in sorted(held.items(), reverse=True)
    ]


async def _mine(
    session: AsyncSession, organisation_id: UUID, user_id: UUID, device_id: UUID
) -> Organization:
    org, _ = await require(session, organisation_id, user_id, *pure.WRITERS, lock=True)
    async with system_context(session):
        if device_id not in await _held(session, org):
            raise NotFound("device.not_found")
    return org


async def update_device(
    session: AsyncSession,
    *,
    organisation_id: UUID,
    user_id: UUID,
    device_id: UUID,
    changes: dict[str, Any],
) -> None:
    org = await _mine(session, organisation_id, user_id, device_id)
    async with system_context(session):
        meta = await repo.fleet_device(session, org.id, device_id)
        values: dict[str, Any] = {
            "department_id": meta.department_id if meta else None,
            "asset_tag": meta.asset_tag if meta else None,
            "custodian": meta.custodian if meta else None,
        }
        values.update({k: v or None for k, v in changes.items() if k in values})
        await _department_of(session, org, values["department_id"])
        await _tag_free(session, org, values["asset_tag"], device_id=device_id)
        await _keep(session, org, device_id, **values)


async def _idle(session: AsyncSession, device_id: UUID) -> None:
    if await repo.devices_in_live_requests(session, [device_id]):
        raise Conflict("fleet.device_in_request")


async def dispose_device(
    session: AsyncSession,
    ctx: devices.DevicesContext,
    *,
    organisation_id: UUID,
    user_id: UUID,
    device_id: UUID,
    reason: str,
    now: datetime,
) -> None:
    org = await _mine(session, organisation_id, user_id, device_id)
    async with system_context(session):
        await _idle(session, device_id)
        await devices.dispose(
            session,
            ctx,
            owner_ref=owner_ref(org.id),
            user_id=user_id,
            device_id=device_id,
            reason=reason,
            now=now,
        )


async def release_device(
    session: AsyncSession,
    ctx: devices.DevicesContext,
    *,
    organisation_id: UUID,
    user_id: UUID,
    device_id: UUID,
    now: datetime,
) -> tuple[str, datetime]:
    """A one-time code for the next holder, a person or another organisation."""
    org = await _mine(session, organisation_id, user_id, device_id)
    async with system_context(session):
        await _idle(session, device_id)
        transfer, code = await devices.start_transfer(
            session, ctx, owner_ref=owner_ref(org.id), device_id=device_id, now=now
        )
    return code, transfer.expires_at


async def receive_device(
    session: AsyncSession,
    ctx: devices.DevicesContext,
    *,
    organisation_id: UUID,
    user_id: UUID,
    code: str,
    department_id: UUID | None,
    asset_tag: str | None,
    now: datetime,
) -> UUID:
    """Take in a device someone is handing over, history and all."""
    org, _ = await require(session, organisation_id, user_id, *pure.WRITERS, lock=True)
    async with system_context(session):
        if len(await _held(session, org)) >= org.device_limit:
            raise AppError("device.limit_reached", status=422, title="Device limit reached")
        device = await devices.accept_transfer(
            session,
            ctx,
            owner_ref=owner_ref(org.id),
            user_id=user_id,
            code=code,
            now=now,
            organisation=True,
        )
        await _tag_free(session, org, asset_tag, device_id=device.id)
        await _keep(
            session,
            org,
            device.id,
            department_id=await _department_of(session, org, department_id),
            asset_tag=asset_tag,
            custodian=None,
        )
    device_id: UUID = device.id
    return device_id
