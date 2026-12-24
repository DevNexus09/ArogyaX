import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from arogya_ml.cli import app
from arogya_ml.labeling.cli_labeler import label_file
from arogya_ml.labeling.labelstudio import convert
from arogya_ml.labeling.rows import build_row, problems
from arogya_ml.synth.generate import read_batch
from arogya_ml.testset import FreezeError, find_leaks, freeze, minimums

CODES = {"SYM_FEVER": ["fever", "jor"], "SYM_COUGH": ["cough", "kashi"]}


def symptom(
    text: str, words: str, code: str = "SYM_FEVER", negated: bool = False
) -> dict[str, Any]:
    start = text.index(words)
    return {"start": start, "end": start + len(words), "label": "SYMPTOM", "code": code,
            "negated": negated}  # fmt: skip


def good_rows() -> list[dict[str, Any]]:
    """The smallest set that meets every minimum."""
    rows = []
    for n in range(300):
        text = f"fever and cough case {n}"
        entities = [symptom(text, "fever", negated=n < 60)]
        if n < 40:
            entities.append(symptom(text, "cough", "SYM_COUGH"))
        rows.append(build_row(
            f"hw-{n:04d}", text, ["bn", "en", "banglish", "mixed"][n % 4],
            "emergency" if n < 30 else "report_symptom", entities, source="handwritten",
        ))  # fmt: skip
    return rows


