"""Devices and their Passport (Sprint 7, ADR-0025): the module's public facade.

Authorisation first, then writes: an owner's access is decided by reading under their own RLS
context; only then does the service switch to the system context to write (only the platform
writes history). Shops and tickets are never imported: callers pass plain facts.
"""

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, Conflict, NotFound, TooManyRequests
from app.core.field_crypto import FieldCipher
from app.core.public_code import new_public_code, normalise_public_code
from app.core.signing import EventSigner
from app.db.rls import system_context
from app.db.uuid7 import uuid7
from app.modules.devices import repo
from app.modules.devices.models import (
    Device,
    DeviceModel,
    DeviceNote,
    DeviceOwnership,
    DeviceRepair,
    DeviceTransfer,
    ShareGrant,
)
from app.modules.devices.service import pure
from app.modules.media import service as media
from app.modules.passport import service as passport
from app.modules.passport.models import PassportEvent

RECEIPT = "receipt"


@dataclass(frozen=True)
class DevicesContext:
    settings: Settings
    media: media.MediaContext
    cipher: FieldCipher
    signer: EventSigner


def build_context(settings: Settings, media_ctx: media.MediaContext) -> DevicesContext:
    return DevicesContext(
        settings=settings,
        media=media_ctx,
        cipher=FieldCipher.from_settings(settings),
        signer=EventSigner.from_settings(settings),
    )


@dataclass(frozen=True)
class RepairFacts:
    """A finished repair, as plain data."""

    ticket_id: UUID
    request_id: UUID
    customer_ref: str
    category_id: UUID
    business_id: UUID
    shop_tier: str
    customer_confirmed: bool
    evidence_photos: int
    warranty_days: int
    collected_at: datetime


# --- writing history ---------------------------------------------------------------------------


async def _write(
    session: AsyncSession,
    ctx: DevicesContext,
    device: Device,
    *,
    type: str,
    payload: dict[str, Any],
    truth_label: str,
    by_type: str,
    by_id: UUID | None,
    occurred_at: datetime,
    now: datetime,
) -> PassportEvent:
    """Caller holds the system context. The head kept on the device anchors the chain."""
    event = await passport.append(
        session,
        ctx.signer,
        subject_id=device.id,
        type=type,
        payload=payload,
        truth_label=truth_label,
        recorded_by_type=by_type,
        recorded_by_id=by_id,
        occurred_at=occurred_at,
        now=now,
    )
    device.chain_seq = event.seq
    device.chain_head = event.hash
    device.updated_at = now
    await session.flush()
    return event


async def chain_of(
    session: AsyncSession, ctx: DevicesContext, device: Device
) -> tuple[list[PassportEvent], passport.ChainCheck]:
    async with system_context(session):
        events = await passport.history(session, device.id)
    check = passport.check(
        events, ctx.signer, head_seq=device.chain_seq, head_hash=device.chain_head
    )
    return events, check


# --- identifiers -------------------------------------------------------------------------------


def _clean_identifiers(imei: str | None, serial: str | None) -> tuple[str | None, str | None]:
    clean_imei = clean_serial = None
    if imei and imei.strip():
        clean_imei = pure.clean_imei(imei)
        if clean_imei is None:
            raise AppError("device.imei_invalid", status=422, title="Check the IMEI: 15 digits")
    if serial and serial.strip():
        clean_serial = pure.clean_serial(serial)
        if clean_serial is None:
            raise AppError("device.serial_invalid", status=422, title="Check the serial number")
    return clean_imei, clean_serial


def serial_key(ctx: DevicesContext, serial: str | None) -> bytes | None:
    """How a serial is indexed, so a holder can spot one it already has without reading any."""
    clean = pure.clean_serial(serial) if serial and serial.strip() else None
    return ctx.cipher.blind_index("serial", clean) if clean else None


async def _set_identifiers(
    session: AsyncSession,
    ctx: DevicesContext,
    device: Device,
    imei: str | None,
    serial: str | None,
) -> list[str]:
    """Encrypt and index. Returns the kinds that were added."""
    added: list[str] = []
    if imei:
        index = ctx.cipher.blind_index("imei", imei)
        holder = await repo.device_by_imei(session, index)
        if holder is not None and holder.id != device.id:
            raise Conflict(
                "device.identifier_in_use",
                detail="Ask the current owner to transfer the device to you.",
            )
        device.imei_enc = ctx.cipher.encrypt(imei, context=f"imei:{device.id}")
        device.imei_blind_idx = index
        device.enc_key_id = ctx.cipher.key_id
        added.append("imei")
    if serial:
        index = ctx.cipher.blind_index("serial", serial)
        # Serial numbers repeat across brands, so only the same model is a clash.
        if (
            device.serial_blind_idx != index
            and device.model_id
            and await repo.serial_in_use(session, index, device.model_id)
        ):
            raise Conflict("device.identifier_in_use")
        device.serial_enc = ctx.cipher.encrypt(serial, context=f"serial:{device.id}")
        device.serial_blind_idx = index
        device.enc_key_id = ctx.cipher.key_id
        added.append("serial")
    return added


def identifiers_last4(ctx: DevicesContext, device: Device) -> tuple[str | None, str | None]:
    def read(blob: bytes | None, field: str) -> str | None:
        if blob is None or device.enc_key_id is None:
            return None
        return pure.last4(
            ctx.cipher.decrypt(blob, key_id=device.enc_key_id, context=f"{field}:{device.id}")
        )

    return read(device.imei_enc, "imei"), read(device.serial_enc, "serial")


