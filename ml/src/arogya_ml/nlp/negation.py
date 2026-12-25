"""Which entities does the patient deny? Twin of frontend/src/ai/nlp/negation.ts.

The cues are data: content/nlp/negation.json. When a sentence can be read both ways, the symptom
counts as present, because a missed red flag is worse than a false one.
"""

from collections.abc import Sequence
from typing import Any

from arogya_ml.nlp.tokens import Span, Token, find_all, lexicon, load, token_range

_DATA = load("negation")
_CUES: list[dict[str, Any]] = [
    {**cue, "between": {w for (w,) in lexicon([(None, cue["between"])])}} for cue in _DATA["cues"]
]
_LEXICON = lexicon([(None, _DATA["ignore"]), *((i, cue["words"]) for i, cue in enumerate(_CUES))])
_BREAKS = set(_DATA["breaks"])
_JOINS = set(_DATA["joins"])


def detect_negation(tokens: Sequence[Token], entity_spans: Sequence[Span]) -> list[bool]:
    """One answer per span. tokens come from tokenize(), spans are positions in the same text."""
    ranges = [token_range(tokens, span) for span in entity_spans]
    owner: dict[int, int] = {}
    for n, tokens_of in enumerate(ranges):
        for i in range(*tokens_of) if tokens_of else ():
            owner.setdefault(i, n)
    # A "na" inside a symptom ("ghum ashe na") denies nothing.
    words = ["" if i in owner else t.text for i, t in enumerate(tokens)]
    denied: set[int] = set()

    def reach(at: int, step: int, cue: dict[str, Any]) -> int | None:
        """The entity that a cue reaches when it looks from token `at` in one direction."""
        for _ in range(cue["scope"] + 1):
            if at in owner:
                return owner[at]
            if not 0 <= at < len(words) or words[at] not in cue["between"]:
                return None
            at += step
        return None

    def spread(entity: int, step: int, cue: dict[str, Any]) -> None:
        """Carry the denial over "or" to the neighbours. In front of an English list, commas
        count too if an "or" follows: "no fever, cough or vomiting"."""
        waiting: list[int] = []
        while True:
            start, end = ranges[entity] or (0, 0)
            at = end if step > 0 else start - 1
            joined = comma = False
            while 0 <= at < len(words) and at not in owner:
                joined |= words[at] in _JOINS
                comma |= words[at] == ","
                if words[at] not in cue["between"] and words[at] not in _JOINS | {","}:
                    return
                at += step
            if at not in owner or not (joined or comma) or (comma and step < 0):
                return
            entity = owner[at]
            waiting.append(entity)
            if joined:
                denied.update(waiting)

    cues = find_all(words, _LEXICON)
    for start, end, number in cues:
        if number is None:
            # No cue may pass these: "matha betha ar kono shomossha nai" keeps the headache.
            words[start:end] = [""] * (end - start)
    for start, end, number in cues:
        if number is None:
            continue
        cue = _CUES[number]
        after, before = end in owner, start - 1 in owner
        if words[start] in ("na", "না") and after and before:
            continue  # "jor na kashi": fever or cough?
        target, step = None, 1
        if cue["position"] != "post":
            target = reach(end, 1, cue)
        ends_clause = end >= len(words) or words[end] in _BREAKS
        if cue["position"] == "post" or (
            cue["position"] == "both" and target is None and ends_clause
        ):
            target, step = reach(start - 1, -1, cue), -1
        if target is not None:
            denied.add(target)
            spread(target, step, cue)
    # Overlapping spans share the answer of the one that owns the tokens.
    return [tokens_of is not None and owner[tokens_of[0]] in denied for tokens_of in ranges]
