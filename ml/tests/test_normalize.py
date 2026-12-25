import json
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from arogya_ml.nlp.normalize import normalize

CONTENT = Path(__file__).parents[2] / "content"
DATA = json.loads((CONTENT / "nlp/normalization.json").read_text("utf-8"))
CASES: list[dict[str, Any]] = [
    json.loads(line)
    for line in (CONTENT / "fixtures/nlp/normalize.jsonl").read_text("utf-8").splitlines()
]
# Plain st.text() almost never builds the sequences that the rules are about.
TRICKY = "aAkrহরযজড়কািেোৌৗ়্ঁ০৩39\u200c\u200d\u200b'’.?,। \n😷é\u0301"  # noqa: RUF001
WORDS = [w for kept, others in DATA["variants"].items() for w in (kept, *others)]
MESSAGES = st.one_of(
    st.text(),
    st.text(alphabet=TRICKY),
    st.lists(st.sampled_from([*WORDS, *TRICKY]), max_size=12).map("".join),
    st.lists(st.sampled_from([*WORDS, *TRICKY]), max_size=12).map(" ".join),
)


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
def test_shared_case(case: dict[str, Any]) -> None:
    result = normalize(case["input"])
    assert (result.text, result.offsets) == (case["text"], case["offsets"])


@given(MESSAGES)
def test_properties(message: str) -> None:
    text, offsets = normalize(message)
    assert len(offsets) == len(text)
    assert offsets == sorted(offsets)
    assert all(0 <= i < len(message) for i in offsets)
    assert normalize(text).text == text
    assert unicodedata.is_normalized("NFC", text)


def test_a_span_maps_back_to_the_original_words() -> None:
    message = "😷 AMR  khubbbb  proshabbb,jala"
    text, offsets = normalize(message)
    assert text == "amar khub prosrab jala"

    def original(word: str) -> str:
        start = text.index(word)
        return message[offsets[start] : offsets[start + len(word)]]  # the space after the word

    assert [original(w) for w in ("amar", "khub", "prosrab")] == ["AMR", "khubbbb", "proshabbb"]


def test_each_spelling_belongs_to_one_kept_word() -> None:
    others = Counter(w for group in DATA["variants"].values() for w in group)
    assert [w for w, n in others.items() if n > 1] == []
    assert others.keys().isdisjoint(DATA["variants"])


def test_variants_do_not_merge_two_symptoms() -> None:
    items = json.loads((CONTENT / "ontology/symptoms.json").read_text("utf-8"))["items"]
    before: dict[str, set[str]] = {}
    after: dict[str, set[str]] = {}
    for s in items:
        for wording in (*s["en_variants"], *s["bn_variants"], *s["banglish_variants"]):
            before.setdefault(wording.lower(), set()).add(s["code"])
            after.setdefault(normalize(wording).text, set()).add(s["code"])
    known = {frozenset(codes) for codes in before.values() if len(codes) > 1}
    merged = {text: codes for text, codes in after.items() if len(codes) > 1}
    assert {t: c for t, c in merged.items() if frozenset(c) not in known} == {}