# --- models ------------------------------------------------------------------------------------


async def search_models(
    session: AsyncSession, *, category_id: UUID | None, q: str | None, limit: int = 30
) -> list[DeviceModel]:
    return await repo.models(session, category_id, (q or "").strip() or None, limit)


async def models_by_ids(session: AsyncSession, ids: list[UUID]) -> list[DeviceModel]:
    """The active models among `ids` (global reference data)."""
    return await repo.models_by_ids(session, ids)


async def _checked_model(
    session: AsyncSession, model_id: UUID | None, category_id: UUID
) -> DeviceModel | None:
    if model_id is None:
        return None
    found = await repo.model(session, model_id)
    if found is None or found.category_id != category_id:
        raise AppError("device.model_invalid", status=422, title="That model is not of this kind")
    return found


async def _receipt(session: AsyncSession, media_id: UUID, user_id: UUID) -> None:
    await media.ready_request_photos(
        session, [media_id], user_id=user_id, guest_ref=None, purpose=RECEIPT
    )


def _health_payload(health: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in health.items() if v is not None}
    free, total = out.get("storage_free_gb"), out.get("storage_total_gb")
    if free is not None and total is not None and free > total:
        raise AppError("device.storage_invalid", status=422, title="Free space exceeds the total")
    return out


# --- owner: registering and reading ------------------------------------------------------------


async def register(
    session: AsyncSession,
    ctx: DevicesContext,
    *,
    owner_ref: str,
    user_id: UUID,
    category_id: UUID,
    data: dict[str, Any],
    now: datetime,
    organisation_limit: int | None = None,
) -> Device:
    """`category_id` was already checked to be a device category. With `organisation_limit` the
    holder is an institution (`o:<id>`): its own cap replaces the personal ones, no person is
    recorded as the holder, and `user_id` is only who wrote the Passport entry."""
    limit = organisation_limit or ctx.settings.device_limit
    if await repo.owned_count(session, owner_ref) >= limit:
        raise AppError("device.limit_reached", status=422, title="Device limit reached")
    since = now - timedelta(days=1)
    if organisation_limit is None and await repo.registrations_since(session, owner_ref, since) >= (
        ctx.settings.device_register_daily_limit
    ):
        raise TooManyRequests("device.daily_limit", retry_after=3600)
    imei, serial = _clean_identifiers(data.get("imei"), data.get("serial"))
    model = await _checked_model(session, data.get("model_id"), category_id)
    brand = model.brand if model else (data.get("brand") or "").strip() or None
    model_name = model.name if model else (data.get("model_name") or "").strip() or None
    health = _health_payload(data.get("health") or {})
    acquired_on = data.get("acquired_on")
    if acquired_on and acquired_on > now.date():
        raise AppError("device.date_in_future", status=422, title="That date is in the future")
    receipt = data.get("receipt_media_id")
    if receipt:
        await _receipt(session, receipt, user_id)

    async with system_context(session):
        device = Device(
            id=uuid7(),
            public_code=new_public_code(),
            category_id=category_id,
            model_id=model.id if model else None,
            brand=brand,
            model_name=model_name,
            status="active",
            provisional=False,
            public_history=True,
            chain_seq=0,
        )
        await _set_identifiers(session, ctx, device, imei, serial)
        session.add(device)
        await session.flush()
        session.add(
            DeviceOwnership(
                id=uuid7(),
                device_id=device.id,
                owner_ref=owner_ref,
                owner_user_id=None if organisation_limit else user_id,
                source="registered",
                valid_from=now,
                nickname=(data.get("nickname") or "").strip() or None,
                acquired_on=acquired_on,
                acquired_from=data.get("acquired_from"),
                price_amount=data.get("price_amount"),
                currency="RWF",
                receipt_media_id=receipt,
            )
        )
        await session.flush()
        await _write(
            session,
            ctx,
            device,
            type="registered",
            payload={
                "category_id": str(category_id),
                "model_id": str(model.id) if model else None,
                "has_imei": imei is not None,
                "has_serial": serial is not None,
                "has_receipt": receipt is not None,
            },
            truth_label="reported",
            by_type="user",
            by_id=user_id,
            occurred_at=now,
            now=now,
        )
        if health:
            await _write(
                session,
                ctx,
                device,
                type="assessed",
                payload=health,
                truth_label="reported",
                by_type="user",
                by_id=user_id,
                occurred_at=now,
                now=now,
            )
    return device


async def mine(
    session: AsyncSession, owner_ref: str, *, before: UUID | None, limit: int
) -> list[tuple[Device, DeviceOwnership]]:
    return await repo.owned(session, owner_ref, before=before, limit=limit)


async def get_mine(
    session: AsyncSession, owner_ref: str, device_id: UUID, *, lock: bool = False
) -> tuple[Device, DeviceOwnership]:
    """Someone else's device is simply not found."""
    ownership = await repo.current_ownership(session, device_id)
    if ownership is None or ownership.owner_ref != owner_ref:
        raise NotFound("device.not_found")
    if lock:
        async with system_context(session):
            device = await repo.device(session, device_id, lock=True)
    else:
        device = await repo.device(session, device_id)
    if device is None or device.status == "retired":
        raise NotFound("device.not_found")
    return device, ownership


def _active(device: Device) -> None:
    if device.status != "active":
        raise Conflict("device.not_active")


