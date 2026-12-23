import json
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.consents.models import ConsentText, ConsentTextStatus
from app.modules.content import service
from app.modules.content.hashing import ContentError, load_items
from app.modules.content.models import ContentItem, ContentVersion
from tests.content.conftest import (
    CONSENT,
    FIXTURES,
    REPO,
    Approve,
    add_consent,
    current_version,
    edit_json,
)

RULES = "safety/rules.json"


def test_hashes_match_the_ml_package() -> None:
    pinned = json.loads((FIXTURES / "content_hashes.json").read_text("utf-8"))
    items = load_items(FIXTURES / "content")
    assert {f"{i.type.value}:{i.key}": i.hash for i in items} == pinned


def test_repo_content_loads() -> None:
    types = {i.type.value for i in load_items(REPO / "content")}
    assert types == {"symptom", "safety_rule", "workflow", "template", "guidance", "consent_text"}


@pytest.mark.parametrize(
    ("rel", "text", "expected"),
    [
        (RULES, "{", "rules.json"),
        (RULES, '[{"id": "../x"}]', "bad or missing id"),
        (RULES, '[{"id": "A"}, {"id": "A"}]', "duplicate"),
        ("guidance/fever/bn.md", "no front-matter", "front-matter"),
    ],
)
def test_unreadable_content_is_refused(tree: Path, rel: str, text: str, expected: str) -> None:
    (tree / rel).write_text(text, "utf-8")
    with pytest.raises(ContentError, match=expected):
        load_items(tree)


async def test_import_is_idempotent(db_session: AsyncSession, tree: Path) -> None:
    first = await service.import_content(db_session, tree, "abc123")
    assert first.new_items == 9 and first.new_versions == 9
    again = await service.import_content(db_session, tree, "def456")
    assert again.new_items == again.new_versions == 0
    assert await db_session.scalar(select(func.count()).select_from(ContentVersion)) == 9
    version = await current_version(db_session, "fever.en")
    assert version.source_commit == "abc123"
    assert version.body["lang"] == "en"
    assert version.body["frontmatter"]["sources"][0]["accessed"] == "2026-12-01"
    assert version.body["markdown"].startswith("## Overview")


async def test_changed_file_becomes_a_new_version(
    db_session: AsyncSession, tree: Path, approve: Approve
) -> None:
    await service.import_content(db_session, tree, None)
    await approve()
    original = (tree / RULES).read_text("utf-8")
    edit_json(tree, RULES, lambda d: d[0].update(version=2))
    result = await service.import_content(db_session, tree, None)
    assert (result.new_items, result.new_versions) == (0, 1)
    queue = await service.review_queue(db_session, status=service.ReviewStatus.IN_REVIEW)
    assert [row.item_key for row in queue] == ["RF_TEST_FEVER"]

    # Going back to the approved wording brings its approval back, with no third version.
    (tree / RULES).write_text(original, "utf-8")
    assert (await service.import_content(db_session, tree, None)).new_versions == 0
    assert not await service.review_queue(db_session, status=service.ReviewStatus.IN_REVIEW)


async def test_missing_items_are_kept_unless_retired(db_session: AsyncSession, tree: Path) -> None:
    await service.import_content(db_session, tree, None)
    rules = (tree / RULES).read_text("utf-8")
    (tree / RULES).write_text("[]", "utf-8")
    result = await service.import_content(db_session, tree, None)
    assert result.missing == ["safety_rule:RF_TEST_FEVER"] and not result.retired
    assert len(await service.review_queue(db_session)) == 9

    result = await service.import_content(db_session, tree, None, retire_missing=True)
    assert result.retired == ["safety_rule:RF_TEST_FEVER"]
    assert len(await service.review_queue(db_session)) == 8
    assert await db_session.scalar(select(func.count()).select_from(ContentItem)) == 9

    (tree / RULES).write_text(rules, "utf-8")  # back in the files: back in the queue
    await service.import_content(db_session, tree, None)
    assert len(await service.review_queue(db_session)) == 9


async def test_approving_a_consent_text_makes_it_grantable(
    db_session: AsyncSession, tree: Path, approve: Approve
) -> None:
    add_consent(tree)
    await service.import_content(db_session, tree, None)
    await approve("online_ai.en")
    row = (await db_session.scalars(select(ConsentText))).one()
    assert (row.status, row.body) == (ConsentTextStatus.APPROVED, "Test text.")

    # Patients may have agreed to version 1: its wording is frozen.
    add_consent(tree, CONSENT.replace("Test text.", "Other text."))
    with pytest.raises(ContentError, match="bump"):
        await service.import_content(db_session, tree, None)

    add_consent(tree, CONSENT.replace("Test text.", "Other.").replace("version: 1", "version: 2"))
    await service.import_content(db_session, tree, None)
    await approve("online_ai.en")
    bodies = await db_session.scalars(select(ConsentText.body).order_by(ConsentText.version))
    assert list(bodies) == ["Test text.", "Other."]
