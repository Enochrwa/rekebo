"""The ASR scoring tool, and the data-rights gap closed for agent money (S23) and voice (S24)."""

from pathlib import Path

import pytest
from app.core import clock
from app.db.session import get_sessionmaker
from app.integrations.asr.sandbox import MARKER, SandboxAsr
from app.modules.privacy import service as privacy
from scripts.evaluate_asr import score, word_errors
from sqlalchemy import text

from tests.conftest import sign_in


def test_word_errors() -> None:
    assert word_errors("Telefone yamenetse!", "telefone yamenetse") == (0, 2)
    assert word_errors("a b c", "a x") == (2, 3)


async def test_scoring_a_manifest(tmp_path: Path) -> None:
    (tmp_path / "one.wav").write_bytes(MARKER + b"telefone yamenetse ekara i Gasabo")
    (tmp_path / "manifest.csv").write_text(
        "file,language,text,category,district\n"
        "one.wav,rw,telefone yamenetse ekara i Gasabo,smartphones,Gasabo\n"
    )
    result = await score(tmp_path / "manifest.csv", SandboxAsr())
    assert result == {
        "clips": 1, "failed": 0, "word_error_rate": 0.0,
        "category_accuracy": 1.0, "district_accuracy": 1.0,
    }  # fmt: skip


@pytest.mark.db
async def test_agent_money_is_exported_and_blocks_deletion(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    who = await sign_in(env)
    async with admin_engine.begin() as conn:
        user_id = (
            await conn.execute(
                text("SELECT user_id FROM user_identifiers WHERE value_normalised = :p"),
                {"p": who["phone"]},
            )
        ).scalar_one()
        await conn.execute(
            text(
                "INSERT INTO agent_payouts (id, agent_user_id, amount, currency, shops) "
                "VALUES (gen_random_uuid(), :u, 3000, 'RWF', 1)"
            ),
            {"u": user_id},
        )
    async with get_sessionmaker()() as session, session.begin():
        assert "agent_money_owed" in await privacy.blockers(session, user_id)
        bundle = await privacy.build_export(session, user_id, now=clock.utcnow())
        assert bundle["tables"]["agent_payouts"][0]["amount"] == 3000
        assert bundle["tables"]["voice_attempts"] == []
    async with admin_engine.begin() as conn:  # leave no payable row for other tests
        await conn.execute(
            text("DELETE FROM agent_payouts WHERE agent_user_id = :u"), {"u": user_id}
        )