async def update(
    session: AsyncSession,
    ctx: DevicesContext,
    *,
    owner_ref: str,
    user_id: UUID,
    device_id: UUID,
    changes: dict[str, Any],
    now: datetime,
) -> Device:
    device, ownership = await get_mine(session, owner_ref, device_id, lock=True)
    _active(device)
    imei, serial = _clean_identifiers(changes.get("imei"), changes.get("serial"))
    for kind, value, stored in (
        ("imei", imei, device.imei_blind_idx),
        ("serial", serial, device.serial_blind_idx),
    ):
        if value and stored is not None and stored != ctx.cipher.blind_index(kind, value):
            raise Conflict("device.identifier_fixed", detail="An identifier is never replaced.")
    imei = None if device.imei_blind_idx is not None else imei
    serial = None if device.serial_blind_idx is not None else serial
    receipt = changes.get("receipt_media_id")
    if receipt:
        await _receipt(session, receipt, user_id)
    acquired_on = changes.get("acquired_on")
    if acquired_on and acquired_on > now.date():
        raise AppError("device.date_in_future", status=422, title="That date is in the future")

    async with system_context(session):
        if changes.get("model_id"):
            model = await _checked_model(session, changes["model_id"], device.category_id)
            assert model is not None
            device.model_id, device.brand, device.model_name = model.id, model.brand, model.name
        else:
            for field in ("brand", "model_name"):
                if field in changes:
                    setattr(device, field, (changes[field] or "").strip() or None)
        added = await _set_identifiers(session, ctx, device, imei, serial)
        if changes.get("public_history") is not None:
            device.public_history = changes["public_history"]
        if "nickname" in changes:
            ownership.nickname = (changes["nickname"] or "").strip() or None
        for field in ("acquired_on", "acquired_from", "price_amount", "receipt_media_id"):
            if field in changes:
                setattr(ownership, field, changes[field])
        device.provisional = False
        device.updated_at = now
        await session.flush()
        for kind in added:
            await _write(
                session,
                ctx,
                device,
                type="correction",
                payload={"reason": f"{kind}_added"},
                truth_label="reported",
                by_type="user",
                by_id=user_id,
                occurred_at=now,
                now=now,
            )
    return device


async def record_health(
    session: AsyncSession,
    ctx: DevicesContext,
    *,
    owner_ref: str,
    user_id: UUID,
    device_id: UUID,
    health: dict[str, Any],
    now: datetime,
) -> Device:
    device, _ = await get_mine(session, owner_ref, device_id, lock=True)
    _active(device)
    payload = _health_payload(health)
    if not payload:
        raise AppError("device.health_empty", status=422, title="Answer at least one question")
    async with system_context(session):
        await _write(
            session,
            ctx,
            device,
            type="assessed",
            payload=payload,
            truth_label="reported",
            by_type="user",
            by_id=user_id,
            occurred_at=now,
            now=now,
        )
    return device


async def dispose(
    session: AsyncSession,
    ctx: DevicesContext,
    *,
    owner_ref: str,
    user_id: UUID,
    device_id: UUID,
    reason: str,
    now: datetime,
) -> Device:
    device, _ = await get_mine(session, owner_ref, device_id, lock=True)
    if device.status == "disposed":
        return device
    async with system_context(session):
        device.status = "disposed"
        await repo.revoke_all(session, device.id, now)
        pending = await repo.open_transfer(session, device.id)
        if pending:
            pending.cancelled_at = now
        await _write(
            session,
            ctx,
            device,
            type="disposed",
            payload={"reason": reason},
            truth_label="reported",
            by_type="user",
            by_id=user_id,
            occurred_at=now,
            now=now,
        )
    return device


# --- owner: notes ------------------------------------------------------------------------------


async def notes_of(session: AsyncSession, ownership_id: UUID) -> list[DeviceNote]:
    return await repo.notes(session, ownership_id)


async def add_note(
    session: AsyncSession, *, owner_ref: str, device_id: UUID, body: str, now: datetime
) -> DeviceNote:
    _, ownership = await get_mine(session, owner_ref, device_id)
    if not body.strip():
        raise AppError("device.note_empty", status=422, title="Write something")
    if len(await repo.notes(session, ownership.id)) >= 100:
        raise AppError("device.too_many_notes", status=422, title="Too many notes")
    note = DeviceNote(
        id=uuid7(),
        device_id=device_id,
        ownership_id=ownership.id,
        owner_ref=owner_ref,
        body=body.strip(),
        created_at=now,
    )
    session.add(note)
    await session.flush()
    return note


async def delete_note(
    session: AsyncSession, *, owner_ref: str, device_id: UUID, note_id: UUID
) -> None:
    await get_mine(session, owner_ref, device_id)
    note = await repo.note(session, note_id)
    if note is None or note.owner_ref != owner_ref or note.device_id != device_id:
        raise NotFound("device.note_not_found")
    await session.delete(note)
    await session.flush()


# --- repairs -----------------------------------------------------------------------------------


async def linked(session: AsyncSession, request_id: UUID) -> DeviceRepair | None:
    async with system_context(session):
        return await repo.repair_by_request(session, request_id)


async def device_for_ticket(session: AsyncSession, ticket_id: UUID) -> Device | None:
    async with system_context(session):
        link = await repo.repair_by_ticket(session, ticket_id)
        return await repo.device(session, link.device_id) if link else None


async def recorded_tickets(session: AsyncSession, ticket_ids: list[UUID]) -> set[UUID]:
    async with system_context(session):
        return await repo.recorded_tickets(session, ticket_ids)


