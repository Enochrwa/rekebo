from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import meta
from app.core.channels import ChannelRegistry
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.core.security import Hasher, build_keyring
from app.db.session import dispose_engine
from app.integrations.console import ConsoleChannel
from app.modules.identity.api import router as identity_router
from app.modules.identity.service import IdentityContext


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    yield
    await dispose_engine()


def build_channel_registry(settings: Settings) -> ChannelRegistry:
    """Composition root for outbound channels (ADR-0006). WhatsApp/SMS adapters arrive in S4;
    until then only the dev console channel exists, and Settings forbids it outside local/test."""
    registry = ChannelRegistry()
    if settings.otp_channel == "console":
        registry.register(ConsoleChannel())
    else:
        raise RuntimeError(
            f"OTP_CHANNEL={settings.otp_channel!r} has no adapter yet (lands in Sprint 4)"
        )
    return registry


def create_app(
    settings: Settings | None = None, *, channels: ChannelRegistry | None = None
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, json_output=settings.app_env != "local")
    app = FastAPI(
        title="Rekebo API",
        version=settings.app_version,
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url="/v1/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.identity = IdentityContext(
        settings=settings,
        keyring=build_keyring(settings),
        hasher=Hasher.from_settings(settings),
        channels=channels or build_channel_registry(settings),
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "If-Match",
            "Accept-Language",
            "X-Client",
            "X-CSRF-Token",
            "traceparent",
        ],
        expose_headers=["X-Request-Id", "ETag", "Retry-After"],
        allow_credentials=True,
    )
    app.add_middleware(RequestContextMiddleware)
    register_error_handlers(app)

    v1 = APIRouter(prefix="/v1")
    v1.include_router(meta.router)
    # Module routers are registered here as modules come online (one line per module).
    v1.include_router(identity_router)
    app.include_router(v1)
    return app


app = create_app()
