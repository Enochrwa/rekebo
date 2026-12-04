"""Filesystem storage for local development and tests. NEVER used outside local/test (Settings
enforces it). Signed URLs point at this API's `/v1/dev-storage` routes so the browser/mobile upload
flow is identical to production (PUT to a presigned URL)."""

import asyncio
import hashlib
import hmac
import time
from pathlib import Path
from urllib.parse import quote, urlencode

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse

from app.core.storage import (
    PRIVATE,
    PUBLIC,
    PresignedUpload,
    StorageObjectMissing,
    StorageObjectTooLarge,
)


class LocalStorage:
    def __init__(
        self,
        root: Path,
        *,
        api_public_url: str,
        signing_key: bytes,
        public_base_url: str | None = None,
    ) -> None:
        self.root = root
        self.api_public_url = api_public_url.rstrip("/")
        self._key = signing_key
        self._public_base = (
            public_base_url or f"{self.api_public_url}/v1/dev-storage/{PUBLIC}"
        ).rstrip("/")

    # -- paths ------------------------------------------------------------------------------
    def path(self, bucket: str, key: str) -> Path:
        if bucket not in (PUBLIC, PRIVATE) or ".." in key.split("/") or key.startswith("/"):
            raise ValueError("invalid storage location")
        return self.root / bucket / key

    # -- signing ----------------------------------------------------------------------------
    def sign(self, method: str, bucket: str, key: str, exp: int, max_bytes: int) -> str:
        msg = f"{method}|{bucket}|{key}|{exp}|{max_bytes}".encode()
        return hmac.new(self._key, msg, hashlib.sha256).hexdigest()

    def verify(
        self, method: str, bucket: str, key: str, exp: int, max_bytes: int, sig: str
    ) -> bool:
        return exp >= time.time() and hmac.compare_digest(
            self.sign(method, bucket, key, exp, max_bytes), sig
        )

    def _url(self, method: str, bucket: str, key: str, expires_in: int, max_bytes: int = 0) -> str:
        exp = int(time.time()) + expires_in
        q = urlencode(
            {"exp": exp, "max": max_bytes, "sig": self.sign(method, bucket, key, exp, max_bytes)}
        )
        return f"{self.api_public_url}/v1/dev-storage/{bucket}/{quote(key)}?{q}"

    # -- port -------------------------------------------------------------------------------
    async def presign_upload(
        self, *, bucket: str, key: str, content_type: str, size_bytes: int, expires_in: int
    ) -> PresignedUpload:
        return PresignedUpload(
            "PUT",
            self._url("PUT", bucket, key, expires_in, size_bytes),
            {"Content-Type": content_type},
        )

    async def read(self, *, bucket: str, key: str, max_bytes: int) -> bytes:
        p = self.path(bucket, key)
        if not p.is_file():
            raise StorageObjectMissing(key)
        if p.stat().st_size > max_bytes:
            raise StorageObjectTooLarge(key)
        return await asyncio.to_thread(p.read_bytes)

    async def write(
        self,
        *,
        bucket: str,
        key: str,
        data: bytes,
        content_type: str,
        cache_control: str | None = None,
    ) -> None:
        p = self.path(bucket, key)
        p.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(p.write_bytes, data)
        p.with_name(p.name + ".ct").write_text(content_type)

    async def delete(self, *, bucket: str, key: str) -> None:
        p = self.path(bucket, key)
        p.unlink(missing_ok=True)
        p.with_name(p.name + ".ct").unlink(missing_ok=True)

    async def presign_download(self, *, bucket: str, key: str, expires_in: int) -> str:
        return self._url("GET", bucket, key, expires_in)

    def public_url(self, key: str) -> str:
        return f"{self._public_base}/{quote(key)}"

    def content_type(self, bucket: str, key: str) -> str:
        meta = self.path(bucket, key).with_name(self.path(bucket, key).name + ".ct")
        return meta.read_text() if meta.exists() else "application/octet-stream"


def build_local_storage_router(storage: LocalStorage) -> APIRouter:
    router = APIRouter(prefix="/dev-storage", tags=["dev-storage"], include_in_schema=False)

    @router.put("/{bucket}/{key:path}")
    async def upload(
        bucket: str, key: str, request: Request, exp: int, max: int, sig: str
    ) -> Response:
        if not storage.verify("PUT", bucket, key, exp, max, sig):
            raise HTTPException(403, "bad or expired signature")
        data = b""
        async for chunk in request.stream():
            data += chunk
            if len(data) > max:  # the real S3 signs Content-Length; locally we cap the stream
                raise HTTPException(413, "too large")
        await storage.write(
            bucket=bucket,
            key=key,
            data=data,
            content_type=request.headers.get("content-type", "application/octet-stream"),
        )
        return Response(status_code=200)

    @router.get("/{bucket}/{key:path}")
    async def download(
        bucket: str, key: str, exp: int = 0, max: int = 0, sig: str = ""
    ) -> FileResponse:
        if bucket != PUBLIC and not storage.verify("GET", bucket, key, exp, max, sig):
            raise HTTPException(403, "bad or expired signature")
        p = storage.path(bucket, key)
        if not p.is_file():
            raise HTTPException(404)
        return FileResponse(p, media_type=storage.content_type(bucket, key))

    return router