async def link_request(
    session: AsyncSession,
    ctx: DevicesContext,
    *,
    owner_ref: str,
    device_id: UUID,
    request_id: UUID,
    category_id: UUID,
    now: datetime,
) -> DeviceRepair:
    """Say which of my devices a request is about. The caller checked the request is mine.

    If the repair was already written to a Passport created automatically for it, it moves to the
    chosen device: a correction closes the automatic one (history is never edited)."""
    device, _ = await get_mine(session, owner_ref, device_id, lock=True)
    _active(device)
    if device.category_id != category_id:
        raise AppError(
            "device.category_mismatch", status=422, title="That device is a different kind"
        )
    async with system_context(session):
        link = await repo.repair_by_request(session, request_id)
        if link is None:
            link = DeviceRepair(
                id=uuid7(), request_id=request_id, device_id=device.id, owner_ref=owner_ref
            )
            session.add(link)
        elif link.device_id != device.id:
            if link.recorded_ticket_id is not None:
                await _move_repair(session, ctx, link, device, now)
            link.device_id = device.id
            link.owner_ref = owner_ref
        device.provisional = False
        await session.flush()
    return link


async def _move_repair(
    session: AsyncSession,
    ctx: DevicesContext,
    link: DeviceRepair,
    target: Device,
    now: datetime,
) -> None:
    source = await repo.device(session, link.device_id, lock=True)
    if source is None or not source.provisional:
        raise Conflict("device.repair_already_recorded")
    original = next(
        e
        for e in await passport.history(session, source.id)
        if e.type == "repaired" and e.payload.get("job_ref") == str(link.recorded_ticket_id)
    )
    await _write(
        session,
        ctx,
        source,
        type="correction",
        payload={"reason": "moved", "corrects": str(original.id)},
        truth_label="reported",
        by_type="system",
        by_id=None,
        occurred_at=now,
        now=now,
    )
    source.status = "retired"
    await repo.revoke_all(session, source.id, now)
    await _write(
        session,
        ctx,
        target,
        type="repaired",
        payload=dict(original.payload),
        truth_label=original.truth_label,
        by_type=original.recorded_by_type,
        by_id=original.recorded_by_id,
        occurred_at=original.occurred_at,
        now=now,
    )


async def record_repair(
    session: AsyncSession,
    ctx: DevicesContext,
    facts: RepairFacts,
    *,
    owner_user_id: UUID | None,
    now: datetime,
) -> Device:
    """Closing a ticket writes a service event (S7-04). Safe to run any number of times. Without
    a chosen device one is opened from the repair, for the customer to describe or merge."""
    async with system_context(session):
        done = await repo.repair_by_ticket(session, facts.ticket_id)
        if done is not None:
            found = await repo.device(session, done.device_id)
            assert found is not None
            return found
        link = await repo.repair_by_request(session, facts.request_id)
        device = None
        if link is not None:
            device = await repo.device(session, link.device_id, lock=True)
            if device is not None and device.status != "active":
                device = None
        if device is None:
            device = Device(
                id=uuid7(),
                public_code=new_public_code(),
                category_id=facts.category_id,
                status="active",
                provisional=True,
                public_history=True,
                chain_seq=0,
            )
            session.add(device)
            await session.flush()
            session.add(
                DeviceOwnership(
                    id=uuid7(),
                    device_id=device.id,
                    owner_ref=facts.customer_ref,
                    owner_user_id=owner_user_id,
                    source="repair",
                    valid_from=now,
                    currency="RWF",
                )
            )
        if link is None:
            link = DeviceRepair(
                id=uuid7(),
                request_id=facts.request_id,
                device_id=device.id,
                owner_ref=facts.customer_ref,
            )
            session.add(link)
        link.device_id = device.id
        link.business_ref = facts.business_id
        link.recorded_ticket_id = facts.ticket_id
        await session.flush()
        verified = pure.shop_is_verified(facts.shop_tier)
        await _write(
            session,
            ctx,
            device,
            type="repaired",
            payload={
                "job_ref": str(facts.ticket_id),
                "shop_verified": verified,
                "customer_confirmed": facts.customer_confirmed,
                "evidence_photos": facts.evidence_photos,
                "warranty_days": facts.warranty_days,
            },
            truth_label="inspected" if verified else "reported",
            by_type="business",
            by_id=facts.business_id,
            occurred_at=facts.collected_at,
            now=now,
        )
    return device


async def record_group_repair(
    session: AsyncSession,
    ctx: DevicesContext,
    *,
    device_id: UUID,
    job_ref: UUID,
    business_id: UUID,
    shop_tier: str,
    warranty_days: int,
    confirmed: bool,
    occurred_at: datetime,
    now: datetime,
) -> bool:
    """Work a shop did under a group quote (S21), written once the holder confirmed it or the
    time to object ran out. The caller makes sure each job is written once."""
    async with system_context(session):
        device = await repo.device(session, device_id, lock=True)
        if device is None or device.status == "retired":
            return False
        verified = pure.shop_is_verified(shop_tier)
        await _write(
            session,
            ctx,
            device,
            type="repaired",
            payload={
                "job_ref": str(job_ref),
                "shop_verified": verified,
                "customer_confirmed": confirmed,
                "evidence_photos": 0,
                "warranty_days": warranty_days,
            },
            truth_label="inspected" if verified else "reported",
            by_type="business",
            by_id=business_id,
            occurred_at=occurred_at,
            now=now,
        )
    return True


