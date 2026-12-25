import json
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from arogya_ml.nlp.lexicon import Entity, Match, ModelSpan, edits, load_lexicon
from arogya_ml.nlp.normalize import normalize

FIXTURE = Path(__file__).parents[2] / "content" / "fixtures" / "nlp" / "lexicon.jsonl"
ROWS: list[dict[str, Any]] = [json.loads(line) for line in FIXTURE.read_text("utf-8").splitlines()]
LEXICON = load_lexicon()


def cases(kind: str) -> Any:
    rows = [r for r in ROWS if r["kind"] == kind]
    return pytest.mark.parametrize("case", rows, ids=[r.get("name", r["text"]) for r in rows])


@cases("match")
def test_match(case: dict[str, Any]) -> None:
    text = normalize(case["text"]).text
    found = [
        {
            "text": text[m.start : m.end],
            "code": m.code,
            "score": round(m.score, 4),
            "variant": m.variant,
        }
        for m in LEXICON.match(text)
    ]
    assert found == case["found"]


@cases("resolve")
def test_resolve(case: dict[str, Any]) -> None:
    assert LEXICON.resolve(normalize(case["text"]).text) == case["code"]


@cases("merge")
def test_merge(case: dict[str, Any]) -> None:
    model = [ModelSpan(**m) for m in case["model"]]
    lexicon = [Match(**m) for m in case["lexicon"]]
    merged = LEXICON.merge_entities(model, lexicon, case["text"])
    assert merged == [Entity(**e) for e in case["merged"]]


@pytest.mark.parametrize(
    ("a", "b", "n"),
    [
        ("jor", "jor", 0),
        ("abcd", "abdc", 1),
        ("abcd", "acd", 1),
        ("abcd", "xbcde", 2),
        ("", "ab", 2),
    ],
)
def test_edits_counts_a_swap_as_one(a: str, b: str, n: int) -> None:
    assert edits(a, b) == edits(b, a) == n


@given(st.text())
def test_lexicon_never_throws(text: str) -> None:
    clean = normalize(text).text
    for m in LEXICON.match(clean):
        assert clean[m.start : m.end].strip() and 0 < m.score <= 1
    LEXICON.resolve(clean)
