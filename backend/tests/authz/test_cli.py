import asyncio
from collections.abc import Iterator

import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.pool import NullPool
from typer.testing import CliRunner

from app import cli
from app.core.db import build_engine
from app.core.security import verify_password
from app.modules.users.models import User, UserRole, UserStatus

EMAIL = "cli-admin@example.com"
GOOD = "mango-jackfruit-42"
runner = CliRunner()


# CliRunner calls the sync CLI, which runs its own event loop: these tests are sync, use the real
# test database (no per-test rollback) and clean up their rows.
@pytest.fixture
def sessions(database_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    def factory() -> async_sessionmaker[AsyncSession]:
        engine = build_engine(database_url, poolclass=NullPool)
        return async_sessionmaker(engine, expire_on_commit=False)

    monkeypatch.setattr(cli, "_sessions", factory)
    yield

    async def cleanup() -> None:
        async with factory()() as s:
            await s.execute(delete(User).where(User.email.in_([EMAIL, "cli-other@example.com"])))
            await s.commit()

    asyncio.run(cleanup())


def _get(email: str) -> User | None:
    async def q() -> User | None:
        async with cli._sessions()() as s:
            return (await s.execute(select(User).where(User.email == email))).scalar_one_or_none()

    return asyncio.run(q())


def test_create_admin_prompts_for_password(sessions: None) -> None:
    res = runner.invoke(cli.app, ["create-admin", "--email", EMAIL], input=f"{GOOD}\n{GOOD}\n")
    assert res.exit_code == 0, res.output
    assert GOOD not in res.output  # hidden prompt
    user = _get(EMAIL)
    assert user is not None
    assert user.role == UserRole.ADMIN and user.status == UserStatus.ACTIVE
    assert user.email_verified_at is not None
    assert verify_password(GOOD, user.password_hash)


def test_create_admin_rejects_weak_password(sessions: None) -> None:
    res = runner.invoke(
        cli.app, ["create-admin", "--email", EMAIL], input="qwertyuiop\nqwertyuiop\n"
    )
    assert res.exit_code == 1
    assert "too common" in res.output
    assert _get(EMAIL) is None


def test_create_admin_refuses_existing_email(sessions: None) -> None:
    args = ["create-admin", "--email", EMAIL]
    assert runner.invoke(cli.app, args, input=f"{GOOD}\n{GOOD}\n").exit_code == 0
    res = runner.invoke(cli.app, args, input=f"{GOOD}\n{GOOD}\n")
    assert res.exit_code == 1
    assert "set-role" in res.output


def test_set_role(sessions: None) -> None:
    other = "cli-other@example.com"
    runner.invoke(cli.app, ["create-admin", "--email", other], input=f"{GOOD}\n{GOOD}\n")
    res = runner.invoke(cli.app, ["set-role", "--email", other, "--role", "reviewer"])
    assert res.exit_code == 0, res.output
    user = _get(other)
    assert user is not None and user.role == UserRole.REVIEWER

    assert (
        runner.invoke(cli.app, ["set-role", "--email", "nobody@x.io", "--role", "admin"]).exit_code
        == 1
    )
    assert runner.invoke(cli.app, ["set-role", "--email", other, "--role", "boss"]).exit_code == 2