async def record_inspection(
    session: AsyncSession,
    ctx: DevicesContext,
    *,
    device_id: UUID,
    inspector_user_id: UUID,
    inspector_code: str,
    report_code: str,
    grade: str,
    result: str,
    now: datetime,
) -> bool:
    """An independent Cheki inspection (S22) the holder asked for. No personal data travels."""
    async with system_context(session):
        device = await repo.device(session, device_id, lock=True)
        if device is None or device.status == "retired":
            return False
        await _write(
            session,
            ctx,
            device,
            type="inspected",
            payload={
                "independent": True,
                "inspector_code": inspector_code,
                "report_code": report_code,
                "grade": grade,
                "result": result,
            },
            truth_label="inspected",
            by_type="user",
            by_id=inspector_user_id,
            occurred_at=now,
            now=now,
        )
    return True


async def register_of(
    session: AsyncSession, owner_ref: str
) -> list[tuple[Device, DeviceOwnership]]:
    """Everything an organisation holds now, disposed ones included. Never more than its cap."""
    async with system_context(session):
        return await repo.owned(session, owner_ref, before=None, limit=5000)


async def models_of(
    session: AsyncSession, ids: list[UUID]
) -> dict[UUID, tuple[str | None, str | None]]:
    """(brand, model) of each device. No identifiers."""
    async with system_context(session):
        rows = await repo.devices_by_id(session, list(set(ids)))
    return {d.id: (d.brand, d.model_name) for d in rows}


async def categories_of(session: AsyncSession, ids: list[UUID]) -> dict[UUID, UUID]:
    async with system_context(session):
        rows = await repo.devices_by_id(session, list(set(ids)))
    return {d.id: d.category_id for d in rows}


async def standing_repairs(
    session: AsyncSession, device_ids: list[UUID]
) -> list[tuple[UUID, datetime, int]]:
    """(device, when, warranty days) for shop repairs no correction has withdrawn."""
    if not device_ids:
        return []
    async with system_context(session):
        events = await _standing_repairs(session, subject_ids=device_ids)
    return [
        (e.subject_id, e.occurred_at, int(str(e.payload.get("warranty_days") or 0))) for e in events
    ]


# --- shops -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ShopAccess:
    device: Device
    can_record: bool


async def requests_about(session: AsyncSession, device_id: UUID) -> list[UUID]:
    """Service requests the owners said are about this device."""
    async with system_context(session):
        return await repo.request_ids(session, device_id)


async def shop_access(
    session: AsyncSession,
    *,
    business_id: UUID,
    device_id: UUID,
    has_job: bool,
    now: datetime,
) -> ShopAccess:
    """A shop sees a Passport while it has had the job or holds an owner's grant; it may write if
    it has had the job, or the grant includes history. `has_job`: one of the shop's own repairs
    (not cancelled) is linked to the device."""
    async with system_context(session):
        device = await repo.device(session, device_id)
        if device is None or device.status == "retired":
            raise NotFound("device.not_found")
        worked = has_job or await repo.business_has_repair(session, business_id, device.id)
        grants = await repo.live_business_grants(session, business_id, now, device.id)
    if not (worked or grants):
        raise NotFound("device.not_found")
    writable = worked or any("history" in g.scope for g in grants)
    return ShopAccess(device=device, can_record=device.status == "active" and writable)


async def record_shop_event(
    session: AsyncSession,
    ctx: DevicesContext,
    *,
    access: ShopAccess,
    business_id: UUID,
    shop_tier: str,
    type: str,
    component: str,
    part_grade: str | None,
    outcome: str | None,
    now: datetime,
) -> PassportEvent:
    if not access.can_record:
        raise AppError("device.cannot_record", status=403, title="You can read this, not add to it")
    if (type == "part_replaced") != (part_grade is not None):
        raise AppError("device.part_grade", status=422, title="A replaced part needs its grade")
    if (type == "inspected") != (outcome is not None):
        raise AppError("device.outcome", status=422, title="An inspection needs its result")
    payload: dict[str, Any] = {
        "component": component,
        "shop_verified": pure.shop_is_verified(shop_tier),
    }
    if part_grade:
        payload["part_grade"] = part_grade
    if outcome:
        payload["outcome"] = outcome
    async with system_context(session):
        device = await repo.device(session, access.device.id, lock=True)
        assert device is not None
        return await _write(
            session,
            ctx,
            device,
            type=type,
            payload=payload,
            truth_label="inspected" if pure.shop_is_verified(shop_tier) else "reported",
            by_type="business",
            by_id=business_id,
            occurred_at=now,
            now=now,
        )


async def correct_shop_event(
    session: AsyncSession,
    ctx: DevicesContext,
    *,
    device_id: UUID,
    business_id: UUID,
    event_id: UUID,
    reason: str,
    now: datetime,
) -> PassportEvent:
    """A shop withdraws something it wrote. The original stays, marked as corrected."""
    async with system_context(session):
        device = await repo.device(session, device_id, lock=True)
        if device is None:
            raise NotFound("device.not_found")
        events = await passport.history(session, device.id)
        target = next((e for e in events if e.id == event_id), None)
        if (
            target is None
            or target.recorded_by_type != "business"
            or target.recorded_by_id != business_id
        ):
            raise NotFound("device.event_not_found")
        if target.type == "correction" or any(
            e.type == "correction" and e.payload.get("corrects") == str(event_id) for e in events
        ):
            raise Conflict("device.already_corrected")
        return await _write(
            session,
            ctx,
            device,
            type="correction",
            payload={"reason": reason, "corrects": str(event_id)},
            truth_label="reported",
            by_type="business",
            by_id=business_id,
            occurred_at=now,
            now=now,
        )


