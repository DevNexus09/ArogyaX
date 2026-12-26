"""Rows to training examples. Labels are per word of the normalized text (split at spaces)."""

import random
import re
from collections.abc import Sequence
from typing import NamedTuple

from arogya_ml.labeling.rows import LABELS, Row
from arogya_ml.nlp.normalize import normalize

TAGS = ("O", *(f"{prefix}-{label}" for label in LABELS for prefix in "BI"))
IGNORE = -100  # the loss skips these tokens
_WORD = re.compile("[^ ]+")

type LabelSpan = tuple[int, int, str]


class Example(NamedTuple):
    text: str
    """Normalized: exactly what the model reads in the app."""
    intent: str
    lang: str
    spans: list[LabelSpan]
    tags: list[str]


def word_tags(text: str, spans: Sequence[LabelSpan]) -> list[str]:
    tags = []
    last = None
    for word in _WORD.finditer(text):
        span = next((s for s in spans if s[0] < word.end() and s[1] > word.start()), None)
        tags.append("O" if span is None else f"{'I' if span == last else 'B'}-{span[2]}")
        last = span
    return tags


def moved(entity: Row, offsets: Sequence[int]) -> tuple[int, int] | None:
    """The entity's place in the normalized text. None if nothing of it is left."""
    inside = [i for i, at in enumerate(offsets) if entity["start"] <= at < entity["end"]]
    return (inside[0], inside[-1] + 1) if inside else None


def to_example(row: Row) -> Example:
    text, offsets = normalize(row["text"])
    spans = [(*at, e["label"]) for e in row["entities"] if (at := moved(e, offsets))]
    return Example(text, row["intent"], row["lang"], spans, word_tags(text, spans))


def first_tokens(text: str, offsets: Sequence[tuple[int, int]]) -> list[int]:
    """The first sub-token of each word. Words that max_len cut off have none."""
    words = list(_WORD.finditer(text))
    found: list[int] = []
    for i, (start, end) in enumerate(offsets):
        # Special tokens have an empty range. Some tokenizers count the space before a word.
        if len(found) < len(words) and start < end and end > words[len(found)].start():
            found.append(i)
    return found


def align_labels(text: str, tags: Sequence[str], offsets: Sequence[tuple[int, int]]) -> list[int]:
    labels = [IGNORE] * len(offsets)
    for token, tag in zip(first_tokens(text, offsets), tags, strict=False):
        labels[token] = TAGS.index(tag)
    return labels


def decode_spans(
    text: str, tags: Sequence[str], probs: Sequence[float]
) -> list[tuple[int, int, str, float]]:
    """(start, end, label, mean probability). An I- without its B- starts a new span."""
    groups: list[tuple[str, list[tuple[int, int, float]]]] = []
    last = "O"
    for word, tag, prob in zip(_WORD.finditer(text), tags, probs, strict=False):
        if tag != "O":
            part = (word.start(), word.end(), prob)
            if tag[0] == "I" and last[2:] == tag[2:]:
                groups[-1][1].append(part)
            else:
                groups.append((tag[2:], [part]))
        last = tag
    return [
        (parts[0][0], parts[-1][1], label, sum(p for *_, p in parts) / len(parts))
        for label, parts in groups
    ]


def split_rows(rows: Sequence[Row], seed: int) -> tuple[list[Row], list[Row]]:
    """90/10. Rows of one frame are near-duplicates, so they stay on the same side."""
    groups = sorted({r["frame_hash"] for r in rows})
    random.Random(seed).shuffle(groups)  # noqa: S311 - a data split, not security
    held_out = set(groups[: max(1, len(groups) // 10)])
    train = [r for r in rows if r["frame_hash"] not in held_out]
    return train, [r for r in rows if r["frame_hash"] in held_out]
