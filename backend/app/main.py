from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import meta
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.db.session import dispose_engine


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    yield
    await dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, json_output=settings.app_env != "local")
    app = FastAPI(
        title="Rekebo API",
        version=settings.app_version,
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url="/v1/openapi.json",
        lifespan=lifespan,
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
    app.include_router(v1)
    return app


app = create_app()
