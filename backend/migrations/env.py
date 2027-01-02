"""Alembic environment. Runs as the *migrator* role (owns the schema), never as rekebo_app."""

import asyncio
import os

# Import every module's models here so autogenerate sees them (one line per module).
import app.db.platform
import app.modules.arrivals.models
import app.modules.audit.models
import app.modules.billing.models
import app.modules.businesses.models
import app.modules.catalog.models
import app.modules.cityops.models
import app.modules.community.models
import app.modules.conversations.models
import app.modules.devices.models
import app.modules.disputes.models
import app.modules.fleet.models
import app.modules.geo.models
import app.modules.identity.models
import app.modules.inspections.models
import app.modules.intelligence.models
import app.modules.ledger.models
import app.modules.marketplace.models
import app.modules.media.models
import app.modules.notifications.models
import app.modules.parts.models
import app.modules.passport.models
import app.modules.payments.models
import app.modules.payments.models.commission
import app.modules.payments.models.holds
import app.modules.payouts.models
import app.modules.privacy.models
import app.modules.push.models
import app.modules.quotes.models
import app.modules.requests.models
import app.modules.reviews.models
import app.modules.search.models
import app.modules.social.models
import app.modules.summaries.models
import app.modules.technicians.models
import app.modules.tickets.models
import app.modules.voice.models  # noqa: F401
from alembic import context
from app.core.config import get_settings
from app.db.base import Base
from sqlalchemy.ext.asyncio import create_async_engine

config = context.config
target_metadata = Base.metadata


POSTGIS_SYSTEM_TABLES = {"spatial_ref_sys"}


def include_object(obj, name, type_, reflected, compare_to) -> bool:  # type: ignore[no-untyped-def]
    """Autogenerate must never touch extension-owned tables."""
    return not (type_ == "table" and reflected and name in POSTGIS_SYSTEM_TABLES)


def _url() -> str:
    return os.environ.get("ALEMBIC_DATABASE_URL") or get_settings().migrator_database_url


def run_migrations_offline() -> None:
    context.configure(
        url=_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


def _do_run(connection) -> None:  # type: ignore[no-untyped-def]
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    engine = create_async_engine(_url())
    async with engine.connect() as connection:
        await connection.run_sync(_do_run)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
