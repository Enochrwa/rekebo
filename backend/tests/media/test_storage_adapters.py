from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from app.core.storage import StorageObjectMissing, StorageObjectTooLarge
from app.integrations.storage.local import LocalStorage
from app.integrations.storage.s3 import S3Storage, build_s3_client
from botocore.exceptions import ClientError
from botocore.stub import Stubber


def _local(tmp_path: Path) -> LocalStorage:
    return LocalStorage(tmp_path, api_public_url="http://api.test", signing_key=b"k" * 32)


async def test_local_roundtrip_and_limits(tmp_path: Path) -> None:
    s = _local(tmp_path)
    await s.write(bucket="public", key="m/a/w480.webp", data=b"abc", content_type="image/webp")
    assert await s.read(bucket="public", key="m/a/w480.webp", max_bytes=10) == b"abc"
    with pytest.raises(StorageObjectTooLarge):
        await s.read(bucket="public", key="m/a/w480.webp", max_bytes=2)
    await s.delete(bucket="public", key="m/a/w480.webp")
    with pytest.raises(StorageObjectMissing):
        await s.read(bucket="public", key="m/a/w480.webp", max_bytes=10)
    assert s.public_url("m/a/w480.webp") == "http://api.test/v1/dev-storage/public/m/a/w480.webp"


def test_local_blocks_path_traversal(tmp_path: Path) -> None:
    s = _local(tmp_path)
    for bad in ("../x", "a/../../x", "/etc/passwd"):
        with pytest.raises(ValueError):
            s.path("private", bad)
    with pytest.raises(ValueError):
        s.path("other-bucket", "x")


async def test_local_signatures_bind_method_key_expiry_and_size(tmp_path: Path) -> None:
    s = _local(tmp_path)
    up = await s.presign_upload(
        bucket="private", key="incoming/1", content_type="image/jpeg", size_bytes=50, expires_in=60
    )
    q = {k: v[0] for k, v in parse_qs(urlparse(up.url).query).items()}
    assert up.method == "PUT" and up.headers == {"Content-Type": "image/jpeg"}
    ok = s.verify("PUT", "private", "incoming/1", int(q["exp"]), int(q["max"]), q["sig"])
    assert ok
    assert not s.verify(
        "GET", "private", "incoming/1", int(q["exp"]), int(q["max"]), q["sig"]
    )  # method bound
    assert not s.verify(
        "PUT", "private", "incoming/2", int(q["exp"]), int(q["max"]), q["sig"]
    )  # key bound
    assert not s.verify("PUT", "private", "incoming/1", int(q["exp"]), 5000, q["sig"])  # size bound
    assert not s.verify(
        "PUT", "private", "incoming/1", 1, int(q["max"]), q["sig"]
    )  # expired/forged exp


def _s3() -> tuple[S3Storage, object, Stubber]:
    client = build_s3_client(
        endpoint_url="https://acc.r2.cloudflarestorage.com",
        region="auto",
        access_key_id="AKIATEST",
        secret_access_key="secret",
    )
    stub = Stubber(client)
    return (
        S3Storage(
            client,
            public_bucket="pub",
            private_bucket="priv",
            public_base_url="https://cdn.rekebo.test/",
        ),
        client,
        stub,
    )


async def test_s3_presigned_put_signs_type_and_length_and_never_touches_network() -> None:
    s3, _, _ = _s3()
    up = await s3.presign_upload(
        bucket="private",
        key="incoming/abc",
        content_type="image/jpeg",
        size_bytes=1234,
        expires_in=600,
    )
    u = urlparse(up.url)
    assert u.hostname == "acc.r2.cloudflarestorage.com" and u.path == "/priv/incoming/abc"
    q = parse_qs(u.query)
    assert (
        q["X-Amz-Expires"] == ["600"]
        and "X-Amz-Signature" in q
        and "AKIATEST" in q["X-Amz-Credential"][0]
    )
    assert up.method == "PUT" and up.headers == {"Content-Type": "image/jpeg"}
    assert s3.public_url("m/x/w480.webp") == "https://cdn.rekebo.test/m/x/w480.webp"
    dl = await s3.presign_download(bucket="private", key="m/x/w480.webp", expires_in=300)
    assert "/priv/m/x/w480.webp" in dl and "X-Amz-Signature" in dl


async def test_s3_read_enforces_size_and_maps_missing_objects() -> None:
    import io

    s3, client, stub = _s3()
    with stub:
        stub.add_response("head_object", {"ContentLength": 3}, {"Bucket": "priv", "Key": "k"})
        stub.add_response("get_object", {"Body": _body(b"abc")}, {"Bucket": "priv", "Key": "k"})
        assert await s3.read(bucket="private", key="k", max_bytes=10) == b"abc"
        stub.add_response("head_object", {"ContentLength": 99}, {"Bucket": "priv", "Key": "k"})
        with pytest.raises(StorageObjectTooLarge):
            await s3.read(bucket="private", key="k", max_bytes=10)
        stub.add_client_error("head_object", service_error_code="404", http_status_code=404)
        with pytest.raises(StorageObjectMissing):
            await s3.read(bucket="private", key="k", max_bytes=10)
        stub.add_client_error(
            "head_object", service_error_code="AccessDenied", http_status_code=403
        )
        with pytest.raises(ClientError):
            await s3.read(bucket="private", key="k", max_bytes=10)
    _ = (io, client)


async def test_s3_write_sets_type_and_cache_headers() -> None:
    s3, _, stub = _s3()
    with stub:
        stub.add_response(
            "put_object",
            {},
            {
                "Bucket": "pub",
                "Key": "m/a/og.jpg",
                "Body": b"x",
                "ContentType": "image/jpeg",
                "CacheControl": "public, max-age=31536000, immutable",
            },
        )
        await s3.write(
            bucket="public",
            key="m/a/og.jpg",
            data=b"x",
            content_type="image/jpeg",
            cache_control="public, max-age=31536000, immutable",
        )
        stub.add_response("delete_object", {}, {"Bucket": "priv", "Key": "incoming/a"})
        await s3.delete(bucket="private", key="incoming/a")


def _body(data: bytes):  # type: ignore[no-untyped-def]
    import io

    from botocore.response import StreamingBody

    return StreamingBody(io.BytesIO(data), len(data))
