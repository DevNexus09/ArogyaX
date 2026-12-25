import json
from pathlib import Path
from typing import Any

import pytest

from arogya_ml.nlp.langid import buckets, identify
from arogya_ml.nlp.normalize import normalize
from arogya_ml.nlp.train_langid import DATA, accuracy, train, training_texts

CONTENT = Path(__file__).parents[2] / "content"
CASES: list[dict[str, Any]] = [
    json.loads(line)
    for line in (CONTENT / "fixtures/nlp/langid.jsonl").read_text("utf-8").splitlines()
]


@pytest.mark.parametrize("case", CASES, ids=[case["input"] for case in CASES])
def test_shared_case(case: dict[str, Any]) -> None:
    result = identify(normalize(case["input"]).text)
    assert result.lang == case["lang"]
    assert result.confidence == pytest.approx(case["confidence"], abs=1e-6)


@pytest.mark.parametrize(
    ("bengali", "latin", "lang"),
    [(86, 14, "bn"), (85, 15, "mixed"), (60, 40, "mixed"), (15, 85, "mixed")],
)
def test_script_shares(bengali: int, latin: int, lang: str) -> None:
    assert identify("ক" * bengali + " " + "a" * latin) == (lang, 1.0)


def test_a_little_bengali_goes_to_the_classifier() -> None:
    assert identify("ক" * 14 + " " + "a" * 86).lang in ("en", "banglish")


def test_buckets_are_fnv1a_of_each_distinct_1_to_4_gram() -> None:
    # Published FNV-1a 32-bit values: "a" = e40c292c. The rest were worked out by hand below.
    def fnv(data: bytes) -> int:
        value = 0x811C9DC5
        for byte in data:
            value = (value ^ byte) * 0x01000193 % 2**32
        return value

    assert fnv(b"a") == 0xE40C292C
    assert fnv(b"foobar") == 0xBF9CF968
    grams = [" ", " a", " a ", "a", "a "]  # the text is " a ", so " " comes twice
    assert list(buckets("a")) == [fnv(g.encode()) % 2**18 for g in grams]
    assert fnv("ক".encode()) % 2**18 in buckets("ক")


def test_training_uses_no_test_set_text() -> None:
    rows = [
        json.loads(line)
        for path in DATA.glob("test_*/test_v*.jsonl")
        for line in path.read_text("utf-8").splitlines()
    ]
    synthetic_and_ontology = {text for text, _ in training_texts()}
    long_rows = [t for r in rows if len(t := normalize(r["text"]).text) > 20]
    assert long_rows
    assert synthetic_and_ontology.isdisjoint(long_rows)


def test_train_learns_and_is_repeatable() -> None:
    texts = [
        *[(t, "banglish") for t in ("amar jor", "matha betha", "jor nai", "amar matha")],
        *[(t, "en") for t in ("my fever", "the headache", "no fever", "my head")],
    ]
    model = train(texts)
    assert model == train(texts)
    assert all(weight for weight in model["weights"].values())
    assert identify("amar betha", model).lang == "banglish"
    assert identify("the fever", model).lang == "en"


def test_accuracy_per_language() -> None:
    rows = [{"text": "আমার জ্বর", "lang": "bn"}, {"text": "আমার জ্বর", "lang": "mixed"}]
    assert accuracy(rows) == {"bn": (1, 1), "mixed": (0, 1)}
