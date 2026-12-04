"""Object-storage port (ADR-0007).

Two buckets: PUBLIC (C0 data only — sanitised shop images, served from a CDN) and PRIVATE
(everything else, signed URLs only). Raw uploads always land in PRIVATE under `incoming/` and are
only ever copied to PUBLIC after re-encoding strips their metadata.

Uploads use a presigned **PUT** with a fixed Content-Type. Presigned POST policies would let the
storage enforce a size range, but Cloudflare R2 does not support them — so the size is verified
when the upload is *completed* (`read(max_bytes=…)`), and bucket lifecycle rules reap leftovers.
"""

from dataclasses import dataclass, field
from typing import Protocol

PUBLIC = "public"
PRIVATE = "private"


@dataclass(frozen=True, slots=True)
class PresignedUpload:
    method: str
    url: str
    headers: dict[str, str] = field(default_factory=dict)


class StorageObjectMissing(LookupError):
    pass


class StorageObjectTooLarge(ValueError):
    pass


class ObjectStorage(Protocol):
    async def presign_upload(
        self, *, bucket: str, key: str, content_type: str, size_bytes: int, expires_in: int
    ) -> PresignedUpload: ...

    async def read(self, *, bucket: str, key: str, max_bytes: int) -> bytes:
        """Raises StorageObjectMissing / StorageObjectTooLarge."""
        ...

    async def write(
        self,
        *,
        bucket: str,
        key: str,
        data: bytes,
        content_type: str,
        cache_control: str | None = None,
    ) -> None: ...

    async def delete(self, *, bucket: str, key: str) -> None: ...

    async def presign_download(self, *, bucket: str, key: str, expires_in: int) -> str: ...

    def public_url(self, key: str) -> str: ...
