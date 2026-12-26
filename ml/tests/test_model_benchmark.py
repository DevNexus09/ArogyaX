import json
from pathlib import Path
from typing import Any

import pytest

from arogya_ml.nlp.model.benchmark import Candidate, load_candidates, recommend, run_all
from arogya_ml.nlp.model.report import render

CONFIG = Path(__file__).parents[1] / "config" / "candidates.yaml"
A, B = (
    Candidate("a", "org/a", "rev", "org/a", "rev"),
    Candidate("b", "org/b", "rev", "org/b", "rev"),
)


def result(name: str, seed: int, f1: float = 0.8, int8: float = 100.0) -> dict[str, Any]:
    scores = {"intent_acc": f1, "intent_macro_f1": f1, "entity_f1": f1,
              "symptom_f1": f1, "symptom_negation_f1": f1, "symptom_uncoded": 0.1}  # fmt: skip
    return {
        "name": name, "seed": seed, "val": scores,
        "test": {**scores, "by_lang": {"bn": scores}, "confusion": [[1, 0], [1, 2]],
                 "intents": ["greeting", "thanks"]},
        "errors": [{"text": "a | b", "expected": "thanks", "found": "greeting"}],
        "size": {"params": 1_000_000, "fp32_mb": 400.0, "int8_mb": int8, "p50_ms": 9.0,
                 "p95_ms": 12.0},
    }  # fmt: skip


def test_config_pins_every_model() -> None:
    settings, candidates = load_candidates(CONFIG)
    assert settings["max_len"] == 128
    assert len(candidates) >= 3
    assert all(len(c.revision) == len(c.tokenizer_revision) == 40 for c in candidates)


def test_a_second_run_continues_after_the_finished_ones(tmp_path: Path) -> None:
    calls: list[tuple[str, int]] = []

    def run(c: Candidate, seed: int) -> dict[str, Any]:
        calls.append((c.name, seed))
        if len(calls) == 3:
            raise KeyboardInterrupt
        return result(c.name, seed)

    with pytest.raises(KeyboardInterrupt):
        run_all([A, B], 2, tmp_path, "key", run)
    done = run_all([A, B], 2, tmp_path, "key", run)
    assert calls == [("a", 0), ("a", 1), ("b", 0), ("b", 0), ("b", 1)]
    assert [(r["name"], r["seed"]) for r in done] == [("a", 0), ("a", 1), ("b", 0), ("b", 1)]


def test_results_of_other_settings_or_a_broken_file_are_not_reused(tmp_path: Path) -> None:
    run_all([A], 1, tmp_path, "old", lambda c, s: result(c.name, s, 0.1))
    [again] = run_all([A], 1, tmp_path, "new", lambda c, s: result(c.name, s, 0.9))
    assert again["test"]["entity_f1"] == 0.9
    next(tmp_path.glob("*.json")).write_text('{"key": "ne')
    assert run_all([A], 1, tmp_path, "new", lambda c, s: result(c.name, s))
    assert json.loads(next(tmp_path.glob("*.json")).read_text())["key"] == "new"


def test_recommends_the_best_model_that_fits_the_size_limit() -> None:
    runs = [result("small", 0, 0.8), result("big", 0, 0.9, int8=280)]
    assert recommend(runs)[0] == "small"
    assert recommend([result("big", 0, int8=280)]) == []


def test_report_warns_about_a_stand_in_test_set() -> None:
    runs = [result("a", 0, 0.7), result("a", 1, 0.9)]
    baseline = {
        "symptom_f1": 0.5,
        "symptom_negation_f1": 0.4,
        "symptom_uncoded": 0.0,
        "by_lang": {"bn": {}},
    }
    text = render(runs, baseline, {"date": "2026-12-25", "test": "t.jsonl", "sources": ["llm"]})
    assert "not hand-written" in text
    assert "0.800 ± 0.100" in text
    assert "a \\| b" in text
    hand = render(runs, baseline, {"date": "x", "test": "t", "sources": ["handwritten"]})
    assert "not hand-written" not in hand


def test_report_names_a_better_model_that_is_too_large() -> None:
    baseline = {
        "symptom_f1": 0.5,
        "symptom_negation_f1": 0.4,
        "symptom_uncoded": 0.0,
        "by_lang": {},
    }
    info = {"date": "x", "test": "t", "sources": ["llm"]}
    small, big = result("small", 0, 0.8), result("big", 0, 0.9, int8=135)
    assert "big scores higher (0.900 ± 0.000) but is 135 MB" in render([small, big], baseline, info)
    big = result("big", 0, 0.7, int8=135)
    assert "scores higher" not in render([small, big], baseline, info)