async def shared_with_business(
    session: AsyncSession, business_id: UUID, *, now: datetime
) -> list[tuple[Device, ShareGrant]]:
    async with system_context(session):
        out: list[tuple[Device, ShareGrant]] = []
        seen: set[UUID] = set()
        for g in await repo.live_business_grants(session, business_id, now):
            device = await repo.device(session, g.device_id)
            if device is None or device.status == "retired" or device.id in seen:
                continue
            seen.add(device.id)
            out.append((device, g))
    return out


# --- public page and grants --------------------------------------------------------------------


async def public_by_code(
    session: AsyncSession, raw_code: str
) -> tuple[Device, DeviceOwnership | None]:
    code = normalise_public_code(raw_code)
    async with system_context(session):
        device = await repo.device_by_code(session, code) if code else None
        if device is None or device.status == "retired":
            raise NotFound("device.not_found")
        ownership = await repo.current_ownership(session, device.id)
    return device, ownership


def _digest(value: str) -> bytes:
    return hashlib.sha256(value.encode()).digest()


async def create_grant(
    session: AsyncSession,
    ctx: DevicesContext,
    *,
    owner_ref: str,
    device_id: UUID,
    scope: list[str],
    days: int,
    business_id: UUID | None,
    now: datetime,
) -> tuple[ShareGrant, str | None]:
    """A link (the token is returned once; only its hash is kept) or a named shop."""
    device, _ = await get_mine(session, owner_ref, device_id)
    _active(device)
    if days > ctx.settings.share_grant_max_days:
        raise AppError("device.share_too_long", status=422, title="Choose a shorter time")
    existing = await repo.grants(session, device_id, owner_ref)
    if sum(1 for g in existing if grant_active(g, now)) >= 10:
        raise AppError("device.too_many_shares", status=422, title="Stop an old share first")
    token = None if business_id else new_public_code() + new_public_code()
    grant = ShareGrant(
        id=uuid7(),
        device_id=device_id,
        owner_ref=owner_ref,
        grantee_type="business" if business_id else "link",
        grantee_id=business_id,
        token_hash=_digest(token) if token else None,
        scope=sorted(set(scope)),
        created_at=now,
        expires_at=now + timedelta(days=days),
    )
    session.add(grant)
    await session.flush()
    return grant, token


def grant_active(grant: ShareGrant, now: datetime) -> bool:
    return grant.revoked_at is None and grant.expires_at > now


async def grants_of(session: AsyncSession, owner_ref: str, device_id: UUID) -> list[ShareGrant]:
    await get_mine(session, owner_ref, device_id)
    return await repo.grants(session, device_id, owner_ref)


async def revoke_grant(
    session: AsyncSession, *, owner_ref: str, device_id: UUID, grant_id: UUID, now: datetime
) -> None:
    await get_mine(session, owner_ref, device_id)
    grant = await repo.grant(session, grant_id)
    if grant is None or grant.owner_ref != owner_ref or grant.device_id != device_id:
        raise NotFound("device.share_not_found")
    grant.revoked_at = grant.revoked_at or now
    await session.flush()


async def open_link(
    session: AsyncSession, token: str, *, now: datetime
) -> tuple[Device, DeviceOwnership | None, ShareGrant]:
    async with system_context(session):
        grant = await repo.grant_by_token(session, _digest(token.strip().upper()))
        if grant is None or not grant_active(grant, now):
            raise NotFound("device.share_not_found")
        device = await repo.device(session, grant.device_id)
        if device is None or device.status == "retired":
            raise NotFound("device.share_not_found")
        grant.last_viewed_at = now
        ownership = await repo.current_ownership(session, device.id)
        await session.flush()
    return device, ownership, grant


@dataclass(frozen=True)
class Holding:
    owner_ref: str | None
    active: bool
    transfer_pending: bool
    public_code: str
    public_history: bool


async def holdings(session: AsyncSession, ids: list[UUID], *, now: datetime) -> dict[UUID, Holding]:
    """For other modules that show a linked device: who holds each one now. No identifiers."""
    out: dict[UUID, Holding] = {}
    async with system_context(session):
        for device_id in set(ids):
            device = await repo.device(session, device_id)
            if device is None:
                continue
            ownership = await repo.current_ownership(session, device_id)
            transfer = await repo.open_transfer(session, device_id)
            out[device_id] = Holding(
                owner_ref=ownership.owner_ref if ownership else None,
                active=device.status == "active",
                transfer_pending=transfer is not None and transfer.expires_at > now,
                public_code=device.public_code,
                public_history=device.public_history,
            )
    return out


async def accepted_transfers(session: AsyncSession, ids: list[UUID]) -> set[UUID]:
    """Which of these hand-overs the next owner has taken up."""
    async with system_context(session):
        return await repo.accepted_transfers(session, ids)


# --- transfer ----------------------------------------------------------------------------------


