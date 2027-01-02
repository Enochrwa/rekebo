"""Two-step upload (api-design §1): create → client PUTs to a presigned URL → complete.

`complete` is where trust is established: the object is read back (with a hard size cap), scanned,
decoded, stripped of all metadata, re-encoded into variants, and only then published."""

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFound, TooManyRequests
from app.core.storage import (
    PRIVATE,
    PUBLIC,
    PresignedUpload,
    StorageObjectMissing,
    StorageObjectTooLarge,
)
from app.db.uuid7 import uuid7
from app.modules.media import repo
from app.modules.media.models import MediaAsset
from app.modules.media.service.context import MediaContext
from app.modules.media.service.images import CONTENT_TYPES, RECIPES, ImageRejected, process_image

log = structlog.get_logger()

# purpose -> (classification, bucket). Shop imagery is C0 (public); customer photos are C2.
PURPOSE_POLICY: dict[str, tuple[str, str]] = {
    "shop_logo": ("C0", PUBLIC),
    "shop_cover": ("C0", PUBLIC),
    "shop_photo": ("C0", PUBLIC),
    "listing_photo": ("C0", PUBLIC),
    "post_photo": ("C0", PUBLIC),
    "arrival_photo": ("C0", PUBLIC),
    "request_photo": ("C2", PRIVATE),
    "evidence": ("C2", PRIVATE),
    "message_photo": ("C2", PRIVATE),
    "receipt": ("C2", PRIVATE),
    "inspection_photo": ("C2", PRIVATE),  # what an inspector saw; may show identifiers
}
# Purposes with their own upload endpoints: the general upload API never describes them.
OWN_ENDPOINTS = ("message_photo", "receipt", "inspection_photo")
IMMUTABLE = "public, max-age=31536000, immutable"
_gate: asyncio.Semaphore | None = None


def _incoming_key(asset_id: UUID) -> str:
    return f"incoming/{asset_id}"


def _variant_key(asset_id: UUID, name: str, ext: str) -> str:
    return f"m/{asset_id}/{name}.{ext}"


@dataclass(frozen=True)
class CreatedUpload:
    asset: MediaAsset
    upload: PresignedUpload
    expires_in: int
    max_bytes: int


async def create_upload(
    session: AsyncSession,
    ctx: MediaContext,
    *,
    user_id: UUID | None,
    purpose: str,
    content_type: str,
    size_bytes: int,
    now: datetime,
    guest_ref: str | None = None,
) -> CreatedUpload:
    s = ctx.settings
    if (user_id is None) == (guest_ref is None):
        raise ValueError("exactly one owner: user_id or guest_ref")
    if guest_ref is not None and purpose not in ("request_photo", "message_photo"):
        raise AppError("media.invalid_purpose", status=422, title="Unknown upload purpose")
    if purpose not in PURPOSE_POLICY or purpose not in RECIPES:
        raise AppError("media.invalid_purpose", status=422, title="Unknown upload purpose")
    if content_type not in CONTENT_TYPES:
        raise AppError("media.unsupported_type", status=415, title="Only JPEG, PNG or WebP images")
    if not 0 < size_bytes <= s.media_max_upload_bytes:
        raise AppError(
            "media.too_large",
            status=413,
            title="File too large",
            extra={"max_bytes": s.media_max_upload_bytes},
        )
    pending = await repo.count_pending(session, user_id=user_id, guest_ref=guest_ref, now=now)
    if pending >= s.media_max_pending_per_user:
        raise TooManyRequests("media.too_many_pending", retry_after=60)

    classification, bucket = PURPOSE_POLICY[purpose]
    asset = await repo.add(
        session,
        MediaAsset(
            id=uuid7(),
            owner_user_id=user_id,
            guest_ref=guest_ref,
            purpose=purpose,
            classification=classification,
            bucket=bucket,
            status="pending",
            declared_content_type=content_type,
            declared_size_bytes=size_bytes,
            expires_at=now + timedelta(seconds=s.media_pending_ttl_seconds),
            created_at=now,
        ),
    )
    upload = await ctx.storage.presign_upload(
        bucket=PRIVATE,  # raw bytes (with EXIF) never touch the public bucket
        key=_incoming_key(asset.id),
        content_type=content_type,
        size_bytes=size_bytes,
        expires_in=s.media_upload_url_ttl_seconds,
    )
    return CreatedUpload(asset, upload, s.media_upload_url_ttl_seconds, s.media_max_upload_bytes)


