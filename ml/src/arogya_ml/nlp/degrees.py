"""How bad and how often? Twin of frontend/src/ai/nlp/degrees.ts.

The words are data: content/nlp/severity.json and content/nlp/frequency.json.
"""

from typing import Literal, cast

from arogya_ml.nlp.tokens import Span, find_all, lexicon, load, token_range, tokenize

Severity = Literal["mild", "moderate", "severe"]
Frequency = Literal["rare", "sometimes", "often", "constant"]

_SEVERITY = load("severity")
_SEVERITY_WORDS = lexicon([*_SEVERITY["levels"].items(), (None, _SEVERITY["ignore"])])
_BREAKS = set(_SEVERITY["breaks"])
_ORDER: list[Severity] = ["mild", "moderate", "severe"]
_FREQUENCY_WORDS = lexicon(load("frequency")["levels"].items())


def parse_severity(text: str, entity_span: Span | None = None) -> Severity | None:
    """The nearest severity word around the entity, or the strongest one if no entity is given."""
    tokens = tokenize(text)
    words = [t.text for t in tokens]
    found = [f for f in find_all(words, _SEVERITY_WORDS) if f.value]
    if entity_span is None:
        return max((cast(Severity, f.value) for f in found), key=_ORDER.index, default=None)
    entity = token_range(tokens, entity_span)
    if entity is None:
        return None
    near = []
    for f in found:
        after = f.start >= entity[1]
        between = words[entity[1] : f.start] if after else words[f.end : entity[0]]
        if len(between) <= _SEVERITY["window"] and _BREAKS.isdisjoint(between):
            near.append((len(between), after, cast(Severity, f.value)))
    # On a tie the word in front wins: "khub matha betha".
    return min(near, key=lambda n: n[:2])[2] if near else None


def parse_frequency(text: str) -> Frequency | None:
    """The first frequency word in a text."""
    found = find_all([t.text for t in tokenize(text)], _FREQUENCY_WORDS)
    return cast(Frequency, found[0].value) if found else None
