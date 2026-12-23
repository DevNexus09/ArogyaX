import json
from pathlib import Path
from typing import Any

import pytest

from arogya_ml.content.items import read_objects
from arogya_ml.safety.evaluator import evaluate

CONTENT = Path(__file__).parents[2] / "content"
RULES = read_objects(CONTENT / "safety/rules.json")
CASES: list[dict[str, Any]] = [
    json.loads(line)
    for line in (CONTENT / "fixtures/safety/cases.jsonl").read_text("utf-8").splitlines()
]


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
def test_shared_case(case: dict[str, Any]) -> None:
    triggered = evaluate(case.get("rules", RULES), case["state"])
    assert [t["rule_id"] for t in triggered] == case["expected"]


def test_triggered_carries_what_the_app_needs_to_act() -> None:
    state = {"symptoms": {"SYM_SEIZURE": {"present": True}}}
    assert evaluate(RULES, state) == [
        {
            "rule_id": "RF_SEIZURE",
            "severity": "emergency",
            "action": "call_999",
            "template_id": "emergency_seizure",
        }
    ]


def test_unknown_condition_is_an_error_not_a_silent_miss() -> None:
    with pytest.raises(ValueError, match="condition"):
        evaluate([RULES[0] | {"when": {"typo": 1}}], {"symptoms": {}})


def test_fixtures_cover_every_rule() -> None:
    real = [case for case in CASES if "rules" not in case]
    fired = {rule_id for case in real for rule_id in case["expected"]}
    assert len(CASES) >= 120
    assert fired == {rule["id"] for rule in RULES}


def test_fixtures_use_real_symptom_codes() -> None:
    known = {s["code"] for s in read_objects(CONTENT / "ontology/symptoms.json")}
    used = {code for case in CASES if "rules" not in case for code in case["state"]["symptoms"]}
    assert used <= known