async def reissue_upload(
    session: AsyncSession,
    ctx: MediaContext,
    *,
    asset_id: UUID,
    user_id: UUID,
    now: datetime,
) -> CreatedUpload:
    """A fresh upload URL for an upload that was started and not finished (S10-03).

    A phone that lost its connection or was killed between `create` and `complete` keeps only the
    asset id. Asking again for a target lets it carry on with the same asset: the bytes are simply
    written again (same key, same content type and size) and `complete` stays idempotent. Nothing
    new is created, so a flaky connection cannot leave a trail of orphaned uploads."""
    asset = await repo.get(session, asset_id, lock=True)
    if asset is None or asset.owner_user_id != user_id or asset.purpose in OWN_ENDPOINTS:
        raise NotFound("media.not_found")
    if asset.status != "pending":
        raise AppError("media.not_pending", status=409, title="This upload is already finished")
    if asset.expires_at <= now:
        raise AppError("media.upload_expired", status=410, title="Upload expired")
    s = ctx.settings
    upload = await ctx.storage.presign_upload(
        bucket=PRIVATE,
        key=_incoming_key(asset.id),
        content_type=asset.declared_content_type,
        size_bytes=asset.declared_size_bytes,
        expires_in=s.media_upload_url_ttl_seconds,
    )
    return CreatedUpload(asset, upload, s.media_upload_url_ttl_seconds, s.media_max_upload_bytes)


async def _reject(
    session: AsyncSession, ctx: MediaContext, asset: MediaAsset, code: str, status: int = 422
) -> AppError:
    asset.status = "rejected"
    asset.reject_reason = code
    await ctx.storage.delete(bucket=PRIVATE, key=_incoming_key(asset.id))
    log.info("media_rejected", asset=str(asset.id), reason=code)
    # persist=True: the rejection is recorded even though we answer with an error.
    return AppError(code, status=status, title="Upload rejected", persist=True)


def _owned(asset: MediaAsset, user_id: UUID | None, guest_ref: str | None) -> bool:
    if user_id is not None:
        return asset.owner_user_id == user_id
    return guest_ref is not None and asset.guest_ref == guest_ref


async def complete_upload(
    session: AsyncSession,
    ctx: MediaContext,
    *,
    asset_id: UUID,
    user_id: UUID | None,
    now: datetime,
    guest_ref: str | None = None,
    chat: bool = False,
    receipt: bool = False,
    inspection: bool = False,
) -> MediaAsset:
    """Chat photos have their own endpoints (`chat=True`), so the upload API never has to describe
    a purpose its older clients were not told about."""
    asset = await repo.get(session, asset_id, lock=True)
    if (
        asset is None
        or not _owned(asset, user_id, guest_ref)
        or (asset.purpose == "message_photo") != chat
        or (asset.purpose == "receipt") != receipt
        or (asset.purpose == "inspection_photo") != inspection
    ):
        raise NotFound("media.not_found")
    if asset.status == "ready":
        return asset  # idempotent
    if asset.status == "rejected":
        raise AppError(asset.reject_reason or "media.rejected", status=422, title="Upload rejected")
    if asset.expires_at <= now:
        raise AppError("media.upload_expired", status=410, title="Upload expired")

    try:
        data = await ctx.storage.read(
            bucket=PRIVATE,
            key=_incoming_key(asset.id),
            max_bytes=ctx.settings.media_max_upload_bytes,
        )
    except StorageObjectMissing as exc:
        raise AppError("media.not_uploaded", status=409, title="Nothing uploaded yet") from exc
    except StorageObjectTooLarge:
        raise await _reject(session, ctx, asset, "media.too_large", 413) from None

    scan = await ctx.scanner.scan(data)
    asset.scanned_at = now
    if not scan.clean:
        log.warning("media_malware", asset=str(asset.id), signature=scan.signature)
        raise await _reject(session, ctx, asset, "media.malware")

    global _gate
    _gate = _gate or asyncio.Semaphore(2)  # bound CPU/RAM used by concurrent decodes
    try:
        async with _gate:
            processed = await asyncio.to_thread(
                process_image, data, asset.purpose, max_pixels=ctx.settings.media_max_pixels
            )
    except ImageRejected as exc:
        raise await _reject(session, ctx, asset, exc.code) from exc

    variants: dict[str, dict[str, object]] = {}
    for v in processed.variants:
        key = _variant_key(asset.id, v.name, v.ext)
        await ctx.storage.write(
            bucket=asset.bucket,
            key=key,
            data=v.data,
            content_type=v.content_type,
            cache_control=IMMUTABLE,
        )
        variants[v.name] = {
            "key": key,
            "width": v.width,
            "height": v.height,
            "bytes": len(v.data),
            "content_type": v.content_type,
        }
    await ctx.storage.delete(bucket=PRIVATE, key=_incoming_key(asset.id))

    asset.status = "ready"
    asset.width, asset.height = processed.width, processed.height
    asset.size_bytes = len(data)
    asset.sha256 = processed.sha256
    asset.variants = variants
    return asset


