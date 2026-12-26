"""Queries over the devices module's own tables. The service sets the RLS context."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.devices.models import (
    Device,
    DeviceModel,
    DeviceNote,
    DeviceOwnership,
    DeviceRepair,
    DeviceTransfer,
    ShareGrant,
)


async def models(
    session: AsyncSession, category_id: UUID | None, q: str | None, limit: int
) -> list[DeviceModel]:
    stmt = select(DeviceModel).where(DeviceModel.active)
    if category_id:
        stmt = stmt.where(DeviceModel.category_id == category_id)
    if q:
        stmt = stmt.where(
            (DeviceModel.brand + " " + DeviceModel.name).icontains(q, autoescape=True)
        )
    stmt = stmt.order_by(DeviceModel.brand, DeviceModel.name).limit(limit)
    return list((await session.execute(stmt)).scalars())


async def models_by_ids(session: AsyncSession, ids: list[UUID]) -> list[DeviceModel]:
    stmt = select(DeviceModel).where(DeviceModel.active, DeviceModel.id.in_(ids))
    return list((await session.execute(stmt)).scalars())


async def model(session: AsyncSession, model_id: UUID) -> DeviceModel | None:
    return await session.get(DeviceModel, model_id)


async def device(session: AsyncSession, device_id: UUID, *, lock: bool = False) -> Device | None:
    stmt = select(Device).where(Device.id == device_id)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    return (await session.execute(stmt)).scalar_one_or_none()


async def device_by_code(session: AsyncSession, code: str) -> Device | None:
    return (
        await session.execute(select(Device).where(Device.public_code == code))
    ).scalar_one_or_none()


async def device_by_imei(session: AsyncSession, idx: bytes) -> Device | None:
    return (
        await session.execute(
            select(Device).where(Device.imei_blind_idx == idx, Device.status == "active")
        )
    ).scalar_one_or_none()


async def serial_in_use(session: AsyncSession, idx: bytes, model_id: UUID | None) -> bool:
    stmt = (
        select(func.count())
        .select_from(Device)
        .where(Device.serial_blind_idx == idx, Device.status == "active")
    )
    if model_id:
        stmt = stmt.where(Device.model_id == model_id)
    return bool((await session.execute(stmt)).scalar_one())


async def current_ownership(session: AsyncSession, device_id: UUID) -> DeviceOwnership | None:
    return (
        await session.execute(
            select(DeviceOwnership).where(
                DeviceOwnership.device_id == device_id, DeviceOwnership.valid_to.is_(None)
            )
        )
    ).scalar_one_or_none()


async def owned(
    session: AsyncSession, owner_ref: str, *, before: UUID | None, limit: int
) -> list[tuple[Device, DeviceOwnership]]:
    stmt = (
        select(Device, DeviceOwnership)
        .join(DeviceOwnership, DeviceOwnership.device_id == Device.id)
        .where(
            DeviceOwnership.owner_ref == owner_ref,
            DeviceOwnership.valid_to.is_(None),
            Device.status != "retired",
        )
        .order_by(Device.id.desc())
        .limit(limit)
    )
    if before:
        stmt = stmt.where(Device.id < before)
    return [(d, o) for d, o in (await session.execute(stmt)).all()]


async def owned_count(session: AsyncSession, owner_ref: str) -> int:
    stmt = (
        select(func.count())
        .select_from(DeviceOwnership)
        .join(Device, Device.id == DeviceOwnership.device_id)
        .where(
            DeviceOwnership.owner_ref == owner_ref,
            DeviceOwnership.valid_to.is_(None),
            Device.status != "retired",
        )
    )
    return int((await session.execute(stmt)).scalar_one())


async def registrations_since(session: AsyncSession, owner_ref: str, since: datetime) -> int:
    stmt = (
        select(func.count())
        .select_from(DeviceOwnership)
        .where(
            DeviceOwnership.owner_ref == owner_ref,
            DeviceOwnership.source == "registered",
            DeviceOwnership.valid_from >= since,
        )
    )
    return int((await session.execute(stmt)).scalar_one())


async def notes(session: AsyncSession, ownership_id: UUID) -> list[DeviceNote]:
    rows = await session.execute(
        select(DeviceNote)
        .where(DeviceNote.ownership_id == ownership_id)
        .order_by(DeviceNote.created_at.desc())
        .limit(100)
    )
    return list(rows.scalars())


async def note(session: AsyncSession, note_id: UUID) -> DeviceNote | None:
    return await session.get(DeviceNote, note_id)


async def repair_by_request(session: AsyncSession, request_id: UUID) -> DeviceRepair | None:
    return (
        await session.execute(select(DeviceRepair).where(DeviceRepair.request_id == request_id))
    ).scalar_one_or_none()


async def repair_by_ticket(session: AsyncSession, ticket_id: UUID) -> DeviceRepair | None:
    return (
        await session.execute(
            select(DeviceRepair).where(DeviceRepair.recorded_ticket_id == ticket_id)
        )
    ).scalar_one_or_none()


async def recorded_tickets(session: AsyncSession, ticket_ids: list[UUID]) -> set[UUID]:
    if not ticket_ids:
        return set()
    rows = await session.execute(
        select(DeviceRepair.recorded_ticket_id).where(
            DeviceRepair.recorded_ticket_id.in_(ticket_ids)
        )
    )
    return {r for r in rows.scalars() if r is not None}


async def request_ids(session: AsyncSession, device_id: UUID) -> list[UUID]:
    rows = await session.execute(
        select(DeviceRepair.request_id).where(DeviceRepair.device_id == device_id)
    )
    return list(rows.scalars())


async def grant(session: AsyncSession, grant_id: UUID) -> ShareGrant | None:
    return await session.get(ShareGrant, grant_id)


async def grant_by_token(session: AsyncSession, token_hash: bytes) -> ShareGrant | None:
    return (
        await session.execute(select(ShareGrant).where(ShareGrant.token_hash == token_hash))
    ).scalar_one_or_none()


async def grants(session: AsyncSession, device_id: UUID, owner_ref: str) -> list[ShareGrant]:
    rows = await session.execute(
        select(ShareGrant)
        .where(ShareGrant.device_id == device_id, ShareGrant.owner_ref == owner_ref)
        .order_by(ShareGrant.created_at.desc())
        .limit(50)
    )
    return list(rows.scalars())


async def live_business_grants(
    session: AsyncSession, business_id: UUID, now: datetime, device_id: UUID | None = None
) -> list[ShareGrant]:
    stmt = select(ShareGrant).where(
        ShareGrant.grantee_type == "business",
        ShareGrant.grantee_id == business_id,
        ShareGrant.revoked_at.is_(None),
        ShareGrant.expires_at > now,
    )
    if device_id:
        stmt = stmt.where(ShareGrant.device_id == device_id)
    stmt = stmt.order_by(ShareGrant.created_at.desc()).limit(100)
    return list((await session.execute(stmt)).scalars())


async def business_has_repair(session: AsyncSession, business_id: UUID, device_id: UUID) -> bool:
    stmt = (
        select(func.count())
        .select_from(DeviceRepair)
        .where(DeviceRepair.business_ref == business_id, DeviceRepair.device_id == device_id)
    )
    return bool((await session.execute(stmt)).scalar_one())


async def revoke_all(session: AsyncSession, device_id: UUID, now: datetime) -> None:
    await session.execute(
        update(ShareGrant)
        .where(ShareGrant.device_id == device_id, ShareGrant.revoked_at.is_(None))
        .values(revoked_at=now)
    )


async def open_transfer(session: AsyncSession, device_id: UUID) -> DeviceTransfer | None:
    return (
        await session.execute(
            select(DeviceTransfer).where(
                DeviceTransfer.device_id == device_id,
                DeviceTransfer.accepted_at.is_(None),
                DeviceTransfer.cancelled_at.is_(None),
            )
        )
    ).scalar_one_or_none()


async def transfer_by_code(session: AsyncSession, code_hash: bytes) -> DeviceTransfer | None:
    return (
        await session.execute(
            select(DeviceTransfer).where(DeviceTransfer.code_hash == code_hash).with_for_update()
        )
    ).scalar_one_or_none()


async def claim(session: AsyncSession, *, guest_ref: str, user_ref: str, user_id: UUID) -> int:
    result = await session.execute(
        update(DeviceOwnership)
        .where(DeviceOwnership.owner_ref == guest_ref)
        .values(owner_ref=user_ref, owner_user_id=user_id)
    )
    for table in (DeviceNote, DeviceRepair, ShareGrant, DeviceTransfer):
        await session.execute(
            update(table).where(table.owner_ref == guest_ref).values(owner_ref=user_ref)
        )
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


async def chains_page(session: AsyncSession, after: UUID | None, limit: int) -> list[Device]:
    stmt = select(Device).order_by(Device.id).limit(limit).execution_options(populate_existing=True)
    if after:
        stmt = stmt.where(Device.id > after)
    return list((await session.execute(stmt)).scalars())


async def stats(session: AsyncSession) -> dict[str, int]:
    row = (
        await session.execute(
            select(
                func.count(),
                func.count().filter(~Device.provisional),
                func.count().filter(
                    or_(Device.imei_blind_idx.is_not(None), Device.serial_blind_idx.is_not(None))
                ),
            ).where(Device.status == "active")
        )
    ).one()
    return {"devices": row[0], "described": row[1], "with_identifier": row[2]}


async def model_named(session: AsyncSession, category_id: UUID, brand: str, name: str) -> bool:
    stmt = select(DeviceModel.id).where(
        DeviceModel.category_id == category_id,
        func.lower(DeviceModel.brand) == brand.lower(),
        func.lower(DeviceModel.name) == name.lower(),
    )
    return (await session.execute(stmt)).first() is not None


async def models_by_id(session: AsyncSession, ids: list[UUID]) -> list[DeviceModel]:
    stmt = select(DeviceModel).where(DeviceModel.id.in_(ids))
    return list((await session.execute(stmt)).scalars())


async def ids_of_model(session: AsyncSession, model_id: UUID) -> list[UUID]:
    stmt = select(Device.id).where(Device.model_id == model_id)
    return list((await session.execute(stmt)).scalars())


async def devices_by_id(session: AsyncSession, ids: list[UUID]) -> list[Device]:
    stmt = select(Device).where(Device.id.in_(ids))
    return list((await session.execute(stmt)).scalars())


async def accepted_transfers(session: AsyncSession, ids: list[UUID]) -> set[UUID]:
    query = select(DeviceTransfer.id).where(
        DeviceTransfer.id.in_(ids), DeviceTransfer.accepted_at.is_not(None)
    )
    return set((await session.execute(query)).scalars())
