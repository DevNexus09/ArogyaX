from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import get_settings
from app.core.db import get_engine

router = APIRouter(tags=["health"])


class HealthOut(BaseModel):
    status: Literal["ok"]
    db: Literal["ok", "down"]
    version: str


@router.get("/health")
async def health(engine: Annotated[AsyncEngine, Depends(get_engine)]) -> HealthOut:
    # No connect retry here: a health check must answer fast, even when the DB is down.
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        db: Literal["ok", "down"] = "ok"
    except (OSError, SQLAlchemyError):
        db = "down"
    return HealthOut(status="ok", db=db, version=get_settings().git_sha)
