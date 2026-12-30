"""Runs the data-subject rights jobs (S8-05): build exports, expire them, carry out due erasures.

Kept in the worker layer because an erasure touches several modules (devices, media, privacy)
and must be one transaction per person: either the whole identity goes or none of it does.
"""

from datetime import datetime
from uuid import UUID

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import Hasher
from app.db.rls import system_context
from app.modules.devices import service as devices
from app.modules.inspections import service as inspections
from app.modules.media import service as media
from app.modules.privacy import service as privacy

log = structlog.get_logger()


async def erase_user(
    session: AsyncSession,
    *,
    hasher: Hasher,
    devices_ctx: devices.DevicesContext,
    media_ctx: media.MediaContext,
    user_id: UUID,
    now: datetime,
) -> dict[str, int]:
    ref = f"u:{user_id}"
    counts: dict[str, int] = {}
    async with system_context(session):
        rows = await session.execute(
            text(
                "SELECT DISTINCT o.device_id FROM device_ownerships o "
                "JOIN devices d ON d.id = o.device_id "
                "WHERE o.owner_ref = :r AND o.valid_to IS NULL AND d.status <> 'disposed'"
            ),
            {"r": ref},
        )
        device_ids = list(rows.scalars())
        for device_id in device_ids:
            await devices.dispose(
                session,
                devices_ctx,
                owner_ref=ref,
                user_id=user_id,
                device_id=device_id,
                reason="other",
                now=now,
            )
        counts["devices_closed"] = len(device_ids)
        # Read before erasure detaches the jobs from the person.
        async with system_context(session):
            report_photos = await inspections.photo_ids_of_requester(session, user_id)
        changed, files = await privacy.erase_rows(session, hasher, user_id, now=now)
        files = [*files, *report_photos]
        counts.update(changed)
        removed = 0
        for file_id in files:
            try:
                async with session.begin_nested():
                    await media.delete_assets(session, media_ctx, [file_id])
                removed += 1
            except Exception:  # a file that something still points at is kept, not fatal
                log.warning("erasure_file_kept", asset=str(file_id))
        counts["files_removed"] = removed
        counts["files_kept"] = len(files) - removed
    return counts


async def run(
    session: AsyncSession,
    *,
    hasher: Hasher,
    devices_ctx: devices.DevicesContext,
    media_ctx: media.MediaContext,
    now: datetime,
) -> tuple[int, int]:
    """Expire old exports and carry out erasures whose grace period is over. A person who has
    something open again (a new repair, say) is left pending until it is settled."""
    expired = await privacy.expire_exports(session, now=now)
    done = 0
    for request in await privacy.due_deletions(session, now):
        if await privacy.blockers(session, request.user_id):
            continue
        async with session.begin_nested():
            counts = await erase_user(
                session,
                hasher=hasher,
                devices_ctx=devices_ctx,
                media_ctx=media_ctx,
                user_id=request.user_id,
                now=now,
            )
            async with system_context(session):
                await privacy.finish_deletion(session, request, counts, now=now)
        done += 1
    return expired, done
