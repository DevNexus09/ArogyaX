from collections.abc import Sequence
from typing import Any, NamedTuple

from seqeval.metrics import f1_score as entity_f1
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score

from arogya_ml.labeling.rows import Row
from arogya_ml.nlp.model.pipeline import Symptoms


class Prediction(NamedTuple):
    intent: str
    tags: list[str]


def _scores(gold: Sequence[Prediction], found: Sequence[Prediction]) -> dict[str, Any]:
    wanted, given = [g.intent for g in gold], [f.intent for f in found]
    # Only intents that occur in the gold rows count, so a small bucket is not punished twice.
    macro = f1_score(wanted, given, labels=sorted(set(wanted)), average="macro", zero_division=0)
    entities = entity_f1([g.tags for g in gold], [f.tags for f in found], zero_division=0)
    return {
        "intent_acc": float(accuracy_score(wanted, given)),
        "intent_macro_f1": float(macro),
        "entity_f1": float(entities),
    }


def evaluate(
    gold: Sequence[Prediction], found: Sequence[Prediction], langs: Sequence[str]
) -> dict[str, Any]:
    by_lang = {}
    for lang in sorted(set(langs)):
        mine = [i for i, other in enumerate(langs) if other == lang]
        by_lang[lang] = _scores([gold[i] for i in mine], [found[i] for i in mine])
    intents = sorted({p.intent for p in (*gold, *found)})
    matrix = confusion_matrix([g.intent for g in gold], [f.intent for f in found], labels=intents)
    return {
        **_scores(gold, found),
        "by_lang": by_lang,
        "intents": intents,
        "confusion": matrix.tolist(),
    }


def gold_symptoms(row: Row) -> Symptoms:
    return {(e["code"], e["negated"]) for e in row["entities"] if e["label"] == "SYMPTOM"}


def symptom_f1(gold: Sequence[Symptoms], found: Sequence[Symptoms], *, negation: bool) -> float:
    """Micro-F1 over the symptom codes of each message, with or without their negation.
    A symptom without a code is not a wrong code: `uncoded` counts those."""
    right = wanted = given = 0
    for g, f in zip(gold, found, strict=True):
        a: set[Any] = {s if negation else s[0] for s in g if s[0]}
        b: set[Any] = {s if negation else s[0] for s in f if s[0]}
        right, wanted, given = right + len(a & b), wanted + len(a), given + len(b)
    return 2 * right / (wanted + given) if wanted + given else 0.0


def uncoded(found: Sequence[Symptoms]) -> float:
    """Share of the messages with a symptom that the lexicon could not name."""
    return sum(any(code is None for code, _ in f) for f in found) / len(found) if found else 0.0
