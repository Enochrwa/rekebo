from uuid import UUID

from fastapi import APIRouter, Request

from app.api.deps import CurrentPrincipal
from app.core.clock import utcnow
from app.db.session import DbSession
from app.modules.media import service
from app.modules.media.models import MediaAsset
from app.modules.media.schemas import (
    CreateMediaIn,
    CreateMediaOut,
    MediaOut,
    UploadTarget,
    VariantOut,
)

router = APIRouter(prefix="/media", tags=["media"])


def _ctx(request: Request) -> service.MediaContext:
    ctx: service.MediaContext = request.app.state.media
    return ctx


async def _out(ctx: service.MediaContext, a: MediaAsset) -> MediaOut:
    variants = await service.signed_variants(ctx, a) if a.status == "ready" else {}
    return MediaOut(
        id=a.id,
        purpose=a.purpose,
        status=a.status,
        width=a.width,
        height=a.height,
        variants={k: VariantOut(**v) for k, v in variants.items()},
        reject_reason=a.reject_reason,
    )


@router.post(
    "",
    status_code=201,
    response_model=CreateMediaOut,
    summary="Start an image upload",
    description=(
        "Returns a presigned URL. PUT the file bytes there with the returned headers, then call "
        "`POST /media/{id}/complete`. Only JPEG/PNG/WebP; metadata is stripped on completion."
    ),
)
async def create_media(
    body: CreateMediaIn, request: Request, principal: CurrentPrincipal, session: DbSession
) -> CreateMediaOut:
    created = await service.create_upload(
        session,
        _ctx(request),
        user_id=principal.user_id,
        purpose=body.purpose,
        content_type=body.content_type,
        size_bytes=body.size_bytes,
        now=utcnow(),
    )
    return CreateMediaOut(
        id=created.asset.id,
        upload=UploadTarget(method="PUT", url=created.upload.url, headers=created.upload.headers),
        expires_in=created.expires_in,
        max_bytes=created.max_bytes,
    )


@router.post(
    "/{media_id}/upload-target",
    response_model=CreateMediaOut,
    summary="A fresh upload URL for an unfinished upload (resume)",
    description=(
        "For a phone that started an upload and lost the connection or was closed before "
        "`complete`. Same asset, new presigned URL: PUT the bytes again, then complete. "
        "409 `media.not_pending` once the asset is finished or rejected, 410 when it expired."
    ),
)
async def upload_target(
    media_id: UUID, request: Request, principal: CurrentPrincipal, session: DbSession
) -> CreateMediaOut:
    created = await service.reissue_upload(
        session, _ctx(request), asset_id=media_id, user_id=principal.user_id, now=utcnow()
    )
    return CreateMediaOut(
        id=created.asset.id,
        upload=UploadTarget(method="PUT", url=created.upload.url, headers=created.upload.headers),
        expires_in=created.expires_in,
        max_bytes=created.max_bytes,
    )


@router.post(
    "/{media_id}/complete",
    response_model=MediaOut,
    summary="Finish an upload: scan, strip metadata, build variants",
    description="Idempotent. 409 `media.not_uploaded` if the bytes have not arrived yet.",
)
async def complete_media(
    media_id: UUID, request: Request, principal: CurrentPrincipal, session: DbSession
) -> MediaOut:
    ctx = _ctx(request)
    asset = await service.complete_upload(
        session, ctx, asset_id=media_id, user_id=principal.user_id, now=utcnow()
    )
    return await _out(ctx, asset)


@router.get("/{media_id}", response_model=MediaOut, summary="Upload status (owner only)")
async def get_media(
    media_id: UUID, request: Request, principal: CurrentPrincipal, session: DbSession
) -> MediaOut:
    ctx = _ctx(request)
    return await _out(
        ctx, await service.get_owned(session, asset_id=media_id, user_id=principal.user_id)
    )
