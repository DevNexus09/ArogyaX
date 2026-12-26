import pytest

pytest.importorskip("seqeval", reason="needs: uv sync --group train")

from arogya_ml.nlp.lexicon import ModelSpan, load_lexicon
from arogya_ml.nlp.model.metrics import Prediction, evaluate, gold_symptoms, symptom_f1, uncoded
from arogya_ml.nlp.model.pipeline import find_symptoms

LEXICON = load_lexicon()


def test_metrics_on_a_tiny_fixture() -> None:
    gold = [
        Prediction("greeting", ["O"]),
        Prediction("report_symptom", ["B-SYMPTOM", "I-SYMPTOM"]),
        Prediction("report_symptom", ["B-SYMPTOM", "O"]),
        Prediction("thanks", ["O"]),
    ]
    found = [
        Prediction("greeting", ["O"]),
        Prediction("report_symptom", ["B-SYMPTOM", "I-SYMPTOM"]),
        Prediction("greeting", ["B-SYMPTOM", "I-SYMPTOM"]),  # wrong end: no credit
        Prediction("thanks", ["O"]),
    ]
    result = evaluate(gold, found, ["en", "en", "bn", "bn"])
    assert result["intent_acc"] == 0.75
    # greeting 2/3, report_symptom 2/3, thanks 1
    assert result["intent_macro_f1"] == pytest.approx(7 / 9)
    assert result["entity_f1"] == 0.5
    assert result["by_lang"]["en"]["entity_f1"] == 1
    assert result["by_lang"]["bn"]["entity_f1"] == 0


def test_symptom_f1_can_count_the_negation() -> None:
    gold = [{("SYM_FEVER", False), ("SYM_COUGH", True)}]
    found = [{("SYM_FEVER", False), ("SYM_COUGH", False)}]
    assert symptom_f1(gold, found, negation=False) == 1
    assert symptom_f1(gold, found, negation=True) == 0.5
    assert symptom_f1([set()], [set()], negation=True) == 0


def test_a_symptom_without_a_code_is_counted_apart_from_wrong_ones() -> None:
    gold = [{("SYM_FEVER", False)}, {("SYM_COUGH", False)}]
    found = [{("SYM_FEVER", False), (None, False)}, {(None, False), (None, True)}]
    for negation in (False, True):
        assert symptom_f1(gold, found, negation=negation) == pytest.approx(2 / 3)
    assert uncoded(found) == 1
    assert uncoded([{("SYM_FEVER", False)}]) == 0
    assert uncoded([]) == 0


def test_gold_symptoms() -> None:
    entities = [
        {"start": 0, "end": 3, "label": "SYMPTOM", "code": "SYM_FEVER", "negated": True},
        {"start": 4, "end": 9, "label": "DURATION"},
    ]
    assert gold_symptoms({"entities": entities}) == {("SYM_FEVER", True)}


def test_pipeline_without_a_model_is_the_lexicon_baseline() -> None:
    assert find_symptoms("I have fever, no cough", LEXICON, []) == {
        ("SYM_FEVER", False),
        ("SYM_COUGH", True),
    }


def test_pipeline_keeps_an_unknown_model_span_without_a_code() -> None:
    # Span positions are in the normalized text.
    found = find_symptoms("hello blorptak", LEXICON, [ModelSpan(6, 14, 0.99, None)])
    assert found == {(None, False)}