async def start_transfer(
    session: AsyncSession,
    ctx: DevicesContext,
    *,
    owner_ref: str,
    device_id: UUID,
    now: datetime,
) -> tuple[DeviceTransfer, str]:
    """A new code replaces any earlier one."""
    device, _ = await get_mine(session, owner_ref, device_id, lock=True)
    _active(device)
    async with system_context(session):
        earlier = await repo.open_transfer(session, device.id)
        if earlier:
            earlier.cancelled_at = now
            await session.flush()
        code = new_public_code()
        transfer = DeviceTransfer(
            id=uuid7(),
            device_id=device.id,
            owner_ref=owner_ref,
            code_hash=_digest(code),
            created_at=now,
            expires_at=now + timedelta(hours=ctx.settings.device_transfer_ttl_hours),
        )
        session.add(transfer)
        await session.flush()
    return transfer, code


async def transfer_matches(
    session: AsyncSession, transfer_id: UUID, code: str, *, now: datetime
) -> bool:
    """Is `code` the live one for this hand-over? Lets a flow refuse a code for another device."""
    normal = normalise_public_code(code)
    async with system_context(session):
        found = await repo.transfer_by_code(session, _digest(normal)) if normal else None
    return (
        found is not None
        and found.id == transfer_id
        and found.cancelled_at is None
        and found.accepted_at is None
        and found.expires_at > now
    )


async def pending_transfer(
    session: AsyncSession, owner_ref: str, device_id: UUID, *, now: datetime
) -> DeviceTransfer | None:
    found = await repo.open_transfer(session, device_id)
    if found is None or found.owner_ref != owner_ref or found.expires_at <= now:
        return None
    return found


async def cancel_transfer(
    session: AsyncSession, *, owner_ref: str, device_id: UUID, now: datetime
) -> None:
    await get_mine(session, owner_ref, device_id)
    found = await repo.open_transfer(session, device_id)
    if found is not None and found.owner_ref == owner_ref:
        found.cancelled_at = now
        await session.flush()


async def accept_transfer(
    session: AsyncSession,
    ctx: DevicesContext,
    *,
    owner_ref: str,
    user_id: UUID,
    code: str,
    now: datetime,
    organisation: bool = False,
) -> Device:
    """The next owner takes the device and its signed history, and nothing personal."""
    normal = normalise_public_code(code)
    async with system_context(session):
        transfer = await repo.transfer_by_code(session, _digest(normal)) if normal else None
        if (
            transfer is None
            or transfer.cancelled_at is not None
            or transfer.accepted_at is not None
            or transfer.expires_at <= now
        ):
            raise NotFound("device.transfer_not_found")
        if transfer.owner_ref == owner_ref:
            raise Conflict("device.transfer_own")
        device = await repo.device(session, transfer.device_id, lock=True)
        previous = await repo.current_ownership(session, transfer.device_id)
        if device is None or device.status != "active" or previous is None:
            raise NotFound("device.transfer_not_found")
        if previous.owner_ref != transfer.owner_ref:
            raise NotFound("device.transfer_not_found")
        previous.valid_to = now
        await session.flush()
        session.add(
            DeviceOwnership(
                id=uuid7(),
                device_id=device.id,
                owner_ref=owner_ref,
                owner_user_id=None if organisation else user_id,
                source="transfer",
                valid_from=now,
                currency="RWF",
            )
        )
        transfer.accepted_at = now
        await repo.revoke_all(session, device.id, now)
        device.provisional = False
        await _write(
            session,
            ctx,
            device,
            type="transferred",
            payload={},
            truth_label="reported",
            by_type="user",
            by_id=user_id,
            occurred_at=now,
            now=now,
        )
    return device


# --- sign-in merge, integrity, numbers ---------------------------------------------------------


async def claim_guest_devices(
    session: AsyncSession, *, guest_ref: str, user_ref: str, user_id: UUID
) -> int:
    """Devices opened from repairs made as a guest follow the phone into the account."""
    async with system_context(session):
        return await repo.claim(session, guest_ref=guest_ref, user_ref=user_ref, user_id=user_id)


async def verify_all(
    session: AsyncSession, ctx: DevicesContext, *, now: datetime
) -> tuple[int, int, list[dict[str, str]]]:
    """Every chain: (devices, events, failures). Records the run."""
    subjects = events = 0
    failed: list[dict[str, str]] = []
    after: UUID | None = None
    async with system_context(session):
        while page := await repo.chains_page(session, after, 200):
            for device in page:
                history = await passport.history(session, device.id)
                result = passport.check(
                    history, ctx.signer, head_seq=device.chain_seq, head_hash=device.chain_head
                )
                if not result.ok:
                    # An event may have been appended between the two reads: look again, locked.
                    locked = await repo.device(session, device.id, lock=True)
                    assert locked is not None
                    history = await passport.history(session, device.id)
                    result = passport.check(
                        history, ctx.signer, head_seq=locked.chain_seq, head_hash=locked.chain_head
                    )
                subjects += 1
                events += len(history)
                if not result.ok:
                    failed.append({"device_id": str(device.id), "problem": result.problem or ""})
            after = page[-1].id
        await passport.record_run(
            session,
            started_at=now,
            finished_at=now,
            subjects=subjects,
            events=events,
            failed=failed,
        )
    return subjects, events, failed


async def verification_due(session: AsyncSession, *, now: datetime) -> bool:
    async with system_context(session):
        last = await passport.latest_run(session)
    return last is None or now - last.started_at >= timedelta(hours=24)


async def integrity(session: AsyncSession) -> dict[str, Any]:
    async with system_context(session):
        run = await passport.latest_run(session)
        counts = await repo.stats(session)
    return {
        "last_run_at": run.started_at if run else None,
        "subjects": run.subjects if run else 0,
        "events": run.events if run else 0,
        "failures": run.failures if run else 0,
        "failed": run.failed if run else [],
        **counts,
    }


