from typing import Any

from arogya_ml.nlp.model.data import (
    IGNORE,
    TAGS,
    align_labels,
    decode_spans,
    first_tokens,
    split_rows,
    to_example,
    word_tags,
)


def row(text: str, *entities: tuple[int, int, str], **more: Any) -> dict[str, Any]:
    spans = [{"start": s, "end": e, "label": label} for s, e, label in entities]
    return {"text": text, "intent": "report_symptom", "lang": "en", "entities": spans, **more}


def test_example_uses_normalized_text_and_moves_the_spans() -> None:
    # normalize() drops the comma and lowers the case, so later spans shift.
    text = "Hello,   Matha betha 3 din"
    example = to_example(row(text, (9, 20, "SYMPTOM"), (21, 26, "DURATION")))
    assert [example.text[s:e] for s, e, _ in example.spans] == ["matha betha", "3 din"]
    assert example.tags == ["O", "B-SYMPTOM", "I-SYMPTOM", "B-DURATION", "I-DURATION"]


def test_a_word_that_is_partly_in_a_span_counts() -> None:
    assert word_tags("jorer kotha", [(0, 3, "SYMPTOM")]) == ["B-SYMPTOM", "O"]


def test_adjacent_spans_with_the_same_label_stay_separate() -> None:
    spans = [(0, 3, "SYMPTOM"), (4, 9, "SYMPTOM")]
    assert word_tags("jor kashi", spans) == ["B-SYMPTOM", "B-SYMPTOM"]


def test_only_the_first_sub_token_of_a_word_gets_a_label() -> None:
    # <s> mat ##ha _betha _3 </s>; the third token's range starts with the space
    offsets = [(0, 0), (0, 3), (3, 5), (5, 11), (12, 13), (0, 0)]
    assert first_tokens("matha betha 3", offsets) == [1, 3, 4]
    labels = align_labels("matha betha 3", ["B-SYMPTOM", "I-SYMPTOM", "O"], offsets)
    b, i, o = (TAGS.index(t) for t in ("B-SYMPTOM", "I-SYMPTOM", "O"))
    assert labels == [IGNORE, b, IGNORE, i, o, IGNORE]


def test_words_cut_off_by_max_len_have_no_token() -> None:
    assert first_tokens("matha betha", [(0, 0), (0, 5), (0, 0)]) == [1]


def test_decode_joins_a_span_and_averages_its_probability() -> None:
    spans = decode_spans(
        "amar matha betha 3 din", ["O", "B-SYMPTOM", "I-SYMPTOM", "I-DURATION", "O"],
        [0.9, 0.8, 0.6, 0.5, 0.9],
    )  # fmt: skip
    assert [(s, e, label) for s, e, label, _ in spans] == [
        (5, 16, "SYMPTOM"),
        (17, 18, "DURATION"),
    ]
    assert abs(spans[0][3] - 0.7) < 1e-9


def test_split_keeps_a_frame_on_one_side_and_is_repeatable() -> None:
    rows = [{"id": n, "frame_hash": str(n // 4)} for n in range(400)]
    train, val = split_rows(rows, seed=1)
    assert len(train) + len(val) == 400
    assert 20 <= len(val) <= 60
    assert {r["frame_hash"] for r in train}.isdisjoint(r["frame_hash"] for r in val)
    assert split_rows(rows, seed=1) == (train, val)
