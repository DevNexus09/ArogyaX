"""Reads content/ into items and gives each one the hash that doctor approvals refer to."""

import hashlib
import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, get_args

import frontmatter
import yaml

# item type -> (folder, key field) for the JSON types
JSON_TYPES = {
    "symptom": ("ontology", "code"),
    "safety_rule": ("safety", "id"),
    "workflow": ("workflows", "id"),
    "template": ("templates", "id"),
}
ItemType = Literal["symptom", "safety_rule", "workflow", "template", "guidance"]
ITEM_TYPES: tuple[str, ...] = get_args(ItemType)
LANGS = ("bn", "en")


@dataclass(frozen=True)
class Issue:
    path: str
    message: str
    item_id: str = ""

    def __str__(self) -> str:
        where = f"{self.path} [{self.item_id}]" if self.item_id else self.path
        return f"{where}: {self.message}"


@dataclass(frozen=True)
class Item:
    type: str
    id: str
    path: str
    data: dict[str, Any]  # the JSON object, or the front-matter for guidance
    hash: str
    body: str = ""  # guidance markdown without front-matter
    lang: str = ""  # guidance only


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
    """One object, a list, or {"authoring_status": …, "items": [...]}; ValueError otherwise."""
    data = json.loads(path.read_text("utf-8"))
    if isinstance(data, dict) and "items" in data:
        if data.keys() != {"authoring_status", "items"}:
            raise ValueError("a file with 'items' must have only 'authoring_status' and 'items'")
        if data["authoring_status"] not in ("draft", "ready"):
            raise ValueError("authoring_status must be draft or ready")
        data = data["items"]
    objects = data if isinstance(data, list) else [data]
    if not all(isinstance(obj, dict) for obj in objects):
        raise ValueError("expected JSON objects")
    return objects


def _read_guidance(path: Path, rel: str) -> Item:
    raw = path.read_text("utf-8")
    meta, body = frontmatter.parse(raw)
    # YAML turns `accessed: 2026-12-01` into a date; the schema wants plain JSON types.
    data = json.loads(json.dumps(meta, default=str))
    return Item(
        type="guidance",
        id=f"{path.parent.name}.{path.stem}",
        path=rel,
        data=data,
        hash=canonical_hash(raw),
        body=body,
        lang=path.stem,
    )


def _guidance_files(root: Path) -> Iterator[Path]:
    for folder in sorted((root / "guidance").glob("*/")):
        for lang in LANGS:
            yield folder / f"{lang}.md"


def load_items(root: Path) -> tuple[list[Item], list[Issue]]:
    """Every item that can be read, plus an issue per file that cannot.

    Files starting with "_" are working notes, not content.
    """
    items: list[Item] = []
    issues: list[Issue] = []
    for type_, (folder, key) in JSON_TYPES.items():
        for path in sorted((root / folder).glob("[!_]*.json")):
            rel = path.relative_to(root).as_posix()
            try:
                objects = read_objects(path)
            except ValueError as exc:  # includes bad JSON and bad UTF-8
                issues.append(Issue(rel, str(exc)))
                continue
            items += [Item(type_, str(o.get(key, "?")), rel, o, canonical_hash(o)) for o in objects]
    for path in _guidance_files(root):
        rel = path.relative_to(root).as_posix()
        try:
            items.append(_read_guidance(path, rel))
        except FileNotFoundError:
            issues.append(Issue(rel, "missing: every topic needs bn.md and en.md"))
        except (ValueError, yaml.YAMLError) as exc:
            issues.append(Issue(rel, f"cannot be read: {exc}"))
    return items, issues
