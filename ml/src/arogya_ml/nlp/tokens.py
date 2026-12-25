"""Tokens and phrase lookup for the rule extractors. Twin of frontend/src/ai/nlp/tokens.ts.

The rules read the original text, not the normalized one: normalize() drops the commas and dandas
that end a clause.
"""

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, NamedTuple

from arogya_ml.nlp.normalize import normalize

_WORD = re.compile("[^ ?]+")
_REST = re.compile("[a-zA-Z0-9\u0980-\u09ff]*")
_MARK = re.compile("[,;.!?\u0964\u0965\n]")

type Span = tuple[int, int]
type Lexicon[V] = dict[tuple[str, ...], V]


class Token(NamedTuple):
    text: str
    """A normalized word, or one punctuation mark."""
    start: int
    end: int


class Found[V](NamedTuple):
    start: int
    end: int
    value: V


def load(name: str) -> dict[str, Any]:
    path = Path(__file__).parents[4] / "content" / "nlp" / f"{name}.json"
    data: dict[str, Any] = json.loads(path.read_text("utf-8"))
    return data


def tokenize(original: str) -> list[Token]:
    """Words and punctuation marks, with their positions in the original text."""
    text, offsets = normalize(original)
    tokens: list[Token] = []

    def add_marks(start: int, end: int) -> None:
        for m in _MARK.finditer(original, start, max(start, end)):
            tokens.append(Token("." if m[0] == "\n" else m[0], m.start(), m.end()))

    at = 0
    for word in _WORD.finditer(text):
        start = offsets[word.start()]
        add_marks(at, start)
        # normalize() cuts "khubbb" to "khub": the word still ends where its letters end.
        rest = _REST.match(original, offsets[word.end() - 1] + 1)
        at = rest.end() if rest else start
        tokens.append(Token(word[0], start, at))
    add_marks(at, len(original))
    return tokens


def words_of(phrase: str) -> tuple[str, ...]:
    return tuple(t.text for t in tokenize(phrase))


def lexicon[V](groups: Iterable[tuple[V, Iterable[str]]]) -> Lexicon[V]:
    return {words_of(phrase): value for value, phrases in groups for phrase in phrases}


def find_at[V](words: Sequence[str], start: int, phrases: Mapping[tuple[str, ...], V]) -> int:
    """How many words the longest phrase that starts here has; 0 if there is none."""
    # shortcut: no phrase has more than 5 words, raise it if one does (a test checks).
    for n in range(min(5, len(words) - start), 0, -1):
        if tuple(words[start : start + n]) in phrases:
            return n
    return 0


def find_all[V](words: Sequence[str], phrases: Mapping[tuple[str, ...], V]) -> list[Found[V]]:
    """Every phrase from left to right, the longest first, without overlaps."""
    found, at = [], 0
    while at < len(words):
        n = find_at(words, at, phrases)
        if n:
            found.append(Found(at, at + n, phrases[tuple(words[at : at + n])]))
        at += n or 1
    return found


def token_range(tokens: Sequence[Token], span: Span) -> Span | None:
    """The first token of a character span and the one after its last."""
    inside = [i for i, t in enumerate(tokens) if t.start < span[1] and t.end > span[0]]
    return (inside[0], inside[-1] + 1) if inside else None
