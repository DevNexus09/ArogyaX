import asyncio
import os
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from typing import Any

import asyncpg
import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from sqlalchemy.pool import NullPool

# CI has no .env file: give the required settings safe test-only values (a real env var still wins).
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://arogyax:arogyax@localhost:5433/arogyax")
os.environ.setdefault("JWT_SECRET", "test-only-jwt-secret-at-least-32-bytes")
os.environ.setdefault("JOBS_SECRET", "test-only")

from app.core import mailer
from app.core.config import get_settings
from app.core.db import build_engine, get_engine, get_session
from app.core.ratelimit import limiter
from app.core.security import create_access_token
from app.main import create_app
from app.modules.audit import service as audit_service
from app.modules.users.models import User, UserRole, UserStatus
from tests.auth.helpers import Mail

BACKEND_DIR = Path(__file__).resolve().parents[1]
TEST_DB = "arogyax_test"


async def _ensure_database(url: URL) -> None:
    conn = await asyncpg.connect(
        host=url.host, port=url.port, user=url.username, password=url.password, database="postgres"
    )
    try:
        if not await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", TEST_DB):
            await conn.execute(f'CREATE DATABASE "{TEST_DB}"')
    finally:
        await conn.close()


@pytest.fixture(scope="session")
def database_url() -> str:
    url = make_url(get_settings().database_url).set(database=TEST_DB)
    try:
        asyncio.run(_ensure_database(url))
    except OSError as exc:
        pytest.fail(
            f"Postgres not reachable at {url.host}:{url.port} — run `make dev` first ({exc})"
        )
    rendered = url.render_as_string(hide_password=False)
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["database_url"] = rendered
    command.upgrade(cfg, "head")
    return rendered


@pytest.fixture
async def db_engine(database_url: str) -> AsyncIterator[AsyncEngine]:
    engine = build_engine(database_url, poolclass=NullPool)
    yield engine
    await engine.dispose()


@pytest.fixture
async def db_session(db_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """Each test runs inside one transaction that is rolled back afterwards."""
    async with db_engine.connect() as conn:
        trans = await conn.begin()
        session = AsyncSession(
            bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False
        )  # expire_on_commit=False like the app's sessionmaker (app/core/db.py)
        try:
            yield session
        finally:
            await session.close()
            await trans.rollback()


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    """App client with no database wiring — for tests that don't touch the DB."""
    async with AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test") as c:
        yield c


@pytest.fixture
async def db_client(db_engine: AsyncEngine, db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    app = create_app()
    app.dependency_overrides[get_engine] = lambda: db_engine

    async def _session() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_session] = _session
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


MakeUser = Callable[..., Awaitable[User]]


@pytest.fixture
def make_user(db_session: AsyncSession) -> MakeUser:
    """Insert an active user straight into the test transaction (no password login needed)."""
    counter = 0

    async def _make(role: UserRole = UserRole.PATIENT, **fields: object) -> User:
        nonlocal counter
        counter += 1
        defaults: dict[str, object] = {
            "email": f"{role.value}{counter}@example.com",
            "password_hash": "not-a-real-hash",
            "status": UserStatus.ACTIVE,
        }
        user = User(role=role, **(defaults | fields))
        db_session.add(user)
        await db_session.flush()
        return user

    return _make


def auth_header(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id, user.role.value)}"}


@pytest.fixture
def audits(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []

    async def fake(
        session: AsyncSession,
        actor: User | None,
        action: str,
        entity: str,
        entity_id: uuid.UUID,
        meta: dict[str, Any] | None = None,
    ) -> None:
        calls.append(
            {"actor": actor, "action": action, "entity": entity, "id": entity_id, "meta": meta}
        )

    monkeypatch.setattr(audit_service, "record_audit", fake)
    return calls


@pytest.fixture(autouse=True)
def _reset_rate_limits() -> None:
    """The limiter's in-memory store is process-wide: give every test a fresh budget."""
    limiter.reset()


@pytest.fixture
def outbox(monkeypatch: pytest.MonkeyPatch) -> list[Mail]:
    sent: list[Mail] = []

    async def fake_send(to: str, subject: str, text: str, html: str | None = None) -> None:
        sent.append(Mail(to, subject, text, html))

    monkeypatch.setattr(mailer, "send_email", fake_send)
    return sent
