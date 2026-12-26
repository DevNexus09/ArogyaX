"""Scores of the whole pipeline on the test set, the final report and the model card."""

from collections.abc import Sequence
from typing import Any, NamedTuple

from arogya_ml.labeling.rows import Row
from arogya_ml.nlp.lexicon import Lexicon, ModelSpan
from arogya_ml.nlp.model.data import moved
from arogya_ml.nlp.model.pipeline import find_entities
from arogya_ml.nlp.model.report import MAX_INT8_MB, _table
from arogya_ml.nlp.normalize import normalize

Evaluation = dict[str, Any]


class Target(NamedTuple):
    name: str
    wanted: str
    actual: str
    passed: bool | None  # None: not measured


def _f1(gold: Sequence[set[Any]], found: Sequence[set[Any]]) -> float:
    right = sum(len(g & f) for g, f in zip(gold, found, strict=True))
    total = sum(map(len, gold)) + sum(map(len, found))
    return 2 * right / total if total else 0.0


def pipeline_scores(
    rows: Sequence[Row], spans: Sequence[Sequence[ModelSpan]], lexicon: Lexicon
) -> dict[str, Any]:
    """span_code: the right words and the right symptom. code: the right symptom in the message.
    A symptom without a code counts as wrong in span_code, and not at all in code."""
    gold, found = [], []
    for row, mine in zip(rows, spans, strict=True):
        offsets = normalize(row["text"]).offsets
        gold.append({
            (at, e["code"], e["negated"]) for e in row["entities"]
            if e["label"] == "SYMPTOM" and (at := moved(e, offsets))
        })  # fmt: skip
        entities = find_entities(row["text"], lexicon, mine)
        found.append({((e.start, e.end), e.code, no) for e, no in entities})

    def scores(mine: Sequence[int]) -> dict[str, float]:
        g, f = [gold[i] for i in mine], [found[i] for i in mine]
        return {
            "span_code_f1": _f1([{x[:2] for x in s} for s in g], [{x[:2] for x in s} for s in f]),
            "code_f1": _f1([{x[1] for x in s} for s in g], [{x[1] for x in s if x[1]} for s in f]),
        }

    # Negation can only be judged for the symptoms that were found.
    judged = [
        (code, negated) in {(c, n) for _, c, n in f}
        for g, f in zip(gold, found, strict=True) for _, code, negated in g
        if code in {c for _, c, _ in f}
    ]  # fmt: skip
    langs = sorted({r["lang"] for r in rows})
    return {
        **scores(range(len(rows))),
        "negation_acc": sum(judged) / len(judged) if judged else 0.0,
        "uncoded": sum(any(c is None for _, c, _ in f) for f in found) / len(rows),
        "by_lang": {x: scores([i for i, r in enumerate(rows) if r["lang"] == x]) for x in langs},
    }


def targets(e: Evaluation) -> list[Target]:
    """Targets of docs/production-plan/phase-05-ai-nlp-pipeline.md. Never lower them here."""

    def at_least(name: str, wanted: float, value: float, where: str = "") -> Target:
        return Target(name, f"≥ {wanted:.2f}", f"{value:.3f}{where}", value >= wanted)

    def weakest(name: str, key: str) -> Target:
        lang = min(e["by_lang"], key=lambda x: e["by_lang"][x][key])
        return at_least(name, 0.80, e["by_lang"][lang][key], f" ({lang})")

    return [
        at_least("Intent accuracy", 0.90, e["intent_acc"]),
        at_least("Symptom F1 (right words and right code)", 0.85, e["span_code_f1"]),
        weakest("Intent macro-F1, weakest language", "intent_macro_f1"),
        weakest("Symptom F1, weakest language", "span_code_f1"),
        at_least("Negation accuracy", 0.92, e["negation_acc"]),
        Target("int8 file", f"≤ {MAX_INT8_MB} MB", f"{e['int8_mb']:.0f} MB",
               e["int8_mb"] <= MAX_INT8_MB),
        Target("Browser p95 on a mid-range Android", "≤ 300 ms", "not measured (Task 5.9)", None),
    ]  # fmt: skip


def _source_note(e: Evaluation) -> list[str]:
    if e["sources"] == ["handwritten"]:
        return []
    return [
        f"> **The test set is not hand-written** (source: {', '.join(e['sources'])}). These scores "
        "are not the accuracy on real patients and are likely too high.", "",
    ]  # fmt: skip


