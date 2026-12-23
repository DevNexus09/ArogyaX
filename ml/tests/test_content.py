import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from openpyxl import load_workbook
from typer.testing import CliRunner

from arogya_ml.cli import app
from arogya_ml.content.items import canonical_hash, load_items
from arogya_ml.content.review import unapproved
from arogya_ml.content.validate import PROFILE_FIELDS, validate_all

REPO = Path(__file__).parents[2]
FIXTURE = Path(__file__).parent / "fixtures" / "content"
runner = CliRunner()

ONTOLOGY = "ontology/symptoms.json"
RULES = "safety/rules.json"
WORKFLOW = "workflows/demo.json"
TEMPLATES = "templates/common.json"


@pytest.fixture
def content(tmp_path: Path) -> Path:
    """A writable copy of the valid tree, checked against the real schemas."""
    root = tmp_path / "content"
    shutil.copytree(FIXTURE, root)
    shutil.copytree(REPO / "content" / "schemas", root / "schemas")
    return root


def edit(root: Path, rel: str, change: Callable[[Any], object]) -> None:
    data = json.loads((root / rel).read_text("utf-8"))
    change(data)
    (root / rel).write_text(json.dumps(data, ensure_ascii=False), "utf-8")


def replace(root: Path, rel: str, old: str, new: str) -> None:
    text = (root / rel).read_text("utf-8")
    assert old in text
    (root / rel).write_text(text.replace(old, new), "utf-8")


def messages(root: Path) -> str:
    return "\n".join(str(issue) for issue in validate_all(root))


def test_valid_tree_has_no_issues(content: Path) -> None:
    assert validate_all(content) == []


def test_repo_content_is_valid() -> None:
    assert validate_all(REPO / "content") == []


# --- hashing -----------------------------------------------------------------


def test_hash_ignores_key_order_but_not_values() -> None:
    assert canonical_hash({"a": 1, "b": "জ্বর"}) == canonical_hash({"b": "জ্বর", "a": 1})
    assert canonical_hash({"a": 1}) != canonical_hash({"a": 2})


def test_hash_ignores_line_ending_style() -> None:
    assert canonical_hash("a\r\nb\n") == canonical_hash("a\nb\n")
    assert canonical_hash("a\nb\n") != canonical_hash("a\nc\n")


def test_hash_is_pinned() -> None:
    # Approvals are keyed by these values: changing the algorithm voids every doctor approval.
    # Expected: printf '{"a":"জ্বর","b":[1,null]}' | shasum -a 256
    assert (
        canonical_hash({"b": [1, None], "a": "জ্বর"})
        == "eb4032d1197d4b54bbb89df5a08f1cfcbfde09501c4eaad9db9a5902cc2db444"
    )


def test_fixture_hashes_are_pinned() -> None:
    # Drift guard: backend/tests/content checks its own copy of the hashing code on the same file.
    pinned = json.loads((FIXTURE.parent / "content_hashes.json").read_text("utf-8"))
    assert {f"{i.type}:{i.id}": i.hash for i in load_items(FIXTURE)[0]} == pinned


# --- schema validity ---------------------------------------------------------


@pytest.mark.parametrize(
    ("rel", "change", "expected"),
    [
        (ONTOLOGY, lambda d: d[0].update(code="FEVER"), "FEVER"),
        (ONTOLOGY, lambda d: d[0].update(body_system="soul"), "soul"),
        (ONTOLOGY, lambda d: d[1].update(uci_feature="height"), "height"),
        (ONTOLOGY, lambda d: d[0].update(extra=1), "extra"),
        (RULES, lambda d: d[0].update(severity="bad"), "bad"),
        (RULES, lambda d: d[0].update(when={"all": []}), "RF_TEST_FEVER"),
        (RULES, lambda d: d[0].update(when={}), "RF_TEST_FEVER"),
        (RULES, lambda d: d[0].update(when={"symptom": "SYM_FEVER", "typo": 1}), "RF_TEST_FEVER"),
        (WORKFLOW, lambda d: d["slots"][0].update(type="enum"), "enum_values"),
        (WORKFLOW, lambda d: d["slots"][0].update(sources=["guess"]), "guess"),
        (
            WORKFLOW,
            lambda d: d["slots"][1].update(sources=["profile:bmi", "answer"]),
            "true_if_gte",
        ),
        (TEMPLATES, lambda d: d[1]["text"].pop("banglish"), "banglish"),
        (TEMPLATES, lambda d: d[1]["text"].update(bn="  "), "go_to_hospital"),
    ],
)
def test_schema_violation_is_reported(
    content: Path, rel: str, change: Callable[[Any], object], expected: str
) -> None:
    edit(content, rel, change)
    assert expected in messages(content)