def write(path: Path, rows: list[dict[str, Any]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8")
    return path


@pytest.fixture
def data(tmp_path: Path) -> Path:
    (tmp_path / "MANIFEST.json").write_text("{}\n", "utf-8")
    write(tmp_path / "test_handwritten" / "labels.jsonl", good_rows())
    write(tmp_path / "synthetic" / "batch_01.jsonl", [{"id": "syn-1", "text": "my knee hurts"}])
    return tmp_path


# -- labeler ------------------------------------------------------------------------------------


def answers(*lines: str) -> Any:
    queue = iter(lines)
    return lambda _prompt: next(queue)


ONE = ("banglish", "report_symptom", "jor", "SYMPTOM", "jor", "n", "", "3", "severe", "")
TWO = ("banglish", "answer_no", "", "", "", "", "")


def test_labeler_writes_the_task_5_1_schema(tmp_path: Path) -> None:
    raw = tmp_path / "raw.txt"
    raw.write_text("amar jor 3 din\n\nna re bhai\namar jor 3 din\n", "utf-8")
    out = tmp_path / "labels.jsonl"
    assert label_file(raw, out, "handwritten", CODES, answers(*ONE, *TWO)) == 0
    first, second = read_batch(out)
    assert first == {
        "id": "handwritten-0001", "text": "amar jor 3 din", "lang": "banglish",
        "intent": "report_symptom",
        "entities": [{"start": 5, "end": 8, "label": "SYMPTOM", "code": "SYM_FEVER",
                      "negated": False}],
        "duration_days": 3, "severity": "severe", "source": "handwritten",
    }  # fmt: skip
    assert (second["id"], second["entities"]) == ("handwritten-0003", [])


def test_labeler_resumes_undoes_and_asks_again_after_a_bad_answer(tmp_path: Path) -> None:
    raw = tmp_path / "raw.txt"
    raw.write_text("amar jor 3 din\nna re bhai\n", "utf-8")
    out = tmp_path / "labels.jsonl"
    assert label_file(raw, out, "handwritten", CODES, answers(*ONE, ":q")) == 1
    assert len(read_batch(out)) == 1
    redo = ("klingon", "en", *ONE[1:2], "not in text", *ONE[2:])
    assert label_file(raw, out, "handwritten", CODES, answers(":u", *redo, *TWO)) == 0
    assert [r["lang"] for r in read_batch(out)] == ["en", "banglish"]


# -- row checks ---------------------------------------------------------------------------------


def test_problems_catches_bad_labels() -> None:
    text = "fever and cough"
    ok = build_row(
        "a", text, "en", "report_symptom", [symptom(text, "fever")], source="handwritten"
    )
    assert problems(ok, CODES) == []
    for change in (
        {"lang": "fr"},
        {"intent": "nope"},
        {"severity": "huge"},
        {"duration_days": -1},
        {"entities": [symptom(text, "fever", "SYM_NOPE")]},
        {"entities": [symptom(text, "fever and"), symptom(text, "and cough")]},
        {"entities": [{"start": 5, "end": 9, "label": "SEX"}]},
        {"entities": [{"start": 10, "end": 99, "label": "SEX"}]},
        {"entities": [{"start": 0, "end": 5, "label": "SEX", "code": "SYM_FEVER"}]},
    ):
        assert problems(ok | change, CODES), change


# -- Label Studio -------------------------------------------------------------------------------


def region(rid: str, kind: str, name: str, value: dict[str, Any]) -> dict[str, Any]:
    return {"id": rid, "type": kind, "from_name": name, "to_name": "text", "value": value}


def test_convert_label_studio_export() -> None:
    text = "😷 amar jor  nai, 3 din kashi"
    # Browser offsets count the emoji as two.
    export = [{
        "id": 7,
        "data": {"text": text},
        "annotations": [
            {"was_cancelled": True, "result": []},
            {"was_cancelled": False, "result": [
                region("x", "choices", "lang", {"choices": ["banglish"]}),
                region("y", "choices", "intent", {"choices": ["report_symptom"]}),
                region("z", "number", "duration_days", {"number": 3}),
                region("b", "labels", "label",
                       {"start": 24, "end": 29, "text": "kashi", "labels": ["SYMPTOM"]}),
                region("b", "textarea", "code", {"text": ["SYM_COUGH"]}),
                region("a", "labels", "label",
                       {"start": 8, "end": 12, "text": "jor ", "labels": ["SYMPTOM"]}),
                region("a", "textarea", "code", {"text": ["jor"]}),
                region("a", "choices", "negated", {"choices": ["negated"]}),
            ]},
        ],
    }, {"id": 8, "data": {"text": "skipped"}, "annotations": []}]  # fmt: skip
    (row,) = convert(export, "handwritten", CODES)
    spans = [(row["text"][e["start"] : e["end"]], e["code"], e["negated"]) for e in row["entities"]]
    assert spans == [("jor", "SYM_FEVER", True), ("kashi", "SYM_COUGH", False)]
    assert (row["id"], row["duration_days"]) == ("handwritten-ls-7", 3)
    assert problems(row, CODES) == []


def test_convert_rejects_a_span_that_is_not_in_the_text() -> None:
    export = [{"id": 1, "data": {"text": "jor"}, "annotations": [{"result": [
        region("x", "choices", "lang", {"choices": ["banglish"]}),
        region("y", "choices", "intent", {"choices": ["report_symptom"]}),
        region("a", "labels", "label", {"start": 0, "end": 3, "text": "xyz", "labels": ["SEX"]}),
    ]}]}]  # fmt: skip
    with pytest.raises(ValueError, match="task 1"):
        convert(export, "handwritten", CODES)


# -- stats, freeze, leakage ---------------------------------------------------------------------


def test_minimums_pass_exactly_at_the_limit_and_fail_below() -> None:
    rows = good_rows()
    assert all(actual >= wanted for _, actual, wanted in minimums(rows))
    short = {what for what, actual, wanted in minimums(rows[1:]) if actual < wanted}
    assert short == {"total", "bn", "negated", "multi-symptom", "emergency"}


def test_frozen_version_cannot_be_overwritten(data: Path) -> None:
    folder = data / "test_handwritten"
    frozen = freeze(folder, 1, CODES)
    before = frozen.read_bytes()
    assert list(json.loads((data / "MANIFEST.json").read_text("utf-8"))) == [
        "test_handwritten/test_v1.jsonl"
    ]
    with pytest.raises(FreezeError, match="already frozen"):
        freeze(folder, 1, CODES)
    frozen.unlink()  # deleting the file does not free the version
    with pytest.raises(FreezeError, match="already frozen"):
        freeze(folder, 1, CODES)
    assert freeze(folder, 2, CODES).read_bytes() == before


def test_freeze_refuses_short_leaky_or_llm_written_sets(data: Path) -> None:
    folder = data / "test_handwritten"
    rows = good_rows()
    write(folder / "labels.jsonl", rows[1:])
    with pytest.raises(FreezeError, match="total"):
        freeze(folder, 1, CODES)
    write(folder / "labels.jsonl", [r | {"source": "llm"} for r in rows])
    with pytest.raises(FreezeError, match="source"):
        freeze(folder, 1, CODES)
    write(folder / "labels.jsonl", rows)
    write(data / "synthetic" / "batch_01.jsonl", [{"id": "syn-1", "text": rows[5]["text"]}])
    with pytest.raises(FreezeError, match="training"):
        freeze(folder, 1, CODES)
    assert not (folder / "test_v1.jsonl").exists()


def test_leakage_finds_same_and_near_same_text() -> None:
    train = [{"id": "s1", "text": "Amar teen din dhore khub jor, matha betha!"}]
    leaky = [
        "amar teen din dhore khub jor matha betha",
        "amar teen din dhore khub jor, matha betha re",
    ]
    fine = ["amar jor", "pet kharap kal theke"]
    test = [{"id": t, "text": t} for t in leaky + fine]
    assert [leak[0] for leak in find_leaks(test, train)] == leaky


def test_check_leakage_command(data: Path) -> None:
    def run() -> int:
        return CliRunner().invoke(app, ["testset", "check-leakage", "--data", str(data)]).exit_code

    assert run() == 1  # nothing frozen: a guard that checks nothing must not pass
    freeze(data / "test_handwritten", 1, CODES)
    assert run() == 0
    frozen = data / "test_handwritten" / "test_v1.jsonl"
    original = frozen.read_bytes()
    frozen.write_bytes(original.replace(b"case 9", b"case 0", 1))
    assert run() == 1  # edited after freezing
    frozen.write_bytes(original)
    write(data / "synthetic" / "batch_02.jsonl", [{"id": "s", "text": "Fever and cough, case 7"}])
    assert run() == 1
