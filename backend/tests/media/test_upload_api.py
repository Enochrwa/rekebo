import io
import time

import pytest
from PIL import Image
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import auth, make_image, sign_in, upload

pytestmark = pytest.mark.db


async def _create(env, tokens, **over):  # type: ignore[no-untyped-def]
    body = {"purpose": "shop_photo", "content_type": "image/jpeg", "size_bytes": 1000, **over}
    return await env.client.post("/v1/media", json=body, headers=auth(tokens))


async def test_full_flow_publishes_sanitised_variants_and_removes_the_raw_upload(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    media = await upload(env, t, purpose="shop_cover", data=make_image((2400, 1600), gps=True))
    assert media["status"] == "ready" and (media["width"], media["height"]) == (2400, 1600)
    assert set(media["variants"]) == {"w480", "w960", "w1600", "og"}

    # The public URLs actually serve the sanitised files…
    r = await env.client.get(media["variants"]["w960"]["url"])
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
    img = Image.open(io.BytesIO(r.content))
    assert img.size == (960, 640) and not img.getexif()
    og = await env.client.get(media["variants"]["og"]["url"])
    assert not Image.open(io.BytesIO(og.content)).getexif().get_ifd(0x8825)  # GPS did not survive

    # …and the raw upload (which still had the GPS) is gone from storage.
    assert not env.storage.path("private", f"incoming/{media['id']}").exists()
    assert not list((env.storage.root / "public").rglob("incoming*"))


async def test_complete_is_idempotent_and_owner_only(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    a, b = await sign_in(env), await sign_in(env)
    media = await upload(env, a)
    again = await env.client.post(f"/v1/media/{media['id']}/complete", headers=auth(a))
    assert again.status_code == 200 and again.json()["variants"] == media["variants"]
    assert (
        await env.client.post(f"/v1/media/{media['id']}/complete", headers=auth(b))
    ).status_code == 404
    assert (await env.client.get(f"/v1/media/{media['id']}", headers=auth(b))).status_code == 404
    assert (await env.client.get(f"/v1/media/{media['id']}", headers=auth(a))).json()[
        "status"
    ] == "ready"
    assert (await env.client.post("/v1/media", json={})).status_code == 401


async def test_request_validation(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    assert (
        await _create(env, t, content_type="image/gif")
    ).status_code == 422  # not in the schema enum
    assert (await _create(env, t, purpose="avatar")).status_code == 422
    r = await _create(env, t, size_bytes=env.settings.media_max_upload_bytes + 1)
    assert r.status_code == 413 and r.json()["code"] == "media.too_large"
    assert (await _create(env, t, size_bytes=0)).status_code == 422


async def test_complete_before_upload_is_409_and_expired_is_410(
    make_env, migrated: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    created = (await _create(env, t)).json()
    r = await env.client.post(f"/v1/media/{created['id']}/complete", headers=auth(t))
    assert r.status_code == 409 and r.json()["code"] == "media.not_uploaded"
    async with migrated.begin() as conn:
        await conn.execute(
            text("UPDATE media_assets SET expires_at = now() - interval '1 minute' WHERE id = :i"),
            {"i": created["id"]},
        )
    r = await env.client.post(f"/v1/media/{created['id']}/complete", headers=auth(t))
    assert r.status_code == 410 and r.json()["code"] == "media.upload_expired"


@pytest.mark.parametrize(
    ("payload", "code", "status"),
    [
        (b"hello, I am a text file renamed .jpg", "media.invalid_image", 422),
        (
            b"\xff\xd8\xff\xe0" + b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE" + b"\x00" * 50,
            "media.malware",
            422,
        ),
    ],
)
async def test_bad_uploads_are_rejected_and_the_rejection_is_persisted(  # type: ignore[no-untyped-def]
    make_env, migrated: AsyncEngine, payload, code, status
) -> None:
    env = await make_env()
    t = await sign_in(env)
    created = (await _create(env, t, size_bytes=len(payload))).json()
    target = created["upload"]
    await env.client.put(target["url"], content=payload, headers=target["headers"])
    r = await env.client.post(f"/v1/media/{created['id']}/complete", headers=auth(t))
    assert (r.status_code, r.json()["code"]) == (status, code)
    # persisted despite the error response, raw bytes deleted, retry gives the same verdict
    async with migrated.connect() as conn:
        row = (
            await conn.execute(
                text("SELECT status, reject_reason FROM media_assets WHERE id = :i"),
                {"i": created["id"]},
            )
        ).one()
    assert tuple(row) == ("rejected", code)
    assert not env.storage.path("private", f"incoming/{created['id']}").exists()
    assert (await env.client.post(f"/v1/media/{created['id']}/complete", headers=auth(t))).json()[
        "code"
    ] == code


async def test_oversized_object_is_caught_at_completion(make_env) -> None:  # type: ignore[no-untyped-def]
    """Presigned PUT cannot enforce size on R2, so completion re-checks the real object."""
    env = await make_env(media_max_upload_bytes=20_000)
    t = await sign_in(env)
    created = (await _create(env, t, size_bytes=10_000)).json()
    big = make_image((1600, 1200))  # far over 20 kB
    assert len(big) > 20_000
    await env.storage.write(
        bucket="private", key=f"incoming/{created['id']}", data=big, content_type="image/jpeg"
    )
    r = await env.client.post(f"/v1/media/{created['id']}/complete", headers=auth(t))
    assert r.status_code == 413 and r.json()["code"] == "media.too_large"


async def test_private_purposes_never_get_a_public_url(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    media = await upload(env, t, purpose="request_photo")
    assert set(media["variants"]) == {"w480", "w1600"}
    url = media["variants"]["w480"]["url"]
    assert "/private/" in url and "sig=" in url
    assert (await env.client.get(url)).status_code == 200  # signed link works
    assert (await env.client.get(url.split("?")[0])).status_code == 403  # unsigned does not
    assert not list((env.storage.root / "public").rglob("*"))  # nothing leaked to the public bucket


async def test_signed_upload_urls_cannot_be_forged_or_oversized(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    t = await sign_in(env)
    created = (await _create(env, t, size_bytes=100)).json()
    url, hdr = created["upload"]["url"], created["upload"]["headers"]
    assert (
        await env.client.put(url.replace("incoming", "incomin_"), content=b"x", headers=hdr)
    ).status_code == 403
    assert (
        await env.client.put(url.replace("sig=", "sig=00"), content=b"x", headers=hdr)
    ).status_code == 403
    assert (await env.client.put(url, content=b"x" * 101, headers=hdr)).status_code == 413
    traversal = url.replace(f"incoming/{created['id']}", "incoming/../../etc/passwd")
    assert (await env.client.put(traversal, content=b"x", headers=hdr)).status_code in (
        403,
        404,
        422,
    )


async def test_too_many_pending_uploads(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(media_max_pending_per_user=2)
    t = await sign_in(env)
    assert (await _create(env, t)).status_code == 201
    assert (await _create(env, t)).status_code == 201
    r = await _create(env, t)
    assert r.status_code == 429 and r.json()["code"] == "media.too_many_pending"


async def test_purge_removes_abandoned_uploads(
    make_env, migrated: AsyncEngine, app_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    from app.core import clock
    from app.modules.media.service import purge_expired
    from sqlalchemy.ext.asyncio import AsyncSession

    env = await make_env()
    t = await sign_in(env)
    created = (await _create(env, t)).json()
    await env.storage.write(
        bucket="private", key=f"incoming/{created['id']}", data=b"abandoned", content_type="x"
    )
    async with migrated.begin() as conn:
        await conn.execute(
            text("UPDATE media_assets SET expires_at = now() - interval '25 hours' WHERE id = :i"),
            {"i": created["id"]},
        )
    async with AsyncSession(app_engine) as s, s.begin():
        n = await purge_expired(s, env_media_ctx(env), now=clock.utcnow())
    assert n >= 1 and not env.storage.path("private", f"incoming/{created['id']}").exists()
    _ = time


def env_media_ctx(env):  # type: ignore[no-untyped-def]
    from app.modules.media.service import MediaContext

    return MediaContext(settings=env.settings, storage=env.storage, scanner=None)  # type: ignore[arg-type]
