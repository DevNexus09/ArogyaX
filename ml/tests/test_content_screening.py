"""The contract Phases 6 and 7 rely on: slot ids, slot sources and template ids."""

import json
from pathlib import Path
from typing import Any

import pytest

from arogya_ml.content.items import read_objects

CONTENT = Path(__file__).parents[2] / "content"
SYMPTOMS = {s["code"]: s for s in read_objects(CONTENT / "ontology/symptoms.json")}
SCHEMA = json.loads((CONTENT / "schemas/symptom.schema.json").read_text("utf-8"))
UCI_FEATURES = set(SCHEMA["properties"]["uci_feature"]["enum"]) - {None}

CATALOGUE = {
    "conversation": """greet ask_who ask_patient_age ask_more clarify_unclear clarify_low_confidence
        confirm_symptoms_summary out_of_scope smalltalk thanks goodbye
        route_book_doctor route_nutrition route_cost""",
    "screening": """offer_screening consent_screening answer_not_understood
        screening_missing_required screening_out_of_range screening_gender_unsupported
        result_low result_moderate result_high result_limitations recommend_test """
    + " ".join(f"q_{f}" for f in sorted(UCI_FEATURES)),
    "info": "info_answer_intro info_no_match sources_label offline_notice online_enhanced_notice",
    "common": "disclaimer",
}
SLOTS = {
    "confirm_symptoms_summary": {"symptoms", "duration"},
    "route_book_doctor": {"specialty"},
    "result_low": {"probability_pct", "top_factors"},
    "result_moderate": {"probability_pct", "top_factors"},
    "result_high": {"probability_pct", "top_factors"},
}


@pytest.fixture(scope="module")
def workflow() -> dict[str, Any]:
    return read_objects(CONTENT / "workflows/diabetes_screening.json")[0]


def test_slots_are_the_16_model_features_and_all_required(workflow: dict[str, Any]) -> None:
    assert len(UCI_FEATURES) == 16
    assert sorted(slot["id"] for slot in workflow["slots"]) == sorted(UCI_FEATURES)
    assert all(slot["required"] for slot in workflow["slots"])


def test_each_slot_can_be_asked_and_reads_its_own_symptom(workflow: dict[str, Any]) -> None:
    for slot in workflow["slots"]:
        assert slot["question_template_id"] == f"q_{slot['id']}"
        assert slot["sources"][-1] == "answer"
        for source in slot["sources"]:
            if source.startswith("symptom:"):
                assert SYMPTOMS[source.removeprefix("symptom:")]["uci_feature"] == slot["id"]


def test_profile_slots(workflow: dict[str, Any]) -> None:
    slots = {slot["id"]: slot for slot in workflow["slots"]}
    assert slots["age"]["sources"][0] == "profile:age_years"
    assert slots["age"]["range"] == {"min": 16, "max": 90}
    assert slots["gender"]["sources"][0] == "profile:sex"
    assert slots["gender"]["enum_values"] == ["female", "male"]
    assert slots["obesity"]["sources"][0] == "profile:bmi"
    assert slots["obesity"]["true_if_gte"] > 25


def test_workflow_ends_in_the_diabetes_model(workflow: dict[str, Any]) -> None:
    assert workflow["completion"] == {"action": "run_model", "model_name": "diabetes_screening"}
    assert workflow["cooldown_hours"] == 24


@pytest.mark.parametrize("name", CATALOGUE)
def test_template_catalogue_is_complete(name: str) -> None:
    templates = {t["id"]: t for t in read_objects(CONTENT / f"templates/{name}.json")}
    assert set(templates) == set(CATALOGUE[name].split())
    for id_, template in templates.items():
        assert set(template["slots"]) == SLOTS.get(id_, set())
