"""Checks content/ before it goes to the doctor: schemas, references, limits, banned phrases."""

import json
import re
import unicodedata
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import best_match

from arogya_ml.content.items import ITEM_TYPES, Issue, Item, load_items, read_objects

# Patient profile fields a workflow slot may read; a test checks them against the API contract.
PROFILE_FIELDS = {"age_years", "sex", "bmi", "height_cm", "weight_kg", "known_conditions"}

SECTIONS = (
    "Overview",
    "Common symptoms",
    "Safe self-care",
    "When to see a doctor",
    "Danger signs",
)

BANNED = [
    # NFC on both sides: য় can be one code point or two.
    re.compile(unicodedata.normalize("NFC", pattern), re.IGNORECASE)
    for pattern in (
        r"\d+[\s-]?(mg|ml|mcg|tablet)",
        r"\d+\s?(টি|টা)?\s?(মিলিগ্রাম|মি\.?\s?গ্রা|মিলি|এমজি|ট্যাবলেট)",
        # A claim; "if you have…" and "do you have…" are fine (owner's decision).
        r"(?<!\bif\s)(?<!\bdo\s)\byou have\b",
        r"আপনার .*হয়েছে",
        r"diagnos",
        r"prescri",
    )
]


def load_validators(root: Path) -> dict[str, Draft202012Validator]:
    return {
        name: Draft202012Validator(
            json.loads((root / "schemas" / f"{name}.schema.json").read_text("utf-8")),
            format_checker=FormatChecker(),
        )
        for name in (*ITEM_TYPES, "approval")
    }


def schema_errors(validator: Draft202012Validator, data: dict[str, Any]) -> Iterator[str]:
    for error in validator.iter_errors(data):
        # Step into oneOf, whose own message only says that nothing matched.
        deepest = best_match([error]) or error
        yield f"{deepest.json_path}: {deepest.message}"


def load_approvals(
    root: Path, validator: Draft202012Validator
) -> tuple[list[dict[str, Any]], list[Issue]]:
    """Valid decisions only, so a malformed file can never approve anything."""
    approvals: list[dict[str, Any]] = []
    issues: list[Issue] = []
    for path in sorted((root / "approvals").glob("*.json")):
        rel = path.relative_to(root).as_posix()
        try:
            records = read_objects(path)
        except ValueError as exc:
            issues.append(Issue(rel, str(exc)))
            continue
        for record in records:
            errors = [Issue(rel, message) for message in schema_errors(validator, record)]
            if not errors:
                try:
                    datetime.fromisoformat(record["decided_at"])
                except ValueError as exc:  # right pattern, impossible date
                    errors = [Issue(rel, f"decided_at: {exc}")]
            issues += errors
            if not errors:
                approvals.append(record)
    return approvals, issues


def _condition_symptoms(condition: dict[str, Any]) -> Iterator[str]:
    if "symptom" in condition:
        yield condition["symptom"]
    if "not" in condition:
        yield from _condition_symptoms(condition["not"])
    for child in (*condition.get("all", ()), *condition.get("any", ())):
        yield from _condition_symptoms(child)


def _references(item: Item) -> Iterator[tuple[str, str]]:
    """(item type or "profile field", id) for everything this item points to."""
    data = item.data
    if item.type == "safety_rule":
        yield "template", data["template_id"]
        for code in _condition_symptoms(data["when"]):
            yield "symptom", code
    elif item.type == "workflow":
        yield "template", data["missing_required_template_id"]
        yield "template", data["out_of_range_template_id"]
        for code in data["entry"]["any_n"]["symptoms"]:
            yield "symptom", code
        for slot in data["slots"]:
            yield "template", slot["question_template_id"]
            for source in slot["sources"]:
                kind, _, ref = source.partition(":")
                if ref:
                    yield ("profile field" if kind == "profile" else kind), ref
    elif item.type == "guidance":
        for code in data["symptom_codes"]:
            yield "symptom", code
        for rule_id in data["red_flag_rule_ids"]:
            yield "safety_rule", rule_id


def _patient_text(item: Item) -> Iterator[tuple[str, str]]:
    """(field, text) shown to patients. Symptom variants are what patients type, so not here."""
    data = item.data
    if item.type == "symptom":
        yield "label_en", data["label_en"]
        yield "label_bn", data["label_bn"]
    elif item.type == "workflow":
        yield "title", data["title"]
    elif item.type == "template" and not data.get("allow_medical_terms", False):
        yield from data["text"].items()
    elif item.type == "guidance":
        yield "title_bn", data["title_bn"]
        yield "title_en", data["title_en"]
        yield "body", item.body


def _own_rules(item: Item) -> Iterator[str]:
    data = item.data
    if item.type == "template":
        for lang, text in data["text"].items():
            if len(text) > data["max_chars"]:
                yield f"{lang} text is {len(text)} characters, max_chars is {data['max_chars']}"
            # A patient would see a mistyped {slot} as is.
            if set(re.findall(r"\{(.*?)\}", text)) != set(data["slots"]):
                yield f"{lang} text does not use exactly the declared slots"
    elif item.type == "workflow":
        slot_ids = [slot["id"] for slot in data["slots"]]
        for slot_id in sorted({s for s in slot_ids if slot_ids.count(s) > 1}):
            yield f"duplicate slot id {slot_id}"
    elif item.type == "guidance":
        if data["slug"] != Path(item.path).parent.name:
            yield f"slug {data['slug']} does not match the folder name"
        headings = set(re.findall(r"^#+[ \t]+(.+?)[ \t]*$", item.body, re.MULTILINE))
        for section in SECTIONS:
            if section not in headings:
                yield f"missing section: {section}"


def _check(item: Item, known: dict[str, set[str]]) -> Iterator[str]:
    yield from _own_rules(item)
    for kind, ref in _references(item):
        if ref not in known[kind]:
            yield f"unknown {kind}: {ref}"
    for field, text in _patient_text(item):
        for pattern in BANNED:
            if match := pattern.search(unicodedata.normalize("NFC", text)):
                yield f'banned phrase in {field}: "{match.group()}"'


def validate_all(root: Path) -> list[Issue]:
    try:
        validators = load_validators(root)
    except (OSError, ValueError) as exc:
        return [Issue("schemas", f"cannot load the schemas: {exc}")]

    items, issues = load_items(root)
    known: dict[str, set[str]] = {type_: set() for type_ in ITEM_TYPES}
    for item in items:
        if item.id in known[item.type]:
            issues.append(Issue(item.path, f"duplicate {item.type} id", item.id))
        known[item.type].add(item.id)
    known["profile field"] = PROFILE_FIELDS

    for item in items:
        # The other checks rely on the shape, so they run only on items that pass their schema.
        messages = list(schema_errors(validators[item.type], item.data)) or _check(item, known)
        issues += [Issue(item.path, message, item.id) for message in messages]

    return issues + load_approvals(root, validators["approval"])[1]
