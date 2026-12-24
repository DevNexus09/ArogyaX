"""Label Studio JSON export (made with labelstudio.xml) -> rows in our format."""

from collections import defaultdict
from typing import Any

from arogya_ml.labeling.rows import Codes, Row, build_row, find_code
from arogya_ml.synth.frames import nfc


def _browser_slice(text: str, end: int) -> str:
    """text[:end] where `end` counts like a browser: an emoji is two."""
    return text.encode("utf-16-le")[: end * 2].decode("utf-16-le", errors="ignore")


def _span(text: str, value: Row) -> tuple[int, int]:
    """Offsets in the NFC text, without spaces at the edges."""
    start, end = value["start"], value["end"]
    if text[start:end] != value["text"]:
        start, end = len(_browser_slice(text, start)), len(_browser_slice(text, end))
    words = text[start:end]
    if words != value["text"] or not words.strip():
        raise ValueError(f"marked words {value['text']!r} are not at {value['start']}")
    start += len(words) - len(words.lstrip())
    end -= len(words) - len(words.rstrip())
    return len(nfc(text[:start])), len(nfc(text[:end]))


def _value(result: Row) -> Any:
    value = result["value"]
    if result["type"] == "number":
        return value["number"]
    return value["choices" if result["type"] == "choices" else "text"][0]


def _convert_task(task: Row, results: list[Row], source: str, codes: Codes) -> Row:
    text = task["data"]["text"]
    regions = {r["id"]: r["value"] for r in results if r["type"] == "labels"}
    per_region: defaultdict[str, Row] = defaultdict(dict)
    whole: Row = {}
    for r in results:
        if r["type"] != "labels":
            (per_region[r["id"]] if r["id"] in regions else whole)[r["from_name"]] = _value(r)
    entities = []
    for rid, value in regions.items():
        start, end = _span(text, value)
        entity: Row = {"start": start, "end": end, "label": value["labels"][0]}
        if entity["label"] == "SYMPTOM":
            code = find_code(per_region[rid].get("code", value["text"]), codes)
            if code is None:
                raise ValueError(f"no ontology code for {value['text']!r}")
            entity |= {"code": code, "negated": "negated" in per_region[rid]}
        entities.append(entity)
    try:
        lang, intent = whole.pop("lang"), whole.pop("intent")
    except KeyError as exc:
        raise ValueError(f"{exc} is not filled in") from exc
    row_id = f"{source}-ls-{task['id']}"
    return build_row(row_id, nfc(text), lang, intent, entities, source=source, **whole)


def convert(export: list[Row], source: str, codes: Codes) -> list[Row]:
    """Tasks that nobody labelled are left out. The last annotation of a task counts."""
    rows = []
    for task in export:
        done = [a["result"] for a in task["annotations"] if not a.get("was_cancelled")]
        if not done:
            continue
        try:
            rows.append(_convert_task(task, done[-1], source, codes))
        except ValueError as exc:
            raise ValueError(f"task {task['id']}: {exc}") from exc
    return rows