async def get_owned(session: AsyncSession, *, asset_id: UUID, user_id: UUID) -> MediaAsset:
    asset = await repo.get(session, asset_id)
    if asset is None or asset.owner_user_id != user_id or asset.purpose in OWN_ENDPOINTS:
        raise NotFound("media.not_found")
    return asset


async def ready_owned_assets(
    session: AsyncSession, *, ids: list[UUID], user_id: UUID, purposes: set[str]
) -> dict[UUID, MediaAsset]:
    """For other modules attaching media to their entities: every id must be a READY asset
    uploaded by this user with an allowed purpose."""
    found = {a.id: a for a in await repo.get_many(session, ids)}
    for asset_id in ids:
        a = found.get(asset_id)
        if (
            a is None
            or a.owner_user_id != user_id
            or a.status != "ready"
            or a.purpose not in purposes
        ):
            raise AppError(
                "media.invalid_reference",
                status=422,
                title="Media is missing, not ready or not yours",
                extra={"media_id": str(asset_id)},
            )
    return found


def public_variants(ctx: MediaContext, asset: MediaAsset) -> dict[str, dict[str, object]]:
    """Public URLs for a C0 asset. Private assets never get a stable URL."""
    if asset.bucket != PUBLIC:
        return {}
    return {
        name: {
            "url": ctx.storage.public_url(str(v["key"])),
            "width": v["width"],
            "height": v["height"],
        }
        for name, v in asset.variants.items()
    }


async def signed_variants(
    ctx: MediaContext, asset: MediaAsset, *, expires_in: int = 900
) -> dict[str, dict[str, object]]:
    out: dict[str, dict[str, object]] = {}
    for name, v in asset.variants.items():
        url = (
            ctx.storage.public_url(str(v["key"]))
            if asset.bucket == PUBLIC
            else await ctx.storage.presign_download(
                bucket=asset.bucket, key=str(v["key"]), expires_in=expires_in
            )
        )
        out[name] = {"url": url, "width": v["width"], "height": v["height"]}
    return out


async def public_assets(session: AsyncSession, ids: list[UUID]) -> dict[UUID, MediaAsset]:
    """READY, public-bucket assets by id (for rendering public pages)."""
    return {
        a.id: a
        for a in await repo.get_many(session, ids)
        if a.status == "ready" and a.bucket == PUBLIC
    }


async def private_assets(
    session: AsyncSession, ctx: MediaContext, ids: list[UUID], *, expires_in: int = 600
) -> list[dict[str, object]]:
    """READY assets of any bucket with short-lived signed URLs — for staff reviewing evidence
    (callers must already have checked that the viewer may see them)."""
    out: list[dict[str, object]] = []
    for a in await repo.get_many(session, ids):
        if a.status != "ready":
            continue
        out.append(
            {
                "id": a.id,
                "purpose": a.purpose,
                "variants": await signed_variants(ctx, a, expires_in=expires_in),
            }
        )
    return out


