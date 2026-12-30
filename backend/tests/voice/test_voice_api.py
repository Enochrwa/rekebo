"""Sauti pilot over HTTP: consent, quota, privacy and the numbers staff see."""

import httpx
import pytest
from app.core.speech import AsrError
from app.integrations.asr import HttpAsr
from app.integrations.asr.sandbox import MARKER
from sqlalchemy import text

from tests.conftest import sign_in
from tests.s3 import staff_sign_in

ON = {"sauti_enabled": True, "asr_provider": "sandbox", "sauti_daily_limit": 3}
SAID = "Ekara ya telefone yanjye yamenetse, ndi i Gasabo, byihutirwa"


def _auth(tokens: dict) -> dict:  # type: ignore[type-arg]
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def _speak(env, tokens, words: str = SAID, kind: str = "audio/webm;codecs=opus"):  # type: ignore[no-untyped-def]
    return await env.client.post(
        "/v1/voice/requests/draft?language=rw",
        content=MARKER + words.encode(),
        headers={**_auth(tokens), "Content-Type": kind},
    )


async def _consent(env, tokens, granted: bool = True) -> None:  # type: ignore[no-untyped-def]
    r = await env.client.put(
        "/v1/me/consents",
        json={"items": [{"purpose": "voice_processing", "version": 1, "granted": granted}]},
        headers=_auth(tokens),
    )
    assert r.status_code == 200, r.text


@pytest.mark.db
async def test_voice_is_off_by_default(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    who = await sign_in(env)
    assert (await _speak(env, who)).status_code == 404
    status = await env.client.get("/v1/voice/status", headers=_auth(who))
    assert status.json()["enabled"] is False


@pytest.mark.db
async def test_speak_review_and_measure(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(**ON)
    who = await sign_in(env)

    refused = await _speak(env, who)
    assert refused.status_code == 403 and refused.json()["code"] == "voice.consent_needed"
    await _consent(env, who)
    assert (await _speak(env, who, kind="text/plain")).status_code == 415

    r = await _speak(env, who)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "ok" and body["transcript"] == SAID
    draft = body["draft"]
    assert draft["fault_code"] == "screen_broken" and draft["urgency"] == "today"
    assert draft["category_id"] and draft["district_id"]
    assert r.headers["cache-control"] == "no-store"

    url = f"/v1/voice/attempts/{body['attempt_id']}/outcome"
    other = await sign_in(env)
    assert (
        await env.client.post(url, json={"corrected": []}, headers=_auth(other))
    ).status_code == 404
    for corrected in (["fault"], []):  # the second answer changes nothing
        done = await env.client.post(url, json={"corrected": corrected}, headers=_auth(who))
        assert done.status_code == 204, done.text

    async with admin_engine.connect() as conn:
        row = (
            await conn.execute(
                text(
                    "SELECT to_jsonb(v)::text AS j, corrected FROM voice_attempts v WHERE id = :i"
                ),
                {"i": body["attempt_id"]},
            )
        ).one()
    assert row.corrected == ["fault"]
    assert "telefone" not in row.j  # no words are kept

    empty = await _speak(env, who, words="")
    assert empty.json()["status"] == "no_speech"
    await _speak(env, who)
    capped = await _speak(env, who)
    assert capped.status_code == 429 and capped.json()["code"] == "voice.daily_limit"

    await _consent(env, who, granted=False)
    assert (await _speak(env, who)).status_code == 403


@pytest.mark.db
async def test_staff_see_counts_only(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(**ON)
    person = await sign_in(env)
    for path in ("/v1/admin/voice/pilot", "/v1/admin/readiness"):
        assert (await env.client.get(path, headers=_auth(person))).status_code == 403
    staff = await staff_sign_in(env, admin_engine, "admin")
    pilot = await env.client.get("/v1/admin/voice/pilot", headers=_auth(staff))
    assert pilot.status_code == 200, pilot.text
    assert pilot.json()["verdict"] in ("collecting", "passing", "failing")
    ready = await env.client.get("/v1/admin/readiness", headers=_auth(staff))
    assert ready.status_code == 200, ready.text
    assert [g["code"] for g in ready.json()["gates"]] == [
        "devices", "verified_repairs", "publishable_models",
    ]  # fmt: skip


async def test_the_http_adapter_sends_only_sound_and_language() -> None:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"text": " muraho "})

    asr = HttpAsr(
        url="https://asr.test/v1/audio/transcriptions",
        api_key="k",
        model="m",
        timeout=1,
        transport=httpx.MockTransport(handle),
    )
    heard = await asr.transcribe(b"abc", content_type="audio/webm", language="rw")
    assert heard.text == "muraho"
    assert b'filename="clip.webm"' in seen[0].content and b"rw" in seen[0].content


@pytest.mark.parametrize("status,payload", [(500, {}), (200, {"nope": 1}), (200, {"text": 3})])
async def test_the_http_adapter_fails_closed(status, payload) -> None:  # type: ignore[no-untyped-def]
    asr = HttpAsr(
        url="https://asr.test/x",
        api_key=None,
        model="m",
        timeout=1,
        transport=httpx.MockTransport(lambda _: httpx.Response(status, json=payload)),
    )
    with pytest.raises(AsrError):
        await asr.transcribe(b"abc", content_type="audio/webm", language="rw")