def _scores(e: Evaluation) -> list[str]:
    emergency = e["emergency"]
    return [
        *_table(["Target", "Wanted", "Actual", "Result"], [
            [t.name, t.wanted, t.actual,
             "not measured" if t.passed is None else "passed" if t.passed else "**missed**"]
            for t in targets(e)
        ]),
        f"- Intent macro-F1: {e['intent_macro_f1']:.3f}. Entity F1 of the model alone: "
        f"{e['entity_f1']:.3f}.",
        f"- Right symptom somewhere in the message (words may differ): F1 {e['code_f1']:.3f}. "
        f"Messages with a symptom that got no code: {e['uncoded']:.1%}.",
        f"- **Emergencies recognised by the model: {emergency['found']} of {emergency['total']}**, "
        f"with {emergency['false_alarms']} false alarms. The model does not decide urgency: the "
        "red-flag rules do.",
        "",
        *_table(["Language", "Intent macro-F1", "Symptom F1 (words and code)", "Symptom F1 (code)"],
                [[lang, *(f"{s[k]:.3f}" for k in ("intent_macro_f1", "span_code_f1", "code_f1"))]
                 for lang, s in e["by_lang"].items()]),
    ]  # fmt: skip


def _errors(e: Evaluation) -> list[str]:
    rows = [[x["text"], x["expected"], x["found"]] for x in e["errors"]]
    return _table(["Text", "Expected", "Found"], rows)


def render_final(e: Evaluation) -> str:
    missed = [t.name for t in targets(e) if t.passed is False]
    parity, names = e["parity"], e["intents"]
    verdict = (
        f"**{len(missed)} targets missed:** {', '.join(missed)}. Decide with the owner before "
        "going on." if missed else "All measured targets are met."
    )  # fmt: skip
    return "\n".join([
        f"# NLP model {e['version']} — final evaluation, {e['date']}", "",
        *_source_note(e), verdict, "",
        f"- test: {e['test']}", f"- base model: {e['base']}",
        f"- training rows: {e['training_rows']} (10% of them for validation)",
        "- scored with the int8 file, message by message, as in the app", "",
        "## Targets", "", *_scores(e),
        "## Seeds", "", f"Seed {e['seed']} was kept: the best validation intent macro-F1. "
        "All seeds use the same validation rows.", "",
        *_table(["Seed", "Val intent macro-F1", "Val entity F1", "Best epoch"], [
            [r["seed"], f"{r['intent_macro_f1']:.3f}", f"{r['entity_f1']:.3f}", r["epoch"]]
            for r in e["runs"]
        ]),
        "## Export", "",
        f"Trained model and int8 file agree on {parity['intent_agreement']:.1%} of the intents and "
        f"{parity['tag_agreement']:.1%} of the tokens. Largest probability difference: "
        f"{parity['max_prob_delta']:.3f}. One CPU thread, 64 tokens: p50 {e['p50_ms']:.0f} ms, "
        f"p95 {e['p95_ms']:.0f} ms.", "",
        "## Confusion matrix (rows are the true intent)", "",
        *_table(["", *names], [[n, *r] for n, r in zip(names, e["confusion"], strict=True)]),
        "## Top 20 errors", "", *_errors(e),
    ])  # fmt: skip


def render_card(e: Evaluation) -> str:
    return "\n".join([
        f"# ArogyaX NLP model {e['version']}", "",
        f"Finds the intent and the symptom words in a patient's message. "
        f"Base model: `{e['base']}`. {e['date']}.", "",
        *_source_note(e),
        "## Intended use", "",
        "- One step of the ArogyaX assistant, for messages in Bangla, English, Banglish or a mix.",
        "- Its input is the output of the ArogyaX normalizer. Its symptom words get their code "
        "from the ArogyaX lexicon.",
        "- Academic prototype.", "",
        "## Out of scope", "",
        "- Diagnosis, treatment or dose advice.",
        "- Deciding how urgent a message is. ArogyaX uses separate red-flag rules for that.",
        "- Use without those rules, or in other languages.", "",
        "## Training data", "",
        f"- {e['training_rows']} synthetic messages: planned from a symptom list, written by a "
        "language model, labelled by rules, with added spelling mistakes. No patient data.",
        "- Emergency labels follow the ArogyaX red-flag rules.",
        f"- Test set: {e['test']}, source: {', '.join(e['sources'])}. Never used for training or "
        "for choosing the seed.", "",
        "## Scores", "", *_scores(e),
        "## Known failures", "",
        "- It misses emergencies (see above).",
        "- Wording and spelling that is not in the training data, and regional dialects.",
        "- Emergencies that depend on age (babies, small children) are not learned as such.",
        "- Examples from the test set:", "", *_errors(e),
        "## Ethical notes", "",
        "- A missed or wrong symptom can delay care. The app must show its limits and must not "
        "present the output as a diagnosis.",
        "- Not tested with real patients. Quality differs per language (table above).",
        "- The symptom wording needs a doctor's approval before patients use it.", "",
    ])  # fmt: skip
