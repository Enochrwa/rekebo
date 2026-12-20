"""Push tokens: a phone tells us it can be nudged, and can stop (S9-04)."""

from uuid import UUID

from fastapi import APIRouter, Response

from app.api.deps import CurrentPrincipal
from app.core.clock import utcnow
from app.db.session import DbSession
from app.modules.push import service
from app.modules.push.models import PushToken
from app.modules.push.schemas import PushTokenIn, PushTokenOut

router = APIRouter(tags=["push"])


def _out(row: PushToken) -> PushTokenOut:
    return PushTokenOut(
        id=row.id,
        platform=row.platform,
        locale=row.locale,
        created_at=row.created_at,
        last_seen_at=row.last_seen_at,
    )


@router.post("/me/push-tokens", response_model=PushTokenOut, summary="Register this phone")
async def register(
    body: PushTokenIn, session: DbSession, principal: CurrentPrincipal
) -> PushTokenOut:
    row = await service.register(
        session,
        user_id=principal.user_id,
        token=body.token,
        platform=body.platform,
        app_version=body.app_version,
        locale=body.locale,
        now=utcnow(),
    )
    return _out(row)


@router.get("/me/push-tokens", response_model=list[PushTokenOut], summary="My phones")
async def mine(session: DbSession, principal: CurrentPrincipal) -> list[PushTokenOut]:
    return [_out(r) for r in await service.list_live(session, principal.user_id)]


@router.delete("/me/push-tokens/{token_id}", status_code=204, summary="Stop notifying a phone")
async def remove(token_id: UUID, session: DbSession, principal: CurrentPrincipal) -> Response:
    await service.revoke(session, user_id=principal.user_id, token_id=token_id, now=utcnow())
    return Response(status_code=204)
