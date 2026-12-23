import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.content import pack, service
from app.modules.content.hashing import ContentError
from app.modules.content.models import ContentPack, ContentPackStatus, ReviewDecision
from tests.content.conftest import Approve, edit_json

NOW = datetime(2026, 12, 23, tzinfo=UTC)


async def _import(session: AsyncSession, tree: Path) -> None:
    await service.import_content(session, tree, None)


async def test_pack_has_only_approved_items(
    db_session: AsyncSession, tree: Path, approve: Approve
) -> None:
    await _import(db_session, tree)
    with pytest.raises(ContentError, match="nothing is approved"):
        await pack.build_pack(db_session, "1.0.0", NOW)

    await approve("SYM_FEVER", "fever.en", "disclaimer")
    built = await pack.build_pack(db_session, "1.0.0", NOW)
    data = built.data
    assert (data["version"], data["built_at"]) == ("1.0.0", "2026-12-23T00:00:00+00:00")
    assert [s["code"] for s in data["ontology"]] == ["SYM_FEVER"]
    assert [t["id"] for t in data["templates"]] == ["disclaimer"]
    assert data["safety_rules"] == data["workflows"] == []
    assert {c["lang"] for c in data["guidance_chunks"]} == {"en"}
    assert data["topic_map"] == {"SYM_FEVER": ["fever"]}
    assert built.item_count == 3
    assert "safety_rule:RF_TEST_FEVER" in built.left_out and len(built.left_out) == 6


async def test_changed_item_leaves_the_pack_until_approved_again(
    db_session: AsyncSession, tree: Path, approve: Approve
) -> None:
    await _import(db_session, tree)
    await approve()
    edit_json(tree, "ontology/symptoms.json", lambda d: d[0].update(label_en="Hot"))
    await _import(db_session, tree)
    with pytest.raises(ContentError, match="RF_TEST_FEVER needs symptom:SYM_FEVER"):
        await pack.build_pack(db_session, "1.0.0", NOW)


@pytest.mark.parametrize("approved", ["RF_TEST_FEVER", "demo_screening"])
async def test_unapproved_reference_fails_the_build(
    db_session: AsyncSession, tree: Path, approve: Approve, approved: str
) -> None:
    await _import(db_session, tree)
    await approve(approved)
    with pytest.raises(ContentError, match=f"{approved} needs template:"):
        await pack.build_pack(db_session, "1.0.0", NOW)


async def test_guidance_chunks(db_session: AsyncSession, tree: Path, approve: Approve) -> None:
    path = tree / "guidance" / "fever" / "en.md"
    text = path.read_text("utf-8").replace("Test text.", "Rest. <!-- src: WHO -->", 1)
    path.write_text(text, "utf-8")
    await _import(db_session, tree)
    await approve()
    chunks = (await pack.build_pack(db_session, "1.0.0", NOW)).data["guidance_chunks"]
    assert len(chunks) == 10
    assert next(c for c in chunks if c["id"] == "fever:en:0") == {
        "id": "fever:en:0",
        "slug": "fever",
        "lang": "en",
        "section": "Overview",
        "text": "Rest.",
        "symptom_codes": ["SYM_FEVER"],
        "red_flag_rule_ids": ["RF_TEST_FEVER"],
        "source_names": ["WHO"],
    }


@pytest.mark.parametrize("markdown", ["Lost intro.\n## A\ntext", "## A\n" + "word " * 300])
def test_guidance_that_cannot_be_chunked_is_refused(markdown: str) -> None:
    with pytest.raises(ContentError, match=r"x\.en"):
        pack.split_sections("x.en", markdown)


async def test_approvals_round_trip(
    db_session: AsyncSession, tree: Path, approve: Approve, tmp_path: Path
) -> None:
    await _import(db_session, tree)
    await approve()
    out = tmp_path / "approvals"
    assert await service.export_approvals(db_session, out) == 9
    record = json.loads(next(out.glob("safety_rule.*.json")).read_text("utf-8"))
    assert record.keys() == {
        "item_type",
        "item_id",
        "content_hash",
        "reviewer_name",
        "reviewer_bmdc_no",
        "decision",
        "comment",
        "decided_at",
    }
    before = await pack.build_pack(db_session, "1.0.0", NOW)

    assert (await service.load_approvals(db_session, out)).loaded == 0  # already there
    for row in await db_session.scalars(select(ReviewDecision)):
        await db_session.delete(row)
    await db_session.flush()
    result = await service.load_approvals(db_session, out)
    assert (result.loaded, result.unknown) == (9, 0)
    assert (await pack.build_pack(db_session, "1.0.0", NOW)).data == before.data

    (out / "bad.json").write_text(json.dumps(record | {"reviewer_bmdc_no": ""}), "utf-8")
    with pytest.raises(ContentError, match=r"bad\.json"):
        await service.load_approvals(db_session, out)


async def test_publish_and_manifest(
    db_client: AsyncClient,
    db_session: AsyncSession,
    tree: Path,
    approve: Approve,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    res = await db_client.get("/api/v1/manifest")
    assert res.status_code == 200
    assert res.headers["cache-control"] == "public, max-age=300"
    assert res.json() == {"content_pack": None, "models": [], "min_app_version": "0.1.0"}

    uploads: list[str] = []

    def fake_upload(name: str, data: bytes) -> str:
        uploads.append(name)
        return f"https://hub.example/{name}"

    monkeypatch.setattr(pack, "upload", fake_upload)
    await _import(db_session, tree)
    await approve()
    file, built = await pack.write_pack(db_session, "1.0.0", tmp_path)
    row = await pack.publish_pack(db_session, file)
    assert (row.status, row.item_count) == (ContentPackStatus.PUBLISHED, built.item_count)

    body = (await db_client.get("/api/v1/manifest")).json()
    assert body["content_pack"] == {
        "version": "1.0.0",
        "url": "https://hub.example/content-pack-1.0.0.json",
        "sha256": row.sha256,
        "size": file.stat().st_size,
    }
    with pytest.raises(ContentError, match="already published"):
        await pack.publish_pack(db_session, file)

    # A pack edited by hand, or older than the approvals, never reaches patients.
    file, _ = await pack.write_pack(db_session, "1.0.1", tmp_path)
    file.write_text(file.read_text("utf-8").replace("Fever", "Fewer"), "utf-8")
    with pytest.raises(ContentError, match="build it again"):
        await pack.publish_pack(db_session, file)
    assert uploads == ["content-pack-1.0.0.json"]
    assert len(list(await db_session.scalars(select(ContentPack)))) == 1


async def test_bad_version_is_refused(db_session: AsyncSession, tmp_path: Path) -> None:
    with pytest.raises(ContentError, match=r"X\.Y\.Z"):
        await pack.write_pack(db_session, "../1", tmp_path)
