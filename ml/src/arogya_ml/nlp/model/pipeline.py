"""Symptoms of one message: model spans + lexicon + negation rules (design §6.1 steps 4-6)."""

from collections.abc import Sequence

from arogya_ml.nlp.lexicon import Entity, Lexicon, ModelSpan
from arogya_ml.nlp.negation import detect_negation
from arogya_ml.nlp.normalize import normalize
from arogya_ml.nlp.tokens import tokenize

type Symptoms = set[tuple[str | None, bool]]  # (code, negated)


def find_entities(
    original: str, lexicon: Lexicon, model_spans: Sequence[ModelSpan]
) -> list[tuple[Entity, bool]]:
    """(symptom, negated). Positions are in the normalized text.
    Without model spans this is the lexicon-only baseline."""
    text, offsets = normalize(original)
    entities = lexicon.merge_entities(model_spans, lexicon.match(text), text)
    # The negation rules read the original text.
    spans = [(offsets[e.start], offsets[e.end - 1] + 1) for e in entities]
    return list(zip(entities, detect_negation(tokenize(original), spans), strict=True))


def find_symptoms(original: str, lexicon: Lexicon, model_spans: Sequence[ModelSpan]) -> Symptoms:
    return {(e.code, no) for e, no in find_entities(original, lexicon, model_spans)}