@pytest.mark.parametrize("text", ["{not json", '"a string"', "[1]"])
def test_unreadable_json_is_reported_not_raised(content: Path, text: str) -> None:
    (content / RULES).write_text(text, "utf-8")
    assert RULES in messages(content)


def test_missing_schemas_never_pass(tmp_path: Path) -> None:
    assert "schema" in messages(tmp_path)


def test_authoring_status_wrapper_is_accepted_and_checked(content: Path) -> None:
    items = json.loads((content / ONTOLOGY).read_text("utf-8"))
    for status, ok in (("ready", True), ("approved", False)):
        (content / ONTOLOGY).write_text(
            json.dumps({"authoring_status": status, "items": items}), "utf-8"
        )
        assert (validate_all(content) == []) is ok


# --- ids and cross-references ------------------------------------------------


@pytest.mark.parametrize("rel", [ONTOLOGY, RULES, TEMPLATES])
def test_duplicate_id_is_reported(content: Path, rel: str) -> None:
    edit(content, rel, lambda d: d.append(d[0]))
    assert "duplicate" in messages(content)


def test_duplicate_id_across_files_is_reported(content: Path) -> None:
    shutil.copy(content / TEMPLATES, content / "templates/other.json")
    assert "duplicate" in messages(content)


def test_duplicate_slot_id_is_reported(content: Path) -> None:
    edit(content, WORKFLOW, lambda d: d["slots"].append(d["slots"][0]))
    assert "duplicate slot" in messages(content)


@pytest.mark.parametrize(
    ("rel", "change", "missing"),
    [
        (RULES, lambda d: d[0].update(template_id="nope"), "nope"),
        (
            RULES,
            lambda d: d[0]["when"]["all"][1].update({"not": {"any": [{"symptom": "SYM_NOPE"}]}}),
            "SYM_NOPE",
        ),
        (WORKFLOW, lambda d: d["entry"]["any_n"].update(symptoms=["SYM_NOPE"]), "SYM_NOPE"),
        (WORKFLOW, lambda d: d["slots"][1].update(sources=["symptom:SYM_NOPE"]), "SYM_NOPE"),
        (WORKFLOW, lambda d: d["slots"][0].update(sources=["profile:salary"]), "salary"),
        (WORKFLOW, lambda d: d["slots"][0].update(question_template_id="nope"), "nope"),
        (WORKFLOW, lambda d: d.update(missing_required_template_id="nope"), "nope"),
        (WORKFLOW, lambda d: d.update(out_of_range_template_id="nope"), "nope"),
    ],
)
def test_broken_reference_is_reported(
    content: Path, rel: str, change: Callable[[Any], object], missing: str
) -> None:
    edit(content, rel, change)
    assert missing in messages(content)


@pytest.mark.parametrize("known", ["SYM_FEVER", "RF_TEST_FEVER"])
def test_broken_guidance_reference_is_reported(content: Path, known: str) -> None:
    replace(content, "guidance/fever/en.md", f"[{known}]", f"[{known}_NOPE]")
    assert f"{known}_NOPE" in messages(content)


def test_profile_fields_exist_in_the_api_contract() -> None:
    contract = json.loads((REPO / "frontend/src/api/openapi.json").read_text("utf-8"))
    assert set(contract["components"]["schemas"]["ProfileOut"]["properties"]) >= PROFILE_FIELDS


# --- templates and guidance --------------------------------------------------


def test_template_over_max_chars_is_reported(content: Path) -> None:
    edit(content, TEMPLATES, lambda d: d[2].update(max_chars=14))
    found = messages(content)
    assert "max_chars" in found
    assert "bn" in found  # 16 characters
    assert "banglish" not in found  # 13 characters


