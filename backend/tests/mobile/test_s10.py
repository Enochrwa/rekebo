"""S10: shop mode in one call, resumable uploads, client-config flags."""

import pytest
from app.core.config import get_settings
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import Env, auth, create_shop, make_image, sign_in

pytestmark = pytest.mark.db


async def _create(env: Env, tokens: dict, size: int = 1000) -> dict:  # type: ignore[type-arg]
    r = await env.client.post(
        "/v1/media",
        json={"purpose": "request_photo", "content_type": "image/jpeg", "size_bytes": size},
        headers=auth(tokens),
    )
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


async def test_shop_mode_lists_only_my_shops_with_counts(make_env) -> None:  # type: ignore[no-untyped-def]
    env: Env = await make_env()
    owner, other = await sign_in(env), await sign_in(env)
    a = await create_shop(env, owner, name="Shop A")
    b = await create_shop(env, owner, name="Shop B")
    await create_shop(env, other, name="Not mine")

    r = await env.client.get("/v1/me/shop-mode", headers=auth(owner))
    assert r.status_code == 200, r.text
    body = r.json()
    assert {s["id"] for s in body["shops"]} == {a["id"], b["id"]}
    assert body["totals"]["shops"] == 2
    for s in body["shops"]:
        assert s["role"] == "owner"
        if s["status"] == "active":
            assert s["counts"]["new_requests"] == 0 and s["needs_attention"] == 0
        else:
            assert s["counts"] is None and s["needs_attention"] == 0
    assert body["totals"]["needs_attention"] == 0

    # Someone with no shop gets an empty list, never someone else's data.
    stranger = await sign_in(env)
    empty = (await env.client.get("/v1/me/shop-mode", headers=auth(stranger))).json()
    assert empty["shops"] == [] and empty["totals"]["shops"] == 0
    assert (await env.client.get("/v1/me/shop-mode")).status_code == 401


async def test_upload_target_resumes_an_unfinished_upload(make_env) -> None:  # type: ignore[no-untyped-def]
    env: Env = await make_env()
    t = await sign_in(env)
    data = make_image((800, 600))
    created = await _create(env, t, len(data))

    # The app was closed after `create`: ask again for a target for the SAME asset.
    again = await env.client.post(f"/v1/media/{created['id']}/upload-target", headers=auth(t))
    assert again.status_code == 200, again.text
    target = again.json()
    assert target["id"] == created["id"] and target["upload"]["method"] == "PUT"

    # Nothing was written yet: complete says so, and does not reject the asset.
    r = await env.client.post(f"/v1/media/{created['id']}/complete", headers=auth(t))
    assert r.status_code == 409 and r.json()["code"] == "media.not_uploaded"

    # Write the bytes to the NEW target, then finish: the asset becomes ready.
    path = target["upload"]["url"]
    put = await env.client.put(path, content=data, headers=target["upload"]["headers"])
    assert put.status_code in (200, 204), put.text
    # (the declared size is only checked at completion against the hard cap)
    done = await env.client.post(f"/v1/media/{created['id']}/complete", headers=auth(t))
    assert done.status_code == 200 and done.json()["status"] == "ready"

    # A finished upload cannot be re-opened.
    late = await env.client.post(f"/v1/media/{created['id']}/upload-target", headers=auth(t))
    assert late.status_code == 409 and late.json()["code"] == "media.not_pending"


async def test_upload_target_is_owner_only_and_expires(make_env, migrated: AsyncEngine) -> None:  # type: ignore[no-untyped-def]
    env: Env = await make_env()
    a, b = await sign_in(env), await sign_in(env)
    created = await _create(env, a)
    stolen = await env.client.post(f"/v1/media/{created['id']}/upload-target", headers=auth(b))
    assert stolen.status_code == 404
    assert (await env.client.post(f"/v1/media/{created['id']}/upload-target")).status_code == 401

    async with migrated.begin() as conn:
        await conn.execute(
            text("UPDATE media_assets SET expires_at = now() - interval '1 minute' WHERE id = :i"),
            {"i": created["id"]},
        )
    gone = await env.client.post(f"/v1/media/{created['id']}/upload-target", headers=auth(a))
    assert gone.status_code == 410 and gone.json()["code"] == "media.upload_expired"


async def test_client_config_has_s10_flags_and_latest_version(make_env, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("LATEST_MOBILE_VERSION", "1.4.0")
    get_settings.cache_clear()
    try:
        env: Env = await make_env()
        cfg = (await env.client.get("/v1/meta/client-config")).json()
        assert cfg["flags"]["shop_mode"] is True and cfg["flags"]["resumable_uploads"] is True
        assert cfg["latest_version"]["mobile"] == "1.4.0"
    finally:
        get_settings.cache_clear()
