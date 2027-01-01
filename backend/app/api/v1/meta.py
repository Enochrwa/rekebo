from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.session import DbSession

router = APIRouter(prefix="/meta", tags=["meta"])


class Health(BaseModel):
    status: str
    version: str


class MinVersions(BaseModel):
    web: str
    mobile: str


class LatestVersions(BaseModel):
    mobile: str | None = None


class ClientConfig(BaseModel):
    min_supported_version: MinVersions
    latest_version: LatestVersions = LatestVersions()
    flags: dict[str, Any]
    maintenance_message: str | None = None
    store_url: str | None = None


@router.get("/health", response_model=Health, summary="Liveness")
async def health(settings: Settings = Depends(get_settings)) -> Health:
    return Health(status="ok", version=settings.app_version)


@router.get("/ready", response_model=Health, summary="Readiness (checks the database)")
async def ready(session: DbSession, settings: Settings = Depends(get_settings)) -> Health:
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:
        raise AppError("service.unavailable", status=503, title="Database unavailable") from exc
    return Health(status="ready", version=settings.app_version)


@router.get("/client-config", response_model=ClientConfig, summary="Client compatibility and flags")
async def client_config(settings: Settings = Depends(get_settings)) -> ClientConfig:
    return ClientConfig(
        min_supported_version=MinVersions(
            web=settings.min_supported_web_version, mobile=settings.min_supported_mobile_version
        ),
        latest_version=LatestVersions(mobile=settings.latest_mobile_version),
        flags={
            "push": settings.push_enabled,
            "outbox": True,
            "shop_mode": settings.shop_mode_enabled,
            "resumable_uploads": True,
            "billing_pay": settings.mobile_billing_payments_enabled,
            "voice": settings.sauti_enabled,
            "feed": settings.social_on,
            "companion_probe": settings.companion_probe_enabled,
        },
        store_url=settings.mobile_store_url,
        maintenance_message=settings.maintenance_message,
    )