# --- derived read models (S12) -----------------------------------------------------------------

REPAIR_TYPES = ("repaired", "part_replaced", "upgraded")


async def get_model(session: AsyncSession, model_id: UUID) -> DeviceModel:
    found = await repo.model(session, model_id)
    if found is None:
        raise NotFound("model.not_found")
    return found


async def add_model(
    session: AsyncSession, *, category_id: UUID, brand: str, name: str
) -> DeviceModel:
    """Curation only: the caller holds a curation permission and checked the category."""
    brand, name = " ".join(brand.split()), " ".join(name.split())
    async with system_context(session):
        if await repo.model_named(session, category_id, brand, name):
            raise Conflict("model.exists")
        row = DeviceModel(category_id=category_id, brand=brand, name=name, active=True)
        session.add(row)
        await session.flush()
    return row


async def models_by_id(session: AsyncSession, ids: list[UUID]) -> dict[UUID, DeviceModel]:
    return {m.id: m for m in await repo.models_by_id(session, ids)}


async def _standing_repairs(
    session: AsyncSession, *, subject_ids: list[UUID] | None = None, by: UUID | None = None
) -> list[PassportEvent]:
    """Shop-recorded repairs that no correction has withdrawn. Caller holds system context."""
    found = await passport.of_types(session, REPAIR_TYPES, subject_ids=subject_ids, recorded_by=by)
    fixes = await passport.of_types(
        session, ("correction",), subject_ids=list({e.subject_id for e in found})
    )
    withdrawn = {f.payload.get("corrects") for f in fixes}
    return [e for e in found if e.recorded_by_type == "business" and str(e.id) not in withdrawn]


async def model_repairs(session: AsyncSession, model_id: UUID) -> list[tuple[str, str | None]]:
    """(device, component) pairs for public statistics. The caller applies the threshold."""
    async with system_context(session):
        ids = await repo.ids_of_model(session, model_id)
        if not ids:
            return []
        events = await _standing_repairs(session, subject_ids=ids)
    return [
        (str(e.subject_id), str(c) if (c := e.payload.get("component")) else None) for e in events
    ]


async def repaired_devices(
    session: AsyncSession, *, owner_ref: str | None = None, business_id: UUID | None = None
) -> list[tuple[UUID, UUID]]:
    """(device, category) for devices with a standing shop repair: everyone's, one owner's
    current devices, or those one shop repaired."""
    async with system_context(session):
        ids = None
        if owner_ref is not None:
            ids = [d.id for d, _ in await repo.owned(session, owner_ref, before=None, limit=1000)]
            if not ids:
                return []
        events = await _standing_repairs(session, subject_ids=ids, by=business_id)
        devices = await repo.devices_by_id(session, list({e.subject_id for e in events}))
    return [(d.id, d.category_id) for d in devices]


@dataclass(frozen=True)
class CareHistory:
    device_id: UUID
    repairs: list[tuple[int, datetime, int]]
    last_check: tuple[int, datetime] | None


async def care_histories(session: AsyncSession, owner_ref: str) -> list[CareHistory]:
    """For each active device the person holds now: repair warranties and the last check."""
    out: list[CareHistory] = []
    async with system_context(session):
        for device, _ in await repo.owned(session, owner_ref, before=None, limit=1000):
            if device.status != "active":
                continue
            repairs = [
                (e.seq, e.occurred_at, int(str(e.payload.get("warranty_days") or 0)))
                for e in await _standing_repairs(session, subject_ids=[device.id])
            ]
            # A device created by a repair has no registration: the repair is then the last
            # time anyone looked at it.
            checks = await passport.of_types(
                session, ("registered", "assessed", *REPAIR_TYPES), subject_ids=[device.id]
            )
            last = (checks[-1].seq, checks[-1].occurred_at) if checks else None
            out.append(CareHistory(device.id, repairs, last))
    return out


async def held_devices(session: AsyncSession, owner_ref: str) -> dict[UUID, Device]:
    """Active devices the person holds now."""
    async with system_context(session):
        rows = await repo.owned(session, owner_ref, before=None, limit=1000)
    return {d.id: d for d, _ in rows if d.status == "active"}


# --- Stage 8 readiness (S24) ----------------------------------------------------------------------


@dataclass(frozen=True)
class ModelStatistics:
    devices: int
    verified_repairs: int
    publishable_models: int


async def model_statistics(session: AsyncSession, *, min_devices: int) -> ModelStatistics:
    """Counts only. A model is publishable when enough different devices of it have a repair
    recorded by a shop, so no figure can point back at one owner."""
    row = (
        await session.execute(
            text(
                "WITH repaired AS (SELECT DISTINCT d.id, d.model_id FROM devices d "
                "JOIN device_repairs r ON r.device_id = d.id "
                "WHERE r.recorded_ticket_id IS NOT NULL) "
                "SELECT (SELECT count(*) FROM devices) AS devices, "
                "(SELECT count(*) FROM device_repairs WHERE recorded_ticket_id IS NOT NULL) "
                "AS repairs, "
                "(SELECT count(*) FROM (SELECT model_id FROM repaired WHERE model_id IS NOT NULL "
                "GROUP BY model_id HAVING count(*) >= :k) m) AS models"
            ),
            {"k": min_devices},
        )
    ).one()
    return ModelStatistics(row.devices, row.repairs, row.models)
