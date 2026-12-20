from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.db import get_engine
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging, request_id_middleware
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.consents.router import router as consents_router
from app.modules.health.router import router as health_router
from app.modules.profiles.router import router as profiles_router
from app.modules.users.router import router as users_admin_router

API_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    if get_engine.cache_info().currsize:
        await get_engine().dispose()


def create_app() -> FastAPI:
    configure_logging()
    app = FastAPI(title="ArogyaX API", version="0.1.0", lifespan=lifespan)
    app.middleware("http")(request_id_middleware)
    register_error_handlers(app)
    app.include_router(health_router, prefix=API_PREFIX)
    app.include_router(auth_router, prefix=API_PREFIX)
    app.include_router(users_admin_router, prefix=API_PREFIX)
    app.include_router(profiles_router, prefix=API_PREFIX)
    app.include_router(consents_router, prefix=API_PREFIX)
    app.include_router(audit_router, prefix=API_PREFIX)
    return app
