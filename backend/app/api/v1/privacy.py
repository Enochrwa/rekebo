"""Data-subject rights API (S8-05): "download my data" and "delete my account"."""

from uuid import UUID

from fastapi import APIRouter, Response

from app.api.deps import CurrentPrincipal, StepUpPrincipal
from app.core.clock import utcnow
from app.db.session import DbSession
from app.modules.privacy import service
from app.modules.privacy.models import DataExport
from app.modules.privacy.schemas import DeleteIn, DeletionOut, ExportOut, RightsOut

router = APIRouter(tags=["privacy"])


def _export(row: DataExport) -> ExportOut:
    return ExportOut(
        id=row.id,
        status=row.status,
        requested_at=row.created_at,
        ready_at=row.ready_at,
        expires_at=row.expires_at,
        size_bytes=row.size_bytes,
    )


async def _deletion(session: DbSession, user_id: UUID) -> DeletionOut:
    pending = await service.pending_deletion(session, user_id)
    if pending is not None:
        return DeletionOut(status="pending", scheduled_for=pending.scheduled_for, blockers=[])
    return DeletionOut(
        status="none", scheduled_for=None, blockers=await service.blockers(session, user_id)
    )


@router.get("/me/privacy", response_model=RightsOut)
async def rights(session: DbSession, principal: CurrentPrincipal) -> RightsOut:
    last = await service.latest_export(session, principal.user_id)
    return RightsOut(
        export=_export(last) if last else None,
        deletion=await _deletion(session, principal.user_id),
    )


@router.post("/me/data-export", response_model=ExportOut, status_code=202)
async def request_export(session: DbSession, principal: StepUpPrincipal) -> ExportOut:
    return _export(await service.request_export(session, principal.user_id, now=utcnow()))


@router.get("/me/data-export/{export_id}/download")
async def download_export(
    export_id: UUID, session: DbSession, principal: StepUpPrincipal
) -> Response:
    payload = await service.export_payload(session, principal.user_id, export_id, now=utcnow())
    return Response(
        content=payload,
        media_type="application/json",
        headers={
            "Content-Disposition": 'attachment; filename="rekebo-my-data.json"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/me/delete", response_model=DeletionOut, status_code=202)
async def request_deletion(
    body: DeleteIn, session: DbSession, principal: StepUpPrincipal
) -> DeletionOut:
    await service.request_deletion(session, principal.user_id, now=utcnow())
    return await _deletion(session, principal.user_id)


@router.delete("/me/delete", response_model=DeletionOut)
async def cancel_deletion(session: DbSession, principal: CurrentPrincipal) -> DeletionOut:
    await service.cancel_deletion(session, principal.user_id, now=utcnow())
    return await _deletion(session, principal.user_id)
