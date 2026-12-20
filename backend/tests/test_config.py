from pathlib import Path

import pytest

from app.core.config import ENV_FILE, Settings

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_reads_repo_root_env_file() -> None:
    assert ENV_FILE == REPO_ROOT / ".env"


def test_real_env_vars_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@db.example:5432/x")
    monkeypatch.setenv("JWT_ACCESS_TTL_MIN", "7")
    s = Settings()
    assert s.database_url == "postgresql+asyncpg://u:p@db.example:5432/x"
    assert s.jwt_access_ttl_min == 7


def test_secrets_are_not_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JWT_SECRET", "super-secret-value")
    assert "super-secret-value" not in repr(Settings())


def test_migrations_prefer_direct_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@ep-x-pooler.neon.tech/db")
    monkeypatch.setenv("DATABASE_URL_DIRECT", "postgresql+asyncpg://u:p@ep-x.neon.tech/db")
    assert Settings().migration_database_url == "postgresql+asyncpg://u:p@ep-x.neon.tech/db"
    monkeypatch.setenv("DATABASE_URL_DIRECT", "")
    assert Settings().migration_database_url == "postgresql+asyncpg://u:p@ep-x-pooler.neon.tech/db"
