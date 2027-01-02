"""Periodic housekeeping: expiry, retention, outbox cleanup."""

from datetime import timedelta

import structlog
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import utcnow
from app.core.config import Settings, get_settings
from app.core.security import Hasher
from app.db.platform import OutboxEvent
from app.db.rls import system_context
from app.integrations.payments import build_payment_provider
from app.integrations.registry import build_channel_registry
from app.integrations.storage import build_storage
from app.modules.community import service as community
from app.modules.conversations import service as conversations
from app.modules.devices import service as devices
from app.modules.disputes import service as disputes
from app.modules.media import service as media
from app.modules.notifications import service as notifications
from app.modules.quotes import service as quotes
from app.modules.requests import service as requests
from app.modules.summaries import service as summaries
from app.modules.tickets import service as tickets
from app.modules.voice import service as voice
from app.workers import arrivals as arrival_sweeps
from app.workers import (
    billing,
    cheki,
    commission,
    data_rights,
    fleet,
    marketplace,
    part_orders,
    parts,
    passport_bridge,
    payouts,
    reconciliation,
    reminders,
    tradein,
)
from app.workers import holds as deposits
from app.workers import payments as collection
from app.workers import social as feed

log = structlog.get_logger()
KEEP_PROCESSED = timedelta(days=7)


async def sweep(
    sessions: async_sessionmaker[AsyncSession], settings: Settings | None = None
) -> None:
    settings = settings or get_settings()
    now = utcnow()
    media_ctx = media.MediaContext(
        settings=settings,
        storage=build_storage(settings, Hasher.from_settings(settings)),
        scanner=None,  # type: ignore[arg-type]  # sweeps never process uploads
    )
    async with sessions() as session, session.begin():
        expired, anonymised = await requests.sweep(session, now=now)
        quotes_expired = await quotes.sweep(session, now=now)
        tickets_closed = await tickets.sweep(session, now=now)
        photos = await conversations.redact_old(
            session, retention_days=settings.message_retention_days, now=now
        )
        await media.delete_assets(session, media_ctx, photos)
        await session.execute(
            delete(OutboxEvent).where(OutboxEvent.processed_at < now - KEEP_PROCESSED)
        )
    devices_ctx = devices.build_context(settings, media_ctx)
    async with sessions() as session, session.begin():
        escalated, closed_disputes = await disputes.sweep(session, now=now)
    async with sessions() as session, session.begin():
        summaries_written = await summaries.sweep(session, now=now)
    # Own transaction: erasing a person is all-or-nothing and must not roll housekeeping back.
    async with sessions() as session, session.begin():
        exports_expired, erased = await data_rights.run(
            session,
            hasher=Hasher.from_settings(settings),
            devices_ctx=devices_ctx,
            media_ctx=media_ctx,
            now=now,
        )
    # Separate transactions: a Passport problem must never roll the housekeeping back.
    async with sessions() as session, session.begin():
        backfilled = await passport_bridge.backfill(session, devices_ctx)
    async with sessions() as session, session.begin():
        if await devices.verification_due(session, now=now):
            subjects, events, failed = await devices.verify_all(session, devices_ctx, now=now)
            report = log.error if failed else log.info
            report("passport_verify", devices=subjects, events=events, failures=len(failed))
    # Reminders last and apart: a messaging problem must not undo anything above.
    hasher = Hasher.from_settings(settings)
    notify_ctx = notifications.NotificationContext(
        settings, hasher, build_channel_registry(settings)
    )
    async with sessions() as session, session.begin():
        await reminders.plan(session, now=now)
    async with sessions() as session, session.begin():
        reminded = await reminders.deliver(session, notify_ctx, now=now)
    # Before billing: an answer waiting at the provider must land before anything lapses.
    checked = await collection.poll(sessions, build_payment_provider(settings))
    log.info("payments_poll", **checked)
    provider = None if settings.psp_provider == "none" else settings.psp_provider
    log.info("deposits_sweep", looked_at=await deposits.sweep(sessions, settings, provider))
    async with sessions() as session, session.begin(), system_context(session):
        await reconciliation.report_books(session)
        await commission.report_audit(session, now=utcnow())
    async with sessions() as session, session.begin(), system_context(session):
        await collection.sweep(session, now=now)
    async with sessions() as session, session.begin(), system_context(session):
        billed = await billing.sweep(session, now=now)
    log.info("billing_sweep", **billed)
    async with sessions() as session, session.begin(), system_context(session):
        stale_suppliers = await parts.sweep(session, now=now)
    log.info("parts_sweep", suppliers_reminded=stale_suppliers)
    async with sessions() as session, session.begin(), system_context(session):
        lapsed = await part_orders.sweep(session, now=now)
    log.info("part_orders_sweep", events=lapsed)
    async with sessions() as session, session.begin(), system_context(session):
        quiet = await marketplace.sweep(session, now=now)
    async with sessions() as session, session.begin(), system_context(session):
        closed_trades = await tradein.sweep(session, now=now)
    log.info("trade_in_sweep", closed=closed_trades)
    async with sessions() as session, session.begin(), system_context(session):
        closed_fleet = await fleet.sweep(session, devices_ctx, now=now)
    log.info("fleet_sweep", closed=closed_fleet)
    async with sessions() as session, session.begin(), system_context(session):
        closed_cheki = await cheki.sweep(session, now=now)
    log.info("cheki_sweep", closed=closed_cheki)
    async with sessions() as session, session.begin():
        paid_run = await payouts.sweep(session, settings, now=now)
    log.info("agent_payouts_sweep", **paid_run)
    async with sessions() as session, session.begin(), system_context(session):
        forgotten = await voice.sweep(session, now=now)
    log.info("voice_sweep", deleted=forgotten)
    async with sessions() as session, session.begin():
        old_posts = await feed.sweep(session, media_ctx, settings, now=now)
    log.info("posts_sweep", deleted=old_posts)
    async with sessions() as session, session.begin():
        old_arrivals = await arrival_sweeps.sweep(session, media_ctx, settings, now=now)
    log.info("arrivals_sweep", deleted=old_arrivals)
    async with sessions() as session, session.begin():
        old_community, story_photos, overdue = await community.sweep(
            session,
            story_days=settings.story_retention_days,
            removed_days=settings.community_removed_retention_days,
            now=now,
        )
        await media.delete_assets(session, media_ctx, story_photos)
    log.info("community_sweep", deleted=old_community)
    if overdue:  # staff promised to look within a day
        log.warning("community_reports_overdue", count=overdue)
    log.info("marketplace_sweep", shops_reminded=quiet)
    log.info(
        "sweep_done",
        reminders_sent=reminded,
        expired=expired,
        anonymised=anonymised,
        quotes_expired=quotes_expired,
        tickets_closed=tickets_closed,
        message_photos_erased=len(photos),
        passport_backfilled=backfilled,
        disputes_escalated=escalated,
        disputes_closed=closed_disputes,
        summaries_written=summaries_written,
        exports_expired=exports_expired,
        accounts_erased=erased,
    )
