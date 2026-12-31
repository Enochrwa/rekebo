"""S25-02: the models and the migrations describe the same schema.

Without this, `alembic revision --autogenerate` proposes dropping whatever a model forgot to
declare (it once offered to drop the commission tables)."""

import asyncio
import os

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

pytestmark = pytest.mark.db


async def test_alembic_check_finds_nothing_to_change(migrated: AsyncEngine) -> None:
    env = {**os.environ, "ALEMBIC_DATABASE_URL": os.environ["TEST_MIGRATOR_DATABASE_URL"]}
    proc = await asyncio.create_subprocess_exec(
        "alembic",
        "check",
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    out, _ = await proc.communicate()
    assert proc.returncode == 0, out.decode()[-4000:]
