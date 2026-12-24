"""Seeded typing noise. Every letter carries its entity, so spans stay right after each edit."""

import random
from dataclasses import replace

import regex

from arogya_ml.synth.frames import BANGLA_DIGITS, Entity, nfc

Unit = tuple[str, int | None]  # one visible letter, index of its entity

ASCII_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
NEIGHBOURS = {
    "a": "sq", "b": "vn", "c": "xv", "d": "sf", "e": "wr", "f": "dg", "g": "fh", "h": "gj",
    "i": "uo", "j": "hk", "k": "jl", "l": "k", "m": "n", "n": "bm", "o": "ip", "p": "o",
    "q": "w", "r": "et", "s": "ad", "t": "ry", "u": "yi", "v": "cb", "w": "qe", "x": "zc",
    "y": "tu", "z": "x",
}  # fmt: skip
# Everyday words Bangla speakers often type in English. Never symptoms: those are entities.
CODE_SWITCH = {
    "ডাক্তার": "doctor", "সমস্যা": "problem", "হাসপাতাল": "hospital", "ওষুধ": "medicine",
    "সকালে": "morning এ", "রাতে": "night এ", "অফিস": "office", "পরীক্ষা": "test",
    "সাহায্য": "help", "জরুরি": "emergency", "খাবার": "food", "ধন্যবাদ": "thanks",
}  # fmt: skip
NUKTA, HASANTA = "\u09bc", "\u09cd"
# (written correctly, typed instead). Most confusions go one way: people simplify.
CONFUSED = [
    ("ি", "ী"), ("ী", "ি"), ("ু", "ূ"), ("ূ", "ু"), ("শ", "স"), ("স", "শ"),
    ("ষ", "শ"), ("ণ", "ন"), (nfc("ড়"), "র"), ("য", "জ"), ("ঁ", ""),
]  # fmt: skip
# Words people stretch when they type with feeling.
STRETCHED = set(
    "khub onek please pls plz bhai vai hello helo so very bad help na thanks taratari ektu valo "
    "খুব অনেক প্লিজ ভাই না হ্যালো ভালো".split()
)
MIN_TYPO_WORD = 5  # shorter words carry meaning in every letter: "na", "nai", "jor", "din"


def _words(units: list[Unit]) -> list[tuple[int, int]]:
    out, start = [], None
    for i, (g, _) in enumerate([*units, (" ", None)]):
        if regex.match(r"[\w\p{M}]", g):
            start = i if start is None else start
        elif start is not None:
            out.append((start, i))
            start = None
    return out


def _word(units: list[Unit], rng: random.Random, script: str) -> tuple[int, int] | None:
    long = [
        (a, b)
        for a, b in _words(units)
        if b - a >= (MIN_TYPO_WORD if script == "Latin" else 4)
        and all(regex.match(rf"\p{{{script}}}", g) and not g.isdigit() for g, _ in units[a:b])
    ]
    return rng.choice(long) if long else None


def _bangla_typo(units: list[Unit], rng: random.Random) -> None:
    """Letters that sound alike are what people confuse in Bangla, not neighbours on a keyboard."""
    spots = [
        (i, wrong, right)
        for a, b in _words(units)
        if b - a >= 3
        for i in range(a, b)
        for wrong, right in CONFUSED
        if wrong in units[i][0]
        and (NUKTA in wrong) == (NUKTA in units[i][0])  # the য inside য় is another letter
        and HASANTA not in units[i][0] + units[i - 1][0]  # leave joined letters (প্র) alone
    ]
    if spots:
        i, old, new = rng.choice(spots)
        units[i] = (units[i][0].replace(old, new), units[i][1])


def _typo(units: list[Unit], rng: random.Random, script: str) -> None:
    if script == "Bengali":
        _bangla_typo(units, rng)
        return
    word = _word(units, rng, script)
    if not word:
        return
    i = rng.randrange(word[0] + 1, word[1] - 1)  # first and last letters are rarely wrong
    g, ent = units[i]
    kind = rng.choice(["neighbour", "swap", "drop", "double"])
    if kind == "neighbour" and g.lower() in NEIGHBOURS:
        units[i] = (rng.choice(NEIGHBOURS[g.lower()]), ent)
    elif kind == "swap":
        units[i], units[i + 1] = (units[i + 1][0], ent), (g, units[i + 1][1])
    elif kind == "drop":
        del units[i]
    else:
        units.insert(i, (g, ent))


def _drop_vowel(units: list[Unit], rng: random.Random, script: str) -> None:
    word = _word(units, rng, "Latin")
    vowels = [i for i in range(word[0] + 1, word[1] - 1) if units[i][0] in "aeiou"] if word else []
    if vowels:
        del units[rng.choice(vowels)]