async def publish_copy(
    session: AsyncSession, ctx: MediaContext, *, asset_id: UUID, now: datetime
) -> MediaAsset:
    """A public, metadata-free copy of a private photo. The caller must already hold the
    consent that allows it. The original stays private and untouched (ADR-0048).

    `story_photo` is not in PURPOSE_POLICY: nobody can upload straight into it."""
    source = await repo.get(session, asset_id)
    if source is None or source.status != "ready" or source.owner_user_id is None:
        raise NotFound("media.not_found")
    best = max(source.variants.values(), key=lambda v: int(str(v["width"])))
    data = await ctx.storage.read(
        bucket=source.bucket, key=str(best["key"]), max_bytes=ctx.settings.media_max_upload_bytes
    )
    processed = await asyncio.to_thread(
        process_image, data, "story_photo", max_pixels=ctx.settings.media_max_pixels
    )
    asset_id = uuid7()
    variants: dict[str, dict[str, object]] = {}
    for v in processed.variants:
        key = _variant_key(asset_id, v.name, v.ext)
        await ctx.storage.write(
            bucket=PUBLIC,
            key=key,
            data=v.data,
            content_type=v.content_type,
            cache_control=IMMUTABLE,
        )
        variants[v.name] = {
            "key": key,
            "width": v.width,
            "height": v.height,
            "bytes": len(v.data),
            "content_type": v.content_type,
        }
    return await repo.add(
        session,
        MediaAsset(
            id=asset_id,
            owner_user_id=source.owner_user_id,
            purpose="story_photo",
            classification="C0",
            bucket=PUBLIC,
            status="ready",
            declared_content_type="image/webp",
            declared_size_bytes=len(data),
            size_bytes=len(data),
            width=processed.width,
            height=processed.height,
            sha256=processed.sha256,
            variants=variants,
            expires_at=now,
            created_at=now,
        ),
    )


async def purge_expired(session: AsyncSession, ctx: MediaContext, *, now: datetime) -> int:
    """Pending uploads that were never completed + rejected rows, 24 h after expiry."""
    stale = await repo.expired(session, cutoff=now - timedelta(hours=24))
    for asset in stale:
        await ctx.storage.delete(bucket=PRIVATE, key=_incoming_key(asset.id))
    await repo.delete_ids(session, [a.id for a in stale])
    return len(stale)


async def delete_assets(session: AsyncSession, ctx: MediaContext, ids: list[UUID]) -> None:
    """Remove files and rows nothing refers to any more (retention)."""
    for asset in await repo.get_many(session, ids):
        for variant in asset.variants.values():
            await ctx.storage.delete(bucket=asset.bucket, key=str(variant["key"]))
    await repo.delete_ids(session, ids)


async def ready_request_photos(
    session: AsyncSession,
    ids: list[UUID],
    *,
    user_id: UUID | None,
    guest_ref: str | None,
    purpose: str = "request_photo",
) -> list[MediaAsset]:
    """The caller's own, processed private photos of one purpose; anything else is a 422."""
    out: list[MediaAsset] = []
    for asset_id in ids:
        asset = await repo.get(session, asset_id, lock=False)
        if (
            asset is None
            or not _owned(asset, user_id, guest_ref)
            or asset.purpose != purpose
            or asset.status != "ready"
        ):
            raise AppError("media.not_usable", status=422, title="Photo is not ready")
        out.append(asset)
    return out


async def assets_by_id(session: AsyncSession, ids: list[UUID]) -> list[MediaAsset]:
    """Ready assets for a caller that has ALREADY authorised access to the referencing record."""
    out: list[MediaAsset] = []
    for asset_id in ids:
        asset = await repo.get(session, asset_id, lock=False)
        if asset is not None and asset.status == "ready":
            out.append(asset)
    return out
