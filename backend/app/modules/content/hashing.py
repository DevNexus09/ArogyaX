"""Reads content/ into items and gives each one the hash that doctor approvals refer to.

Copied from ml/src/arogya_ml/content (items.py, and the references in validate.py): the two
projects do not depend on each other. Both test suites check the hashes in
ml/tests/fixtures/content_hashes.json, so a change on one side only fails.

Schemas and banned phrases are not checked here: `arogya-ml content validate` (CI) does that.
"""

import hashlib
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]

from app.modules.content.models import ContentItemType

# item type -> (folder, key field) for the JSON types
JSON_TYPES = {
    ContentItemType.SYMPTOM: ("ontology", "code"),
    ContentItemType.SAFETY_RULE: ("safety", "id"),
    ContentItemType.WORKFLOW: ("workflows", "id"),
    ContentItemType.TEMPLATE: ("templates", "id"),
}
LANGS = ("bn", "en")
_KEY = re.compile(r"[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+)?")  # also used in approval file names


class ContentError(ValueError):
    """Content that cannot be imported, packed or published. The message is for the CLI user."""


@dataclass(frozen=True)
class SourceItem:
    type: ContentItemType
    key: str
    hash: str
    body: dict[str, Any]


def canonical_hash(item: dict[str, Any] | str) -> str:
    """sha256 of key-sorted JSON, or of markdown with LF line endings.

    Approvals are keyed by this value: changing the algorithm voids all of them.
    """
    if isinstance(item, str):
        text = item.replace("\r\n", "\n").replace("\r", "\n")
    else:
        text = json.dumps(item, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_objects(path: Path) -> list[dict[str, Any]]:
    """One object, a list, or {"authoring_status": …, "items": [...]}."""
    data = json.loads(path.read_text("utf-8"))
    if isinstance(data, dict) and "items" in data:
        data = data["items"]
    objects = data if isinstance(data, list) else [data]
    if not all(isinstance(obj, dict) for obj in objects):
        raise ValueError("expected JSON objects")
    return objects


def _read_markdown(type_: ContentItemType, key: str, lang: str, path: Path) -> SourceItem:
    raw = path.read_text("utf-8")
    parts = re.split(r"^---[ \t]*$", raw, maxsplit=2, flags=re.MULTILINE)
    if len(parts) != 3 or parts[0].strip():
        raise ValueError("missing --- front-matter block")
    # YAML turns `accessed: 2026-12-01` into a date; JSONB wants plain JSON types.
    meta = json.loads(json.dumps(yaml.safe_load(parts[1]), default=str))
    body = {"frontmatter": meta, "markdown": parts[2].strip(), "lang": lang}
    return SourceItem(type_, key, canonical_hash(raw), body)


def _read_all(root: Path) -> Iterator[tuple[Path, SourceItem]]:
    path = root
    try:
        # Files starting with "_" are working notes, not content.
        for type_, (folder, key) in JSON_TYPES.items():
            for path in sorted((root / folder).glob("[!_]*.json")):
                for obj in read_objects(path):
                    yield path, SourceItem(type_, str(obj.get(key, "")), canonical_hash(obj), obj)
        for topic in sorted((root / "guidance").glob("*/")):
            for lang in LANGS:
                path = topic / f"{lang}.md"
                key = f"{topic.name}.{lang}"
                yield path, _read_markdown(ContentItemType.GUIDANCE, key, lang, path)
        for path in sorted((root / "consents").glob("*.*.md")):
            lang = path.stem.rpartition(".")[2]
            yield path, _read_markdown(ContentItemType.CONSENT_TEXT, path.stem, lang, path)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        raise ContentError(f"{path}: {exc}") from exc


def load_items(root: Path) -> list[SourceItem]:
    """Every item under content/. One unreadable file fails all: an import is all or nothing."""
    items: dict[tuple[str, str], SourceItem] = {}
    for path, item in _read_all(root):
        if not _KEY.fullmatch(item.key):
            raise ContentError(f"{path}: bad or missing id {item.key!r}")
        if (item.type, item.key) in items:
            raise ContentError(f"{path}: duplicate {item.type.value} {item.key}")
        items[item.type, item.key] = item
    if not items:
        raise ContentError(f"{root}: no content found")
    return list(items.values())


def _condition_symptoms(condition: dict[str, Any]) -> Iterator[str]:
    if "symptom" in condition:
        yield condition["symptom"]
    if "not" in condition:
        yield from _condition_symptoms(condition["not"])
    for child in (*condition.get("all", ()), *condition.get("any", ())):
        yield from _condition_symptoms(child)


def references(type_: ContentItemType, data: dict[str, Any]) -> Iterator[tuple[str, str]]:
    """(item type, key) of every item a safety rule or workflow cannot work without."""
    if type_ == ContentItemType.SAFETY_RULE:
        yield "template", data["template_id"]
        for code in _condition_symptoms(data["when"]):
            yield "symptom", code
    elif type_ == ContentItemType.WORKFLOW:
        yield "template", data["missing_required_template_id"]
        yield "template", data["out_of_range_template_id"]
        for code in data["entry"]["any_n"]["symptoms"]:
            yield "symptom", code
        for slot in data["slots"]:
            yield "template", slot["question_template_id"]
            for source in slot["sources"]:
                kind, _, ref = source.partition(":")
                if kind == "symptom":
                    yield "symptom", ref
