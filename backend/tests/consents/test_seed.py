from pathlib import Path

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.consents.models import ConsentKind, ConsentText, ConsentTextStatus
from app.modules.consents.seed import (
    CONSENTS_DIR,
    SeedError,
    parse_consent_file,
    seed_consent_texts,
)
from app.modules.users.models import Locale


def _write(folder: Path, body: str = "Plain text.", version: int = 1, **meta: str) -> Path:
    fm = {"kind": "online_ai", "version": str(version), "locale": "en", "authoring_status": "draft"}
    fm |= meta
    path = folder / f"{fm['kind']}.{fm['locale']}.md"
    header = "\n".join(f"{k}: {v}" for k, v in fm.items())
    path.write_text(f"---\n{header}\n---\n{body}\n", encoding="utf-8")
    return path


def test_repo_consent_files_parse() -> None:
    parsed = [parse_consent_file(p) for p in sorted(CONSENTS_DIR.glob("*.*.md"))]
    assert {(c.kind, c.locale) for c in parsed} == {(k, loc) for k in ConsentKind for loc in Locale}
    assert all(c.body.strip() for c in parsed)


@pytest.mark.parametrize(
    "text",
    [
        "no front matter",
        "---\nkind: online_ai\nversion: 1\nlocale: en\n---\n",  # empty body
        "---\nkind: marketing\nversion: 1\nlocale: en\n---\nx\n",
        "---\nkind: online_ai\nversion: one\nlocale: en\n---\nx\n",
        "---\nkind: online_ai\nversion: 1\nlocale: fr\n---\nx\n",
    ],
)
def test_parse_rejects_bad_files(tmp_path: Path, text: str) -> None:
    path = tmp_path / "online_ai.en.md"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(SeedError):
        parse_consent_file(path)


async def _rows(db: AsyncSession) -> list[ConsentText]:
    db.expire_all()
    return list((await db.scalars(select(ConsentText).order_by(ConsentText.version))).all())


async def test_seed_inserts_drafts_and_is_idempotent(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    _write(tmp_path, authoring_status="ready")  # file intent never sets review status
    assert await seed_consent_texts(db_session, tmp_path) == {"created": 1, "updated": 0}
    assert await seed_consent_texts(db_session, tmp_path) == {"created": 0, "updated": 0}
    (row,) = await _rows(db_session)
    assert row.status == ConsentTextStatus.DRAFT and row.body == "Plain text."


async def test_seed_updates_draft_body(db_session: AsyncSession, tmp_path: Path) -> None:
    _write(tmp_path)
    await seed_consent_texts(db_session, tmp_path)
    _write(tmp_path, body="Better wording.")
    assert await seed_consent_texts(db_session, tmp_path) == {"created": 0, "updated": 1}
    assert (await _rows(db_session))[0].body == "Better wording."


async def test_seed_refuses_to_change_reviewed_version(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    _write(tmp_path)
    await seed_consent_texts(db_session, tmp_path)
    await db_session.execute(update(ConsentText).values(status=ConsentTextStatus.APPROVED))
    await db_session.commit()  # the seeder's rollback must not undo the approval
    _write(tmp_path, body="Sneaky change.")
    with pytest.raises(SeedError, match="bump"):
        await seed_consent_texts(db_session, tmp_path)

    _write(tmp_path, body="Sneaky change.", version=2)  # the right way: a new version
    assert await seed_consent_texts(db_session, tmp_path) == {"created": 1, "updated": 0}
    assert [r.status for r in await _rows(db_session)] == [
        ConsentTextStatus.APPROVED,
        ConsentTextStatus.DRAFT,
    ]
