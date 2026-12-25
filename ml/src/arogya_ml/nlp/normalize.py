"""Text normalizer (design §6.1 step 2). Twin of frontend/src/ai/nlp/normalize.ts.

The rules are data: content/nlp/normalization.json. Change them there, for both languages at once.
"""

import json
import re
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

_DATA = json.loads(
    (Path(__file__).parents[4] / "content" / "nlp" / "normalization.json").read_text("utf-8")
)
_DIGITS = {ord(digit): str(n) for n, digit in enumerate(_DATA["digits"])}
_VARIANTS = {other: kept for kept, others in _DATA["variants"].items() for other in others}
_WORD = re.compile("[^ ]+")


class Normalized(NamedTuple):
    text: str
    offsets: list[int]
    """offsets[i] is where text[i] came from. The words text[a:b] are
    original[offsets[a]:offsets[b]] when a space follows them; for the last word, up to the end."""


def _rule(rule: dict[str, Any]) -> tuple[re.Pattern[str], Callable[[re.Match[str]], str]]:
    to, repeat = rule["to"], rule["repeat"]
    return re.compile(rule["from"]), lambda m: (m[1] or "") * repeat + to if repeat else to


_RULES = [_rule(r) for r in _DATA["rules"]]


def _rewrite(
    done: Normalized, pattern: re.Pattern[str], replace: Callable[[re.Match[str]], str]
) -> Normalized:
    text, offsets = done
    parts: list[str] = []
    moved: list[int] = []
    last = 0
    for m in pattern.finditer(text):
        new = replace(m)
        parts += (text[last : m.start()], new)
        moved += offsets[last : m.start()]
        moved += (offsets[min(m.start() + i, m.end() - 1)] for i in range(len(new)))
        last = m.end()
    return Normalized("".join(parts) + text[last:], moved + offsets[last:])


def normalize(text: str) -> Normalized:
    plain = [unicodedata.normalize("NFD", c).lower().translate(_DIGITS) for c in text]
    done = Normalized("".join(plain), [i for i, chars in enumerate(plain) for _ in chars])
    for pattern, replace in _RULES:
        done = _rewrite(done, pattern, replace)
    return _rewrite(done, _WORD, lambda m: _VARIANTS.get(m[0], m[0]))