@pytest.mark.parametrize(("slots", "text"), [([], "Hello {name}"), (["name"], "Hello")])
def test_template_slot_mismatch_is_reported(content: Path, slots: list[str], text: str) -> None:
    edit(content, TEMPLATES, lambda d: d[1].update(slots=slots))
    edit(content, TEMPLATES, lambda d: d[1]["text"].update(dict.fromkeys(d[1]["text"], text)))
    assert "slots" in messages(content)


def test_missing_guidance_language_is_reported(content: Path) -> None:
    (content / "guidance/fever/bn.md").unlink()
    assert "bn.md" in messages(content)


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("## Danger signs", "## Other", "Danger signs"),
        ("slug: fever", "slug: cough", "cough"),
        ("https://", "http://", "sources"),
        ("accessed: 2026-12-01", "accessed: last week", "last week"),
        ("authoring_status: draft", "authoring_status: approved", "approved"),
        ("slug: fever", "slug: [fever", "en.md"),
    ],
)
def test_bad_guidance_is_reported(content: Path, old: str, new: str, expected: str) -> None:
    replace(content, "guidance/fever/en.md", old, new)
    assert expected in messages(content)


# --- banned phrases ----------------------------------------------------------

BANNED = [
    "Take 500 mg now",
    "Take 5ml",
    "Take 2 tablets",
    "৫০০ মিলিগ্রাম খান",
    "২টি ট্যাবলেট খান",
    "১ ট্যাবলেট",
    "You have diabetes",
    "If you have a fever, you have dengue",
    "আপনার ডায়াবেটিস হয়েছে",  # decomposed or not, both must match (next test)
    "Diagnosis: flu",
    "We prescribe rest",
]


@pytest.mark.parametrize("phrase", BANNED)
def test_banned_phrase_in_template(content: Path, phrase: str) -> None:
    edit(content, TEMPLATES, lambda d: d[1]["text"].update(en=phrase))
    assert "banned phrase" in messages(content)
    edit(content, TEMPLATES, lambda d: d[1].update(allow_medical_terms=True))
    assert validate_all(content) == []


@pytest.mark.parametrize(
    "phrase", ["If you have a fever, rest", "Do you have a fever?", "Rest if\nyou have a fever"]
)
def test_conditions_and_questions_are_not_banned(content: Path, phrase: str) -> None:
    edit(content, TEMPLATES, lambda d: d[1]["text"].update(en=phrase))
    assert validate_all(content) == []


@pytest.mark.parametrize("ya", ["\u09df", "\u09af\u09bc"])
def test_banned_bangla_phrase_matches_both_unicode_forms(content: Path, ya: str) -> None:
    edit(content, TEMPLATES, lambda d: d[1]["text"].update(bn=f"আপনার জ্বর হ{ya}েছে"))
    assert "banned phrase" in messages(content)


def test_banned_phrase_in_guidance_body_and_title(content: Path) -> None:
    replace(content, "guidance/fever/en.md", "Test text.", "Take 500 mg.")
    assert "banned phrase" in messages(content)


@pytest.mark.parametrize(
    ("rel", "change"),
    [
        (ONTOLOGY, lambda d: d[0].update(label_en="Diagnosed fever")),
        (WORKFLOW, lambda d: d.update(title="Diabetes diagnosis")),
    ],
)
def test_banned_phrase_in_labels(content: Path, rel: str, change: Callable[[Any], object]) -> None:
    edit(content, rel, change)
    assert "banned phrase" in messages(content)


# --- approvals and review export ---------------------------------------------


def approve(root: Path, name: str, decision: str, at: str, **over: str) -> None:
    item = next(i for i in load_items(root)[0] if i.id == "disclaimer")
    record = {
        "item_type": "template",
        "item_id": item.id,
        "content_hash": item.hash,
        "reviewer_name": "Test Reviewer",
        "reviewer_bmdc_no": "A-00000",
        "decision": decision,
        "comment": "",
        "decided_at": at,
    } | over
    (root / "approvals" / f"{name}.json").parent.mkdir(exist_ok=True)
    (root / "approvals" / f"{name}.json").write_text(json.dumps(record), "utf-8")


def pending(root: Path) -> set[str]:
    return {item.id for item in unapproved(root)}


