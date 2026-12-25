"""The rule extractors against the cases that the TS suite reads too."""

import json
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from arogya_ml.nlp.degrees import parse_frequency, parse_severity
from arogya_ml.nlp.duration import parse_duration
from arogya_ml.nlp.negation import detect_negation
from arogya_ml.nlp.tokens import load, tokenize, words_of

FIXTURES = Path(__file__).parents[2] / "content" / "fixtures" / "nlp"


def cases(name: str) -> Any:
    lines = (FIXTURES / f"{name}.jsonl").read_text("utf-8").splitlines()
    rows = [json.loads(line) for line in lines]
    return pytest.mark.parametrize("case", rows, ids=[row["text"] or "empty" for row in rows])


def spans(text: str, entities: list[str]) -> list[tuple[int, int]]:
    """Where the entities stand, in the order they are given."""
    found, at = [], 0
    for entity in entities:
        start = text.index(entity, at)
        at = start + len(entity)
        found.append((start, at))
    return found


def test_negation_tokens_keep_punctuation_and_original_positions() -> None:
    text = "😷 Jorrrr nai, KASHI ৩.৫ din।"
    tokens = tokenize(text)
    assert [t.text for t in tokens] == ["jor", "nai", ",", "kashi", "3.5", "din", "।"]
    assert [text[t.start : t.end] for t in tokens] == [
        "Jorrrr",
        "nai",
        ",",
        "KASHI",
        "৩.৫",
        "din",
        "।",
    ]


@cases("negation")
def test_negation(case: dict[str, Any]) -> None:
    entities = case["entities"]
    found = detect_negation(
        tokenize(case["text"]), spans(case["text"], [e["text"] for e in entities])
    )
    assert found == [e["negated"] for e in entities]


def test_negation_of_overlapping_spans() -> None:
    assert detect_negation(tokenize("buke betha nai"), [(0, 10), (5, 10), (90, 99)]) == [
        True,
        True,
        False,
    ]


@cases("duration")
def test_duration(case: dict[str, Any]) -> None:
    result = parse_duration(case["text"])
    span = result.span and case["text"][slice(*result.span)]
    assert (result.days, result.vague, span) == (case["days"], case["vague"], case["span"])


@cases("severity")
def test_severity(case: dict[str, Any]) -> None:
    entity = spans(case["text"], [case["entity"]])[0] if case["entity"] else None
    assert parse_severity(case["text"], entity) == case["severity"]


@cases("frequency")
def test_frequency(case: dict[str, Any]) -> None:
    assert parse_frequency(case["text"]) == case["frequency"]


@given(st.text(), st.integers(-3, 40), st.integers(-3, 40))
def test_negation_duration_severity_frequency_never_throw(text: str, start: int, end: int) -> None:
    assert len(detect_negation(tokenize(text), [(start, end)])) == 1
    parse_duration(text)
    parse_severity(text, (start, end))
    parse_frequency(text)


@pytest.mark.parametrize("name", ["negation", "duration", "severity", "frequency"])
def test_negation_duration_severity_frequency_data(name: str) -> None:
    """Each phrase means one thing after normalization, and is short enough to be looked up."""
    data = load(name)
    groups: dict[str, list[list[str]]] = {
        "negation": [data.get("ignore", []), *(c["words"] for c in data.get("cues", []))],
        "duration": [p["words"] for p in data.get("phrases", [])],
        "severity": [data.get("ignore", []), *data.get("levels", {}).values()],
        "frequency": [*data.get("levels", {}).values()],
    }
    seen: dict[tuple[str, ...], int] = {}
    for number, phrases in enumerate(groups[name]):
        for phrase in phrases:
            words = words_of(phrase)
            assert 1 <= len(words) <= 5, phrase
            assert seen.setdefault(words, number) == number, phrase
