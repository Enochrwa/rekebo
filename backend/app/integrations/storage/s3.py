"""S3-compatible storage (Cloudflare R2 for public, Rwanda-hosted S3 for private — ADR-0007).

boto3 is synchronous, so every call runs in a worker thread. The client is injected so tests can
stub it; `build_s3_client` is the production factory.
"""

import asyncio
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.core.storage import (
    PRIVATE,
    PUBLIC,
    PresignedUpload,
    StorageObjectMissing,
    StorageObjectTooLarge,
)


def build_s3_client(
    *, endpoint_url: str | None, region: str, access_key_id: str, secret_access_key: str
) -> Any:
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        region_name=region,
        aws_access_key_id=access_key_id,
        aws_secret_access_key=secret_access_key,
        config=Config(
            signature_version="s3v4", s3={"addressing_style": "path"}, retries={"max_attempts": 3}
        ),
    )


class S3Storage:
    def __init__(
        self, client: Any, *, public_bucket: str, private_bucket: str, public_base_url: str
    ) -> None:
        self._c = client
        self._buckets = {PUBLIC: public_bucket, PRIVATE: private_bucket}
        self._public_base = public_base_url.rstrip("/")

    async def presign_upload(
        self, *, bucket: str, key: str, content_type: str, size_bytes: int, expires_in: int
    ) -> PresignedUpload:
        # ContentLength + ContentType are signed: a client that sends a different size or type is
        # rejected by S3 (R2 may not enforce this, so `read(max_bytes)` re-checks at completion).
        url = await asyncio.to_thread(
            self._c.generate_presigned_url,
            "put_object",
            Params={
                "Bucket": self._buckets[bucket],
                "Key": key,
                "ContentType": content_type,
                "ContentLength": size_bytes,
            },
            ExpiresIn=expires_in,
        )
        return PresignedUpload("PUT", url, {"Content-Type": content_type})

    async def read(self, *, bucket: str, key: str, max_bytes: int) -> bytes:
        def _get() -> bytes:
            try:
                head = self._c.head_object(Bucket=self._buckets[bucket], Key=key)
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") in {"404", "NoSuchKey", "NotFound"}:
                    raise StorageObjectMissing(key) from exc
                raise
            if int(head["ContentLength"]) > max_bytes:
                raise StorageObjectTooLarge(key)
            return bytes(self._c.get_object(Bucket=self._buckets[bucket], Key=key)["Body"].read())

        return await asyncio.to_thread(_get)

    async def write(
        self,
        *,
        bucket: str,
        key: str,
        data: bytes,
        content_type: str,
        cache_control: str | None = None,
    ) -> None:
        extra = {"CacheControl": cache_control} if cache_control else {}
        await asyncio.to_thread(
            self._c.put_object,
            Bucket=self._buckets[bucket],
            Key=key,
            Body=data,
            ContentType=content_type,
            **extra,
        )

    async def delete(self, *, bucket: str, key: str) -> None:
        await asyncio.to_thread(self._c.delete_object, Bucket=self._buckets[bucket], Key=key)

    async def presign_download(self, *, bucket: str, key: str, expires_in: int) -> str:
        return str(
            await asyncio.to_thread(
                self._c.generate_presigned_url,
                "get_object",
                Params={"Bucket": self._buckets[bucket], "Key": key},
                ExpiresIn=expires_in,
            )
        )

    def public_url(self, key: str) -> str:
        return f"{self._public_base}/{key}"
