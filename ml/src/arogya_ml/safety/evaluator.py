"""Evaluates the red-flag rules over what is known about the patient.

frontend/src/ai/safety/evaluator.ts must behave the same: both run
content/fixtures/safety/cases.jsonl. Anything unknown (symptom not mentioned, no severity,
duration, age or sex) never satisfies a condition that asks for it.
"""

import math
from typing import Any, NotRequired, TypedDict

SEVERITY_ORDER = {"emergency": 0, "urgent": 1, "see_doctor_soon": 2}
SYMPTOM_SEVERITY = {"mild": 1, "moderate": 2, "severe": 3}


class SymptomState(TypedDict):
    present: bool  # False only when the patient denied it
    severity: NotRequired[str]
    duration_days: NotRequired[float]


class SafetyState(TypedDict):
    symptoms: dict[str, SymptomState]
    age_years: NotRequired[float]
    sex: NotRequired[str]


class Triggered(TypedDict):
    rule_id: str
    severity: str
    action: str
    template_id: str


def _symptom_holds(condition: dict[str, Any], state: SafetyState) -> bool:
    symptom = state["symptoms"].get(condition["symptom"])
    if symptom is None or symptom["present"] is not condition.get("present", True):
        return False
    if "severity_gte" in condition:
        level = SYMPTOM_SEVERITY.get(symptom.get("severity", ""), 0)
        if level < SYMPTOM_SEVERITY[condition["severity_gte"]]:
            return False
    days = symptom.get("duration_days")
    if "duration_days_gte" in condition and (days is None or days < condition["duration_days_gte"]):
        return False
    return "duration_days_lte" not in condition or (
        days is not None and days <= condition["duration_days_lte"]
    )


def _holds(condition: dict[str, Any], state: SafetyState) -> bool:
    if "all" in condition:
        return all(_holds(child, state) for child in condition["all"])
    if "any" in condition:
        return any(_holds(child, state) for child in condition["any"])
    if "not" in condition:
        return not _holds(condition["not"], state)
    if "symptom" in condition:
        return _symptom_holds(condition, state)
    if "sex" in condition:
        return bool(state.get("sex") == condition["sex"])
    if "age_lt" in condition or "age_gte" in condition:
        age = state.get("age_years")
        return (
            age is not None
            and ("age_lt" not in condition or age < condition["age_lt"])
            and ("age_gte" not in condition or age >= condition["age_gte"])
        )
    raise ValueError(f"unknown condition: {condition}")


def evaluate(rules: list[dict[str, Any]], state: SafetyState) -> list[Triggered]:
    """Rules that fire: by severity, then first_aid_order (rules without it last), then id."""
    order = {rule["id"]: rule.get("first_aid_order", math.inf) for rule in rules}
    triggered = [
        Triggered(
            rule_id=rule["id"],
            severity=rule["severity"],
            action=rule["action"],
            template_id=rule["template_id"],
        )
        for rule in rules
        if _holds(rule["when"], state)
    ]
    return sorted(
        triggered, key=lambda t: (SEVERITY_ORDER[t["severity"]], order[t["rule_id"]], t["rule_id"])
    )
