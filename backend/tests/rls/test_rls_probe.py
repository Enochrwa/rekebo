"""Proves the RLS mechanism and role design that every tenant table will rely on (ADR-0003).

Creates a throw-away table, enables FORCE RLS with the standard policy, and checks that
`rekebo_app` only sees rows for the business set via `app.business_id`.
Also: the CI guard that every table with a business_id column has RLS enabled.
"""

from uuid import UUID

import pytest
from app.db.rls import set_rls_context
from app.db.uuid7 import uuid7
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

pytestmark = pytest.mark.db

POLICY_SQL = """
CREATE TABLE rls_probe (id uuid PRIMARY KEY, business_id uuid NOT NULL, label text NOT NULL);
ALTER TABLE rls_probe ENABLE ROW LEVEL SECURITY;
ALTER TABLE rls_probe FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON rls_probe
  USING (business_id = nullif(current_setting('app.business_id', true), '')::uuid)
  WITH CHECK (business_id = nullif(current_setting('app.business_id', true), '')::uuid);
"""


async def test_rls_isolates_businesses(migrated: AsyncEngine, app_engine: AsyncEngine) -> None:
    biz_a, biz_b = uuid7(), uuid7()
    async with migrated.begin() as conn:
        await conn.execute(text("DROP TABLE IF EXISTS rls_probe"))
        for stmt in [s for s in POLICY_SQL.split(";") if s.strip()]:
            await conn.execute(text(stmt))
        await conn.execute(text("GRANT ALL ON rls_probe TO rekebo_app"))
    try:
        from sqlalchemy.ext.asyncio import AsyncSession

        async def insert_as(biz: UUID, label: str) -> None:
            async with AsyncSession(app_engine) as s, s.begin():
                await set_rls_context(s, business_id=biz)
                await s.execute(
                    text("INSERT INTO rls_probe VALUES (:i, :b, :l)"),
                    {"i": uuid7(), "b": biz, "l": label},
                )

        async def labels_as(biz: UUID | None) -> list[str]:
            async with AsyncSession(app_engine) as s, s.begin():
                await set_rls_context(s, business_id=biz)
                rows = await s.execute(text("SELECT label FROM rls_probe ORDER BY label"))
                return [r[0] for r in rows]

        await insert_as(biz_a, "a1")
        await insert_as(biz_b, "b1")
        assert await labels_as(biz_a) == ["a1"]
        assert await labels_as(biz_b) == ["b1"]
        assert await labels_as(None) == []  # no context ⇒ no rows (fail closed)

        # Writing a row for another business is rejected by WITH CHECK.
        with pytest.raises(Exception, match="row-level security"):
            await insert_as_wrong(app_engine, biz_a, biz_b)
    finally:
        async with migrated.begin() as conn:
            await conn.execute(text("DROP TABLE IF EXISTS rls_probe"))


async def insert_as_wrong(engine: AsyncEngine, ctx_biz: UUID, row_biz: UUID) -> None:
    from sqlalchemy.ext.asyncio import AsyncSession

    async with AsyncSession(engine) as s, s.begin():
        await set_rls_context(s, business_id=ctx_biz)
        await s.execute(
            text("INSERT INTO rls_probe VALUES (:i, :b, 'x')"), {"i": uuid7(), "b": row_biz}
        )


async def test_app_role_cannot_bypass_rls(migrated: AsyncEngine) -> None:
    async with migrated.connect() as conn:
        rows = await conn.execute(
            text("SELECT rolname, rolbypassrls, rolsuper FROM pg_roles WHERE rolname='rekebo_app'")
        )
        role = rows.one()
    assert role.rolbypassrls is False and role.rolsuper is False


async def test_every_business_table_has_forced_rls(migrated: AsyncEngine) -> None:
    """CI guard: a table with a business_id column must have RLS enabled AND forced."""
    sql = """
    SELECT c.relname FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace AND n.nspname = 'public'
    JOIN pg_attribute a ON a.attrelid = c.oid AND a.attname = 'business_id' AND NOT a.attisdropped
    WHERE c.relkind = 'r' AND NOT (c.relrowsecurity AND c.relforcerowsecurity)
    """
    async with migrated.connect() as conn:
        offenders = [r[0] for r in await conn.execute(text(sql))]
    assert offenders == [], f"business_id tables without forced RLS: {offenders}"