def _elongate(units: list[Unit], rng: random.Random, script: str) -> None:
    """ "khubbb", "pleaseee", "অনেককক": only words that carry feeling."""
    spots = [b for a, b in _words(units) if "".join(g for g, _ in units[a:b]).lower() in STRETCHED]
    if spots:
        end = rng.choice(spots)
        g, ent = units[end - 1]
        units[end:end] = [(g[-1], ent)] * rng.randint(1, 3)


def _join_words(units: list[Unit], rng: random.Random, script: str) -> None:
    """Remove one space, but never glue an entity to its neighbour or hide a short word."""
    spaces = [
        i
        for i in range(1, len(units) - 1)
        if units[i][0] == " " and units[i - 1][1] == units[i + 1][1]
    ]
    lengths = {i: (a, b) for a, b in _words(units) for i in (a, b)}
    ok = []
    for i in spaces:
        left, right = lengths.get(i), lengths.get(i + 1)
        if left and right:
            number = units[i - 1][0].isdigit() and units[i][1] is not None
            if number or min(left[1] - left[0], right[1] - right[0]) >= 4:
                ok.append(i)
    if ok:
        del units[rng.choice(ok)]


def _case(units: list[Unit], rng: random.Random, script: str) -> None:
    kind = rng.choices(["lower", "first", "upper"], [5, 3, 1])[0]
    for i, (g, ent) in enumerate(units):
        upper = kind == "upper" or (kind == "first" and i == 0)
        units[i] = (g.upper() if upper else g.lower(), ent)


def _punctuation(units: list[Unit], rng: random.Random, script: str) -> None:
    """Phone users skip full stops and commas. "?" stays: it is a signal."""
    if rng.random() < 0.7:
        if units and units[-1][0] in ".।!":
            units.pop()
    else:
        units[:] = [u for u in units if u[0] not in ",.।!" or u[1] is not None]


def _digits(units: list[Unit], rng: random.Random, script: str) -> None:
    table = BANGLA_DIGITS if any(g in "0123456789" for g, _ in units) else ASCII_DIGITS
    units[:] = [(g.translate(table), ent) for g, ent in units]


def _code_switch(units: list[Unit], rng: random.Random, script: str) -> None:
    for a, b in _words(units):
        english = CODE_SWITCH.get("".join(g for g, _ in units[a:b]))
        if english and all(ent is None for _, ent in units[a:b]):
            units[a:b] = [(ch, None) for ch in english]
            return


OPS = {
    "typo": (_typo, 4), "vowel_drop": (_drop_vowel, 1), "elongation": (_elongate, 0.7),
    "missing_space": (_join_words, 0.7), "case": (_case, 3), "punctuation": (_punctuation, 4),
    "digits": (_digits, 1), "code_switch": (_code_switch, 2),
}  # fmt: skip
OPS_FOR = {
    "en": ["typo", "elongation", "missing_space", "case", "punctuation"],
    "banglish": ["typo", "vowel_drop", "elongation", "missing_space", "case", "punctuation"],
    "bn": ["typo", "elongation", "missing_space", "punctuation", "digits"],
    "mixed": ["typo", "missing_space", "case", "punctuation", "digits", "code_switch"],
}


def add_noise(
    text: str, entities: list[Entity], rng: random.Random, lang: str, rate: float
) -> tuple[str, list[Entity], list[str]]:
    """Returns (text, moved entities, names of the edits). Same seed, same result."""
    if rng.random() >= rate:
        return text, entities, []
    units: list[Unit] = []
    for m in regex.finditer(r"\X", text):
        ent = next((i for i, e in enumerate(entities) if e.start <= m.start() < e.end), None)
        units.append((m[0], ent))

    names = [n for n in OPS_FOR[lang] if n != "digits" or regex.search(r"\d", text)]
    script = "Latin" if lang in ("en", "banglish") else "Bengali"
    done: list[str] = []
    wanted = rng.choice([1, 1, 2, 2, 3])
    for _ in range(20):
        if len(done) == wanted or not names:
            break
        name = rng.choices(names, [OPS[n][1] for n in names])[0]
        names.remove(name)
        before = list(units)
        OPS[name][0](units, rng, script)
        if units != before:
            done.append(name)

    out = ""
    bounds: dict[int, tuple[int, int]] = {}
    for g, unit_ent in units:
        if unit_ent is not None:
            bounds[unit_ent] = (bounds.get(unit_ent, (len(out), 0))[0], len(out) + len(g))
        out += g
    if out == text or nfc(out) != out or set(bounds) != set(range(len(entities))):
        return text, entities, []
    moved = [replace(e, start=bounds[i][0], end=bounds[i][1]) for i, e in enumerate(entities)]
    return out, moved, done