def test_everything_is_unapproved_without_approvals(content: Path) -> None:
    assert pending(content) == {
        "SYM_FEVER",
        "SYM_POLYURIA",
        "RF_TEST_FEVER",
        "demo_screening",
        "disclaimer",
        "go_to_hospital",
        "q_demo",
        "fever.bn",
        "fever.en",
    }


def test_approval_covers_only_the_exact_content(content: Path) -> None:
    approve(content, "a", "approved", "2026-12-01T10:00:00Z")
    assert validate_all(content) == []
    assert "disclaimer" not in pending(content)
    edit(content, TEMPLATES, lambda d: d[0].update(max_chars=61))
    assert "disclaimer" in pending(content)


def test_latest_decision_wins(content: Path) -> None:
    approve(content, "b", "approved", "2026-12-01T10:00:00Z")
    approve(content, "a", "changes_requested", "2026-12-01T10:00:00.500Z")
    assert "disclaimer" in pending(content)


def test_invalid_approval_is_reported_and_ignored(content: Path) -> None:
    approve(content, "a", "approved", "2026-12-01T10:00:00Z", reviewer_bmdc_no="")
    assert "approvals/a.json" in messages(content)
    assert "disclaimer" in pending(content)


def test_impossible_approval_date_is_reported_and_ignored(content: Path) -> None:
    approve(content, "a", "approved", "2026-02-30T10:00:00Z")
    assert "approvals/a.json" in messages(content)
    assert "disclaimer" in pending(content)


def test_export_review_writes_one_row_per_item(content: Path, tmp_path: Path) -> None:
    out = tmp_path / "new" / "review.xlsx"
    args = ["content", "export-review", "--type", "template", "--out", str(out)]
    result = runner.invoke(app, [*args, "--content-dir", str(content)])
    assert result.exit_code == 0, result.output
    book = load_workbook(out)
    assert book.sheetnames == ["template"]
    rows = list(book["template"].values)
    assert rows[0] == ("id", "hash", "bn", "en", "banglish", "sources", "decision", "comment")
    assert len(rows) == 4
    assert rows[1][0] == "disclaimer"
    assert rows[1][3] == "This is not a diagnosis."


def test_export_review_defaults_to_a_sheet_per_type(content: Path, tmp_path: Path) -> None:
    out = tmp_path / "review.xlsx"
    result = runner.invoke(
        app, ["content", "export-review", "--out", str(out), "--content-dir", str(content)]
    )
    assert result.exit_code == 0, result.output
    book = load_workbook(out)
    assert book.sheetnames == ["symptom", "safety_rule", "workflow", "template", "guidance"]
    by_id = {row[0]: row for row in book["guidance"].values}
    assert "পরীক্ষার লেখা" in str(by_id["fever.bn"][2])
    assert by_id["fever.bn"][3] is None
    assert by_id["fever.en"][5] == "WHO: https://www.who.int/"
    assert "SYM_FEVER" in str(list(book["safety_rule"].values)[1][3])


# --- CLI ---------------------------------------------------------------------


def test_cli_validate_exit_codes(content: Path) -> None:
    good = runner.invoke(app, ["content", "validate", str(content)])
    assert good.exit_code == 0, good.output
    assert "9 items" in good.output
    edit(content, RULES, lambda d: d[0].update(template_id="nope"))
    bad = runner.invoke(app, ["content", "validate", str(content)])
    assert bad.exit_code == 1
    assert "[RF_TEST_FEVER]" in bad.output


def test_cli_approvals_status_lists_pending(content: Path) -> None:
    approve(content, "a", "approved", "2026-12-01T10:00:00Z")
    result = runner.invoke(app, ["content", "approvals-status", "--content-dir", str(content)])
    assert result.exit_code == 0, result.output
    assert "q_demo" in result.output
    assert "disclaimer" not in result.output


@pytest.mark.parametrize("command", ["approvals-status", "export-review"])
def test_cli_refuses_unreadable_content(content: Path, tmp_path: Path, command: str) -> None:
    (content / RULES).write_text("{", "utf-8")
    args = ["content", command, "--content-dir", str(content)]
    if command == "export-review":
        args += ["--out", str(tmp_path / "r.xlsx")]
    result = runner.invoke(app, args)
    assert result.exit_code == 1
    assert RULES in result.output
