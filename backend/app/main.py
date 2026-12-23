from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi.errors import RateLimitExceeded

from app.core.config import get_settings
from app.core.db import get_engine
from app.core.errors import error_responses, register_error_handlers
from app.core.http import MAX_BODY_BYTES, SecurityHeadersMiddleware
from app.core.logging import configure_logging, request_id_middleware
from app.core.ratelimit import default_rate_limit, limiter, rate_limit_exceeded
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.auth.sessions import router as sessions_router
from app.modules.consents.router import router as consents_router
from app.modules.content.router import manifest_router, review_router
from app.modules.health.router import router as health_router
from app.modules.profiles.router import router as profiles_router
from app.modules.sync.router import router as sync_router
from app.modules.users.router import router as users_admin_router
from app.modules.ws.router import router as ws_router

API_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    if get_engine.cache_info().currsize:
        await get_engine().dispose()


def create_app() -> FastAPI:
    configure_logging()
    app = FastAPI(
        title="ArogyaX API",
        version="0.1.0",
        lifespan=lifespan,
        max_body_size=MAX_BODY_BYTES,  # 1 MB, also for chunked bodies
        dependencies=[Depends(default_rate_limit)],
        responses=error_responses(422, 429),  # the envelope, not FastAPI's default 422 shape
        generate_unique_id_function=lambda route: route.name,  # operationId = function name
    )
    # Middleware: the last added runs first. Outer -> inner: security headers, CORS, request id.
    app.state.limiter = limiter
    app.middleware("http")(request_id_middleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_credentials=False,  # bearer tokens, no cookies
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After"],
        max_age=600,
    )
    app.add_middleware(SecurityHeadersMiddleware)
    register_error_handlers(app)
    app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded)
    app.include_router(health_router, prefix=API_PREFIX)
    app.include_router(auth_router, prefix=API_PREFIX)
    app.include_router(sessions_router, prefix=API_PREFIX)
    app.include_router(users_admin_router, prefix=API_PREFIX)
    app.include_router(profiles_router, prefix=API_PREFIX)
    app.include_router(consents_router, prefix=API_PREFIX)
    app.include_router(audit_router, prefix=API_PREFIX)
    app.include_router(review_router, prefix=API_PREFIX)
    app.include_router(manifest_router, prefix=API_PREFIX)
    app.include_router(sync_router, prefix=API_PREFIX)
    if get_settings().app_env != "production":
        app.include_router(ws_router, prefix=API_PREFIX)
    return app
