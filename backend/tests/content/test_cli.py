"""The commands end to end on the real test database (no per-test rollback), so rows are removed."""

import asyncio
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.pool import NullPool
from typer.testing import CliRunner

from app import cli
from app.core.db import build_engine
from app.modules.content.models import ContentItem, ContentPack, ContentVersion, ReviewDecision

runner = CliRunner()


@pytest.fixture
def sessions(database_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    def factory() -> async_sessionmaker[AsyncSession]:
        engine = build_engine(database_url, poolclass=NullPool)
        return async_sessionmaker(engine, expire_on_commit=False)

    monkeypatch.setattr(cli, "_sessions", factory)
    yield

    async def cleanup() -> None:
        async with factory()() as s:
            for model in (ReviewDecision, ContentVersion, ContentItem, ContentPack):
                await s.execute(delete(model))
            await s.commit()

    asyncio.run(cleanup())


def _run(*args: str | Path) -> tuple[int, str]:
    res = runner.invoke(cli.app, ["content", *map(str, args)])
    return res.exit_code, res.output


def test_content_commands(sessions: None, tree: Path, tmp_path: Path) -> None:
    code, out = _run("import", "--path", tree)
    assert code == 0 and "9 new items, 9 new versions" in out
    (tree / "safety" / "rules.json").unlink()
    assert "still in use" in _run("import", "--path", tree)[1]
    assert (
        "retired: safety_rule:RF_TEST_FEVER"
        in _run("import", "--path", tree, "--retire-missing")[1]
    )

    approvals = tmp_path / "approvals"
    assert "0 decisions" in _run("export-approvals", "--out", approvals)[1]
    assert "0 decisions loaded" in _run("load-approvals", "--path", approvals)[1]

    code, out = _run("build-pack", "--out", tmp_path, "--version", "1.0.0")
    assert code == 1 and "nothing is approved" in out and "Traceback" not in out
    (tmp_path / "x.json").write_text("{}", "utf-8")
    code, out = _run("publish-pack", "--file", tmp_path / "x.json")
    assert code == 1 and "not a content pack" in out
