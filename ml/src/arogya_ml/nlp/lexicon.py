"""Finds symptoms by their known wordings (design §6.1 step 5). Twin of
frontend/src/ai/nlp/lexicon.ts.

The wordings come from the ontology; the limits and the stop list are content/nlp/lexicon.json.
"""

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, NamedTuple

from arogya_ml.nlp.normalize import normalize

_CONTENT = Path(__file__).parents[4] / "content"
_CONFIG: dict[str, Any] = json.loads((_CONTENT / "nlp" / "lexicon.json").read_text("utf-8"))
_NOT_FUZZY = {normalize(word).text for word in _CONFIG["not_fuzzy"]}
_WORD = re.compile("[^ ]+")
_LATIN = re.compile("[a-z']+")
_BANGLA = re.compile("[\u0980-\u09ff\u200d]+")
_VOWEL_SIGNS = re.compile("[\u09be-\u09cc\u09d7]")


class Match(NamedTuple):
    start: int
    end: int
    code: str
    score: float
    variant: str


class ModelSpan(NamedTuple):
    start: int
    end: int
    prob: float
    code: str | None


class Entity(NamedTuple):
    start: int
    end: int
    code: str | None
    """None: no known symptom is close enough, so the dialogue has to ask."""
    prob: float
    source: Literal["model", "lexicon", "both"]


@dataclass
class _Node:
    next: dict[str, "_Node"] = field(default_factory=dict)
    end: tuple[str, str] | None = None
    """(variant, code) if a wording ends here."""


def edits(a: str, b: str) -> int:
    """Damerau-Levenshtein distance: a swap of two neighbours is one edit."""
    before: list[int] = []
    row = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        last, before, row = before, row, [i]
        for j in range(1, len(b) + 1):
            cost = min(before[j] + 1, row[j - 1] + 1, before[j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cost = min(cost, last[j - 2] + 1)
            row.append(cost)
    return row[-1]


def _overlap(a: ModelSpan, b: Match) -> int:
    return min(a.end, b.end) - max(a.start, b.start)


class Lexicon:
    def __init__(self, symptoms: Iterable[Mapping[str, Any]]) -> None:
        self._root = _Node()
        self._variants: dict[str, str] = {}
        for s in symptoms:
            for wording in (
                *(s["label_en"], s["label_bn"]),
                *(*s["en_variants"], *s["bn_variants"], *s["banglish_variants"]),
            ):
                variant = normalize(wording).text
                self._variants.setdefault(variant, s["code"])
                node = self._root
                for word in variant.split(" "):
                    node = node.next.setdefault(word, _Node())
                node.end = node.end or (variant, s["code"])
        self._words = list(dict.fromkeys(w for v in self._variants for w in v.split(" ")))
        self._vocabulary = set(self._words)
        self._skeletons: dict[str, list[str]] = {}
        for word in filter(_BANGLA.fullmatch, self._words):
            self._skeletons.setdefault(_VOWEL_SIGNS.sub("", word), []).append(word)

    def _similar(self, word: str) -> dict[str, int]:
        """The ontology words that this word may be a misspelling of, with the edits."""
        if _BANGLA.fullmatch(word):
            known = self._skeletons.get(_VOWEL_SIGNS.sub("", word), [])
            return {other: edits(word, other) for other in known}
        if word in self._vocabulary or word in _NOT_FUZZY:
            return {word: 0}
        found: dict[str, int] = {}
        if len(word) >= 4 and _LATIN.fullmatch(word):
            for other in self._words:
                shorter = min(len(word), len(other))
                limit = 0 if shorter < 4 else 1 if shorter < 8 else 2
                if abs(len(word) - len(other)) > limit or not _LATIN.fullmatch(other):
                    continue
                n = edits(word, other)
                if n <= limit:
                    found[other] = n
        return found

    def match(self, text: str) -> list[Match]:
        """Known wordings in a normalized text, misspelled ones too, without overlaps. A longer
        wording beats a shorter one; between equals the better spelled one wins."""
        words = list(_WORD.finditer(text))
        similar = [self._similar(w[0]) for w in words]
        candidates: list[tuple[int, int, Match]] = []

        def walk(node: _Node, start: int, at: int, wrong: int) -> None:
            if node.end:
                variant, code = node.end
                score = 1 - wrong / len(variant)
                if score >= _CONFIG["min_score"]:
                    span = words[start].start(), words[at - 1].end()
                    candidates.append((start, at, Match(*span, code, score, variant)))
            if at == len(words):
                return
            for word, more in similar[at].items():
                if child := node.next.get(word):
                    walk(child, start, at + 1, wrong + more)
            # One word written as two: the space is one edit.
            if at + 1 < len(words) and (child := node.next.get(words[at][0] + words[at + 1][0])):
                walk(child, start, at + 2, wrong + 1)

        for start in range(len(words)):
            walk(self._root, start, start, 0)
        candidates.sort(key=lambda c: (c[0] - c[1], -c[2].score, c[0]))
        taken: set[int] = set()
        found: list[Match] = []
        for start, end, m in candidates:
            if taken.isdisjoint(range(start, end)):
                taken.update(range(start, end))
                found.append(m)
        return sorted(found)

    def resolve(self, span_text: str) -> str | None:
        """The code for the normalized text of one symptom span."""
        found = self.match(span_text)
        if found:
            return max(found, key=lambda m: (m.variant.count(" "), m.score)).code
        best, code = _CONFIG["resolve"], None
        for variant, its_code in self._variants.items():
            longest = max(len(variant), len(span_text))
            if min(len(variant), len(span_text)) / longest <= best:
                continue
            score = 1 - edits(span_text, variant) / longest
            if score > best:
                best, code = score, its_code
        return code

    def merge_entities(
        self, model_spans: Sequence[ModelSpan], lexicon_spans: Sequence[Match], text: str
    ) -> list[Entity]:
        """One list of symptoms from both sources. All positions are in this normalized text."""
        merged: list[Entity] = []
        used: set[Match] = set()
        for span in model_spans:
            known = [m for m in lexicon_spans if _overlap(span, m) > 0]
            sure = [m for m in known if m.score >= _CONFIG["lexicon_only"]]
            if span.prob < _CONFIG["model_only"] and not sure:
                continue
            if len({m.code for m in sure}) > 1:
                # One span over two symptoms: keep both, one of them may be a red flag.
                merged += (
                    Entity(m.start, m.end, m.code, max(span.prob, m.score), "both")
                    for m in sure
                    if m not in used
                )
                used.update(sure)
                continue
            code = span.code if span.prob >= _CONFIG["model_only"] else None
            if known:
                best = max(known, key=lambda m: (_overlap(span, m), m.score))
                used.update(known)
                prob = max(span.prob, best.score)
                merged.append(Entity(span.start, span.end, code or best.code, prob, "both"))
            else:
                code = code or self.resolve(text[span.start : span.end])
                merged.append(Entity(span.start, span.end, code, span.prob, "model"))
        merged += (
            Entity(m.start, m.end, m.code, m.score, "lexicon")
            for m in lexicon_spans
            if m not in used and m.score >= _CONFIG["lexicon_only"]
        )
        return sorted(merged, key=lambda e: (e.start, e.end))


def load_lexicon() -> Lexicon:
    """The lexicon of content/ontology/symptoms.json."""
    return Lexicon(
        json.loads((_CONTENT / "ontology" / "symptoms.json").read_text("utf-8"))["items"]
    )
