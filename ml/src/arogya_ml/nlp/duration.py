"""How long has it lasted? Twin of frontend/src/ai/nlp/duration.ts.

The words are data: content/nlp/duration.json.
"""

import math
import re
from typing import NamedTuple

from arogya_ml.nlp.tokens import Span, find_at, lexicon, load, tokenize

_DATA = load("duration")
_NUMBERS: dict[tuple[str, ...], float | None] = {
    **lexicon([(None, _DATA["vague_numbers"])]),
    **lexicon((float(n), words) for n, words in _DATA["numbers"].items()),
}
_UNITS = {
    w: days for (w,), days in lexicon((u["days"], u["words"]) for u in _DATA["units"]).items()
}
_PHRASES = lexicon((p["days"], p["words"]) for p in _DATA["phrases"])
# "tindin", "অনেকদিন"
_JOINED = {
    number[0] + unit: (value, unit)
    for number, value in _NUMBERS.items()
    for unit in _UNITS
    if len(number) == 1 and number[0] not in ("a", "an")
}
_RANGE = {w for (w,) in lexicon([(None, _DATA["range_words"])])}
_NOT_AFTER, _NOT_BEFORE, _OWNER_UNITS, _OWNERS, _SINCE = (
    {w for (w,) in lexicon([(None, _DATA[key])])}
    for key in ("not_after", "not_before", "owner_units", "owners", "since_words")
)
_DIGITS = re.compile(r"([0-9]+(?:\.[0-9]+)?)(.*)")


class Duration(NamedTuple):
    days: float | None
    vague: bool
    """The patient gave a duration without a number: "onek din"."""
    span: Span | None


class _Amount(NamedTuple):
    value: float | None
    unit: str
    end: int


def _number(words: list[str], at: int) -> tuple[float | None, int] | None:
    """(value, tokens used); the value of "koyek" is None."""
    if at < len(words) and (m := _DIGITS.fullmatch(words[at])) and not m[2]:
        return float(m[1]), 1
    n = find_at(words, at, _NUMBERS)
    return (_NUMBERS[tuple(words[at : at + n])], n) if n else None


def _amount(words: list[str], at: int) -> _Amount | None:
    """A number with its unit: "3 din", "3din", "tindin", "2-3 din", "2 or 3 days"."""
    if words[at] in _JOINED:
        return _Amount(*_JOINED[words[at]], at + 1)
    if (m := _DIGITS.fullmatch(words[at])) and m[2] in _UNITS:
        return _Amount(float(m[1]), m[2], at + 1)
    first = _number(words, at)
    if first is None:
        return None
    value, end = first[0], at + first[1]
    if end < len(words) and words[end] in _UNITS:
        return _Amount(value, words[end], end + 1)
    if end < len(words) and words[end] in _RANGE:
        end += 1
    # A range counts as its longer end.
    second = _number(words, end)
    if second is None or value is None or second[0] is None or second[0] <= value:
        return None
    end += second[1]
    if end < len(words) and words[end] in _UNITS:
        return _Amount(second[0], words[end], end + 1)
    return None


def _is_duration(words: list[str], start: int, found: _Amount) -> bool:
    """Not an age ("45 bochor"), a rate ("3 times a day") or a later time ("2 din por")."""
    before = words[start - 1] if start else ""
    after = words[found.end] if found.end < len(words) else ""
    if before in _NOT_AFTER or after in _NOT_BEFORE:
        return False
    genitive = after in ("er", "এর")
    owner = words[found.end + 1 : found.end + 2] if genitive else [after]
    if (genitive or found.unit in _OWNER_UNITS) and not _OWNERS.isdisjoint(owner):
        return False
    # "amar meye 6 bochor" is an age; "5 bochor dhore" is not.
    return _UNITS[found.unit] < 365 or before in _SINCE or after in _SINCE


def parse_duration(text: str) -> Duration:
    """The first duration in a text. The span is a position in this text."""
    tokens = tokenize(text)
    words = [t.text for t in tokens]
    for at in range(len(words)):
        days: float | None = None
        n = find_at(words, at, _PHRASES)
        if n:
            days, end = _PHRASES[tuple(words[at : at + n])], at + n
        else:
            found = _amount(words, at)
            if found is None or not _is_duration(words, at, found):
                continue
            end = found.end
            if found.value is not None:
                days = math.floor(found.value * _UNITS[found.unit] * 100 + 0.5) / 100
        return Duration(days, days is None, (tokens[at].start, tokens[end - 1].end))
    return Duration(None, False, None)
