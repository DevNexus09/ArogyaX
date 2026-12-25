"""Language identifier (design §6.1 step 3). Twin of frontend/src/ai/nlp/langid.ts.

Script shares decide bn and mixed; a character n-gram model decides en or banglish.
"""

import json
import math
import re
from functools import cache
from pathlib import Path
from typing import Any, Literal, NamedTuple

WEIGHTS = Path(__file__).parents[4] / "content" / "nlp" / "langid_weights.json"
BUCKETS = 2**18
MIXED_SHARE = 0.15
_BENGALI = re.compile("[\u0980-\u09ff]")
_LATIN = re.compile("[a-z]")

Lang = Literal["bn", "en", "banglish", "mixed"]


class LangId(NamedTuple):
    lang: Lang
    confidence: float
    """1 when the script decided; 0 when there is no letter to go on (then lang means nothing)."""


@cache
def _shipped() -> dict[str, Any]:
    model: dict[str, Any] = json.loads(WEIGHTS.read_text("utf-8"))
    return model


def buckets(text: str) -> dict[int, None]:
    """The distinct 1-4-gram buckets (FNV-1a 32-bit over UTF-8), in order of first appearance."""
    chars = [c.encode() for c in f" {text} "]
    found: dict[int, None] = {}
    for start in range(len(chars)):
        value = 0x811C9DC5
        for char in chars[start : start + 4]:
            for byte in char:
                value = (value ^ byte) * 0x01000193 & 0xFFFFFFFF
            found[value % BUCKETS] = None
    return found


def identify(text: str, model: dict[str, Any] | None = None) -> LangId:
    """The language of a text that went through normalize()."""
    bengali, latin = len(_BENGALI.findall(text)), len(_LATIN.findall(text))
    letters = bengali + latin
    if not letters:
        return LangId("en", 0.0)
    if latin / letters < MIXED_SHARE:
        return LangId("bn", 1.0)
    if bengali / letters >= MIXED_SHARE:
        return LangId("mixed", 1.0)
    model = model or _shipped()
    found = buckets(text)
    total = 0.0
    for bucket in found:
        total += model["weights"].get(str(bucket), 0.0)
    banglish = 1 / (1 + math.exp(-(model["bias"] + total / math.sqrt(len(found)))))
    if banglish >= model["threshold"]:
        return LangId("banglish", banglish)
    return LangId("en", 1 - banglish)
