"""One labelled utterance, in the format of ml/data/README.md, and the checks it must pass."""

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from arogya_ml.synth.frames import LANGS, nfc

Row = dict[str, Any]
Codes = dict[str, list[str]]  # symptom code -> wordings

ONTOLOGY = Path(__file__).parents[4] / "content" / "ontology" / "symptoms.json"
INTENTS = (
    "report_symptom", "answer_yes", "answer_no", "answer_value", "ask_health_info", "emergency",
    "greeting", "thanks", "goodbye", "book_doctor", "nutrition_help", "cost_help", "out_of_scope",
    "smalltalk",
)  # fmt: skip
LABELS = ("SYMPTOM", "DURATION", "SEVERITY", "FREQUENCY", "BODY_PART", "AGE", "SEX")
SEVERITIES = ("mild", "moderate", "severe")
FREQUENCIES = ("rare", "sometimes", "often", "constant")
SOURCES = ("handwritten", "llm")


def load_codes(path: Path = ONTOLOGY) -> Codes:
    return {
        s["code"]: [s["label_en"], s["label_bn"], *s["en_variants"], *s["bn_variants"],
                    *s["banglish_variants"]]
        for s in json.loads(path.read_text(encoding="utf-8"))["items"]
    }  # fmt: skip


def find_code(answer: str, codes: Codes) -> str | None:
    """The code for a code, a code without SYM_, or a wording from the ontology."""
    answer = nfc(answer).strip()
    for code in (answer.upper(), f"SYM_{answer.upper()}"):
        if code in codes:
            return code
    return next(
        (c for c, words in codes.items() if answer.lower() in (nfc(w).lower() for w in words)), None
    )


def build_row(
    row_id: str, text: str, lang: str, intent: str, entities: Iterable[Row], *,
    source: str, **details: Any,
) -> Row:  # fmt: skip
    """Details are duration_days, severity, frequency and reply_to; empty ones are left out."""
    row: Row = {"id": row_id, "text": text, "lang": lang, "intent": intent}
    row["entities"] = sorted(entities, key=lambda e: e["start"])
    return row | {k: v for k, v in details.items() if v not in (None, "")} | {"source": source}


def problems(row: Row, codes: Codes) -> list[str]:
    text = row["text"]
    found = []
    if not text or text != nfc(text):
        found.append("text is empty or not NFC")
    allowed: dict[str, tuple[str, ...]] = {
        "lang": LANGS, "intent": INTENTS, "source": SOURCES,
        "severity": SEVERITIES, "frequency": FREQUENCIES,
    }  # fmt: skip
    for key, values in allowed.items():
        if row.get(key) not in values and (key in row or key in ("lang", "intent", "source")):
            found.append(f"{key} {row.get(key)!r}")
    days = row.get("duration_days", 0)
    if not isinstance(days, int | float) or days < 0:
        found.append(f"duration_days {days!r}")
    end = 0
    for e in row["entities"]:
        words = text[e["start"] : e["end"]]
        if not end <= e["start"] < e["end"] <= len(text) or words != words.strip():
            found.append(f"span {e['start']}-{e['end']} is outside, overlapping or has spaces")
        end = e["end"]
        if e["label"] not in LABELS:
            found.append(f"label {e['label']!r}")
        if e["label"] == "SYMPTOM":
            if e.get("code") not in codes or not isinstance(e.get("negated"), bool):
                found.append(f"{words!r}: needs a known code and negated true/false")
        elif "code" in e or "negated" in e:
            found.append(f"{words!r}: only a SYMPTOM has code and negated")
    return found
