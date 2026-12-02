import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import sign_in
from tests.identity.test_sessions import bearer

pytestmark = pytest.mark.db


async def test_purposes_are_public(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    r = await env.client.get("/v1/meta/consent-purposes")
    assert r.status_code == 200
    by = {p["purpose"]: p for p in r.json()}
    assert by["terms"]["required"] and by["privacy"]["required"]
    assert not by["marketing"]["required"] and by["marketing"]["version"] == 1


async def test_registration_consents_are_in_the_ledger_with_evidence(  # type: ignore[no-untyped-def]
    make_env, migrated: AsyncEngine
) -> None:
    env = await make_env()
    t = await sign_in(env)
    async with migrated.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "SELECT purpose, version, evidence->>'age_confirmed', revoked_at "
                    "FROM consents WHERE subject_user_id = :u ORDER BY purpose"
                ),
                {"u": t["user"]["id"]},
            )
        ).all()
    assert [(r[0], r[1], r[2]) for r in rows] == [("privacy", 1, "true"), ("terms", 1, "true")]


async def test_grant_and_withdraw_optional_consent(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    r = await env.client.put(
        "/v1/me/consents",
        json={"items": [{"purpose": "marketing", "version": 1, "granted": True}]},
        headers=bearer(t),
    )
    assert r.status_code == 200
    st = {c["purpose"]: c for c in r.json()}
    assert st["marketing"]["granted"] and st["marketing"]["up_to_date"]
    # idempotent
    r = await env.client.put(
        "/v1/me/consents",
        json={"items": [{"purpose": "marketing", "version": 1, "granted": True}]},
        headers=bearer(t),
    )
    assert r.status_code == 200
    r = await env.client.put(
        "/v1/me/consents",
        json={"items": [{"purpose": "marketing", "version": 1, "granted": False}]},
        headers=bearer(t),
    )
    assert {c["purpose"]: c for c in r.json()}["marketing"]["granted"] is False


async def test_required_consent_cannot_be_withdrawn_and_unknowns_rejected(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    r = await env.client.put(
        "/v1/me/consents",
        json={"items": [{"purpose": "terms", "version": 1, "granted": False}]},
        headers=bearer(t),
    )
    assert r.status_code == 422 and r.json()["code"] == "consent.required_cannot_revoke"
    r = await env.client.put(
        "/v1/me/consents",
        json={"items": [{"purpose": "telepathy", "version": 1}]},
        headers=bearer(t),
    )
    assert r.json()["code"] == "consent.unknown_purpose"
    r = await env.client.put(
        "/v1/me/consents",
        json={"items": [{"purpose": "marketing", "version": 7}]},
        headers=bearer(t),
    )
    assert r.status_code == 409 and r.json()["code"] == "consent.version_stale"


async def test_new_notice_version_reprompts_existing_users(  # type: ignore[no-untyped-def]
    make_env, migrated: AsyncEngine
) -> None:
    env = await make_env()
    t = await sign_in(env)
    assert (await env.client.get("/v1/me", headers=bearer(t))).json()["pending_consents"] == []
    async with migrated.begin() as conn:  # the migrator publishes terms v2
        await conn.execute(
            text(
                "INSERT INTO privacy_notice_versions (id, purpose, version, required, effective_from) "
                "VALUES (gen_random_uuid(), 'terms', 2, true, now() - interval '1 minute')"
            )
        )
    try:
        me = (await env.client.get("/v1/me", headers=bearer(t))).json()
        assert me["pending_consents"] == [{"purpose": "terms", "version": 2}]
        r = await env.client.put(
            "/v1/me/consents",
            json={"items": [{"purpose": "terms", "version": 1}]},
            headers=bearer(t),
        )
        assert r.json()["code"] == "consent.version_stale"
        r = await env.client.put(
            "/v1/me/consents",
            json={"items": [{"purpose": "terms", "version": 2}]},
            headers=bearer(t),
        )
        assert r.status_code == 200
        assert (await env.client.get("/v1/me", headers=bearer(t))).json()["pending_consents"] == []
        async with migrated.connect() as conn:  # v1 grant kept as history, revoked
            n = (
                await conn.execute(
                    text(
                        "SELECT count(*) FROM consents WHERE subject_user_id=:u AND purpose='terms'"
                    ),
                    {"u": t["user"]["id"]},
                )
            ).scalar_one()
        assert n == 2
    finally:
        async with migrated.begin() as conn:
            await conn.execute(text("DELETE FROM consents WHERE purpose='terms' AND version=2"))
            await conn.execute(
                text("DELETE FROM privacy_notice_versions WHERE purpose='terms' AND version=2")
            )


async def test_app_role_cannot_rewrite_history(make_env, migrated: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    """audit_log is append-only, consents are never deleted, notices are migrator-only."""
    import os

    from sqlalchemy.ext.asyncio import create_async_engine

    env = await make_env()
    await sign_in(env)
    app_engine = create_async_engine(os.environ["TEST_DATABASE_URL"])
    try:
        for stmt in (
            "UPDATE audit_log SET action = 'x'",
            "DELETE FROM audit_log",
            "DELETE FROM consents",
            "UPDATE privacy_notice_versions SET required = false",
        ):
            async with app_engine.connect() as conn:
                with pytest.raises(DBAPIError, match="permission denied"):
                    await conn.execute(text(stmt))
    finally:
        await app_engine.dispose()
