"""Cheki composition (S22): what can be inspected, who may inspect it, who hears what and what
the hourly sweep closes."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.db.rls import set_rls_context, system_context
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.devices import service as devices
from app.modules.inspections import service as cheki
from app.modules.marketplace import service as marketplace
from app.modules.notifications import service as notifications

NOTIFY_INSPECTORS = 15


def listing_fingerprint(row: object) -> str:
    """Changes when what was inspected is described differently (the S19 rule)."""
    return cheki.fingerprint(
        "listing",
        row.declared_checks,  # type: ignore[attr-defined]
        row.declared_grade,  # type: ignore[attr-defined]
        row.device_id,  # type: ignore[attr-defined]
    )


async def categories_for(session: AsyncSession, mine: list[UUID]) -> list[UUID]:
    """The inspector's kinds of device, broader and narrower."""
    wide = set(await catalog.with_ancestors(session, mine))
    for category_id in mine:
        wide.update(await catalog.with_descendants(session, category_id))
    return list(wide)


async def kind_of(session: AsyncSession, category_id: UUID) -> str:
    found = await catalog.get_categories(
        session, await catalog.with_ancestors(session, [category_id])
    )
    return cheki.checklist_kind([c.slug for c in found])


async def listing_subject(
    session: AsyncSession, listing_id: UUID, *, now: datetime
) -> cheki.Subject:
    row = await marketplace.public_one(session, listing_id, now=now)
    return cheki.Subject(
        "listing", row.id, row.device_id, row.category_id, row.title, listing_fingerprint(row)
    )


async def held_device(session: AsyncSession, user_id: UUID, device_id: UUID) -> Any:
    """The device if this person holds it now. Callers have their own right to ask."""
    async with system_context(session):
        device, _ = await devices.get_mine(session, f"u:{user_id}", device_id)
    return device


async def device_subject(session: AsyncSession, user_id: UUID, device_id: UUID) -> cheki.Subject:
    device = await held_device(session, user_id, device_id)
    title = " ".join(p for p in (device.brand, device.model_name) if p)
    if not title:
        found = await catalog.get_categories(session, [device.category_id])
        title = catalog.category_name(found[0], "en")
    return cheki.Subject(
        "device",
        None,
        device.id,
        device.category_id,
        title,
        cheki.fingerprint("device", device.id, f"u:{user_id}"),
    )


async def fingerprint_now(session: AsyncSession, job: object, *, now: datetime) -> str | None:
    """None when the subject is gone: listing removed, or the device changed hands."""
    if job.subject == "listing":  # type: ignore[attr-defined]
        if job.listing_id is None:  # type: ignore[attr-defined]
            return None
        found = await marketplace.listing_brief(session, job.listing_id, now=now)  # type: ignore[attr-defined]
        return listing_fingerprint(found[0]) if found else None
    if job.device_id is None or job.requester_user_id is None:  # type: ignore[attr-defined]
        return None
    try:
        return (await device_subject(session, job.requester_user_id, job.device_id)).fingerprint  # type: ignore[attr-defined]
    except NotFound:
        return None


async def listing_business(
    session: AsyncSession, listing_id: UUID, *, now: datetime
) -> UUID | None:
    found = await marketplace.listing_brief(session, listing_id, now=now)
    return found[0].business_id if found else None


async def conflicted(
    session: AsyncSession, user_id: UUID, job: object, *, caller: UUID, now: datetime
) -> bool:
    """An inspector never inspects their own request or their own shop's listing."""
    if job.requester_user_id == user_id:  # type: ignore[attr-defined]
        return True
    if job.listing_id is None:  # type: ignore[attr-defined]
        return False
    business_id = await listing_business(session, job.listing_id, now=now)  # type: ignore[attr-defined]
    if business_id is None:
        return False
    await set_rls_context(session, user_id=user_id)
    member = await businesses.get_membership(session, user_id=user_id, business_id=business_id)
    await set_rls_context(session, user_id=caller)
    return member is not None


async def tell(
    session: AsyncSession, user_id: UUID | None, kind: str, ref: UUID, *, dedupe: str
) -> None:
    """Only codes and ids travel."""
    if user_id is None:
        return
    async with system_context(session):
        await notifications.notify_in_app(
            session,
            user_id=user_id,
            kind=kind,
            params={"inspection_id": str(ref)},
            dedupe_key=f"{kind}:{dedupe}:{user_id}",
        )


async def announce(session: AsyncSession, job: object, *, caller: UUID, now: datetime) -> int:
    told = 0
    wide = set(await catalog.with_ancestors(session, [job.category_id]))  # type: ignore[attr-defined]
    wide.update(await catalog.with_descendants(session, job.category_id))  # type: ignore[attr-defined]
    for row in await cheki.candidates(session, job.district_id, now=now):  # type: ignore[attr-defined]
        if told >= NOTIFY_INSPECTORS:
            break
        if row.user_id is None or not wide & set(row.category_ids):
            continue
        if await conflicted(session, row.user_id, job, caller=caller, now=now):
            continue
        await tell(
            session,
            row.user_id,
            "cheki.inspector_job",
            job.id,  # type: ignore[attr-defined]
            dedupe=str(job.id),  # type: ignore[attr-defined]
        )
        told += 1
    return told


async def sweep(session: AsyncSession, *, now: datetime) -> int:
    """Requires the system context."""
    due = await cheki.sweep(session, now=now)
    found = await cheki.inspectors_by_id(session, [d.inspector_id for d in due if d.inspector_id])
    for item in due:
        job = item.job
        stamp = f"{job.id}:{now.date()}"
        if item.outcome == "expired":
            await tell(session, job.requester_user_id, "cheki.expired", job.id, dedupe=stamp)
            continue
        await tell(session, job.requester_user_id, "cheki.released", job.id, dedupe=stamp)
        inspector = found.get(item.inspector_id) if item.inspector_id else None
        if inspector:
            await tell(session, inspector.user_id, "cheki.inspector_lapsed", job.id, dedupe=stamp)
    for row in await cheki.expiring_certificates(session, now=now):
        assert row.certified_until is not None
        await tell(
            session,
            row.user_id,
            "cheki.inspector_expiring",
            row.id,
            dedupe=str(row.certified_until.date()),
        )
    return len(due)
