"""Checks an LLM sentence against its frame and computes the entity spans.

The LLM is never trusted to label: spans come from finding the required words, and a sentence that
adds or contradicts facts is rejected.
"""

from collections.abc import Iterable
from dataclasses import replace

import regex

from arogya_ml.synth.frames import Entity, Frame, Sampler, nfc

WORD = r"[\w\p{M}'’]"  # noqa: RUF001
TOKEN = regex.compile(rf"{WORD}+|[^\w\s]")
PHONE = regex.compile(r"(?:\+?88)?01[\d০-৯-]{9,}|@\w+|https?://")  # noqa: RUF001
BENGALI, LATIN = regex.compile(r"\p{Bengali}"), regex.compile(r"\p{Latin}")
OTHER_SCRIPT = regex.compile(r"[^\P{L}\p{Bengali}\p{Latin}]")
INVISIBLE = regex.compile(r"[\u200b\u2060\ufeff]")


class RejectedText(ValueError):
    pass


def _any_of(words: Iterable[str]) -> str:
    return "|".join(regex.escape(w) for w in sorted(set(words), key=len, reverse=True))


class Labeler:
    def __init__(self, sampler: Sampler) -> None:
        cfg = sampler.config
        self.config = cfg
        self.has_cue = sampler.has_cue
        suffixes = cfg["suffixes"]
        self._suffix = rf"(?:{_any_of(suffixes['latin'] + suffixes['bengali'])})?(?!{WORD})"
        # English words take English endings only: "man" + Banglish "y" would match "many".
        self._english_suffix = rf"(?:{_any_of(suffixes['english'])})?(?!{WORD})"
        self._english_surfaces = {
            w.lower()
            for w in [
                *(v for code in sampler.symptoms for v in sampler.symptom_surfaces(code, "en")),
                *cfg["sex_words"]["en"],
                *cfg["body_parts"]["en"],
                *(
                    w
                    for kind in ("severity", "frequency")
                    for ws in cfg[kind]["en"].values()
                    for w in ws
                ),
            ]
        }
        self._loose_symptom = self._pattern(cfg["symptom_words"].split())
        age_units = [w for u in cfg["age_units"].values() for ws in u.values() for w in ws]
        self._age_unit = regex.compile(
            rf"[\s-]*(?:{_any_of(age_units)}){self._suffix}", regex.IGNORECASE
        )

        codes: dict[str, str] = {}
        for code in sampler.symptoms:
            for lang in ("bn", "en", "banglish"):
                for surface in sampler.symptom_surfaces(code, lang):
                    codes[surface.lower()] = code
        self._codes = codes
        self._symptom = self._pattern(codes)
        self._extra_symptoms = {
            code: self._raw(patterns) for code, patterns in cfg["extra_symptoms"].items()
        }
        self._unclear_strict = self._raw(cfg["unclear_strict"])
        self._unclear = self._raw(cfg["unclear_anywhere"])
        self._doctor = regex.compile(rf"\s+(?:{_any_of(cfg['doctor_words'])})", regex.IGNORECASE)

        def flat(section: str) -> list[tuple[str, str]]:
            return [
                (word.lower(), level)
                for levels in cfg[section].values()
                for level, words in levels.items()
                for word in words
            ]

        self._levels = {"SEVERITY": dict(flat("severity")), "FREQUENCY": dict(flat("frequency"))}
        self._sex = self._pattern(w for words in cfg["sex_words"].values() for w in words)
        # Very short words ("pa", "hat") have other meanings, so only longer ones are safe to add.
        parts = [w for words in cfg["body_parts"].values() for w in words]
        self._body = self._pattern(w for w in parts if len(w) >= (4 if w.isascii() else 3))
        self._extra_body = self._raw(cfg["extra_body_parts"])

        langs = ("bn", "en", "banglish")
        numbers = [w for lang in langs for w in cfg["number_words"][lang]] + ["a", "an"]
        units = [
            w for table in ("units", "age_units") for u in cfg[table].values() for lang in langs
            for w in u[lang]
        ]  # fmt: skip
        units += [w[:-1] for w in units if w.isascii() and w.endswith("s") and len(w) > 3]
        phrases = [p for table in cfg["time_phrases"].values() for p in table]
        self._time = regex.compile(
            rf"(?<!{WORD})(?:(?:[\d০-৯]+|{_any_of(numbers)})[\s-]*(?:{_any_of(units)}){self._suffix}"  # noqa: RUF001
            rf"|(?:{_any_of(phrases)})(?!{WORD}))",
            regex.IGNORECASE,
        )

        english = set(cfg["english_words"].split())
        self._english = english
        ontology_words = {w for c in sampler.symptoms.values() for v in c["banglish_variants"]
                          for w in v.lower().split()}  # fmt: skip
        ontology_english = {w for c in sampler.symptoms.values()
                            for v in [*c["en_variants"], c["label_en"]]
                            for w in v.lower().split()}  # fmt: skip
        self._banglish = set(cfg["banglish_words"].split()) - {"to", "ta", "no", "o", "i", "r"}
        self._banglish -= {"take", "age", "hole", "din", "den", "ate", "rate", "dam", "ma", "moto"}
        self._banglish |= {w for w in ontology_words - ontology_english - english if len(w) > 2}
        self._breaks = set(cfg["clause_breaks"])
        self._before, self._after = (set(cfg["negation_cues"][k]) for k in ("before", "after"))
        self._absence = set(cfg["absence_cues"])

    @staticmethod
    def _raw(patterns: list[str]) -> "regex.Pattern[str]":
        return regex.compile(rf"(?<!{WORD})(?:{'|'.join(patterns)})(?!{WORD})", regex.IGNORECASE)

    def _pattern(self, words: Iterable[str]) -> "regex.Pattern[str]":
        words = {w.lower() for w in words}
        english = words & self._english_surfaces
        parts = [
            rf"(?P<surface>{_any_of(group)}){suffix}"
            for group, suffix in ((words - english, self._suffix), (english, self._english_suffix))
            if group
        ]
        return regex.compile(rf"(?<!{WORD})(?:{'|'.join(parts)})", regex.IGNORECASE)

    @staticmethod
    def clean(text: str) -> str:
        return " ".join(INVISIBLE.sub("", nfc(text)).split())

    def label(self, frame: Frame, text: str) -> list[Entity]:
        """Entities in reading order. Raises RejectedText when the text does not match the frame."""
        if not text or len(text) > self.config["max_chars"]:
            raise RejectedText("empty or too long")
        if PHONE.search(text):
            raise RejectedText("contains a phone number or link")
        if OTHER_SCRIPT.search(text):
            raise RejectedText("letters from another script")
        found: list[Entity] = []

        def free(start: int, end: int) -> bool:
            return all(end <= e.start or start >= e.end for e in found)

        # Severity and frequency last: which "ektu" counts depends on where the symptoms are.
        for r in sorted(frame.required, key=lambda r: (r.label in self._levels, -len(r.surface))):
            hits = [
                Entity(m.start(), m.end(), r.label, r.code, r.negated)
                for m in self._pattern([r.surface]).finditer(text)
                if free(*m.span())
            ]
            if not hits:
                raise RejectedText(f"missing {r.label}")
            if r.label in self._levels:
                hits = [self._nearest_to_symptom(text, hits, found)]
            if r.label == "AGE" and (unit := self._age_unit.match(text, hits[0].end)):
                hits = [replace(hits[0], end=unit.end())]  # asked for "45", got "45 bochor"
            found += hits
        self._check_language(frame, text)
        for e in found:
            if e.label == "SYMPTOM":
                self._check_negation(text, e, found)
        self.add_unplanned(frame, text, found)
        return sorted(found, key=lambda e: e.start)

    def add_unplanned(self, frame: Frame, text: str, found: list[Entity]) -> None:
        """Label what the text mentions beyond the plan, or raise RejectedText if it is unclear."""

        def free(start: int, end: int) -> bool:
            return all(end <= e.start or start >= e.end for e in found)

        strict = frame.intent in self.config["strict_intents"]
        unclear = self._unclear_strict.search(text) if strict else None
        if self._unclear.search(text) or (unclear and free(*unclear.span())):
            raise RejectedText("unclear wording")
        for m in self._time.finditer(text):
            if free(*m.span()):
                raise RejectedText("extra DURATION or AGE")
        symptoms = [e for e in found if e.label == "SYMPTOM"]
        mentions = [
            (m.start(), m.end(), self._codes[m["surface"].lower()])
            for m in self._symptom.finditer(text)
        ]
        mentions += [
            (m.start(), m.end(), code)
            for code, pattern in self._extra_symptoms.items()
            for m in pattern.finditer(text)
        ]
        for start, end, code in mentions:
            if free(start, end):
                extra = Entity(start, end, "SYMPTOM", code)
                # Unplanned symptom: safe to label only when nothing near it could deny it.
                if self._cue_near(text, extra, found, before=8, after=8):
                    raise RejectedText("extra SYMPTOM that may be negated")
                if extra.code in self.config["emergency_only"] and frame.intent != "emergency":
                    raise RejectedText("extra SYMPTOM that is an emergency")
                found.append(extra)
                symptoms.append(extra)
        for label, pattern in (
            ("SEX", self._sex),
            ("BODY_PART", self._body),
            ("BODY_PART", self._extra_body),
        ):
            found += [
                Entity(m.start(), m.end(), label)
                for m in pattern.finditer(text)
                if free(*m.span()) and not (label == "SEX" and self._doctor.match(text, m.end()))
            ]
        if symptoms and frame.intent in self.config["no_symptom_intents"]:
            raise RejectedText("mentions a symptom but is not about health")
        # "back and throat pain": a body part next to a pain the ontology could not name.
        unnamed_pain = frame.intent == "ask_health_info" and any(
            e.label == "BODY_PART" for e in found
        )
        if strict or unnamed_pain:
            for m in self._loose_symptom.finditer(text):
                if free(*m.span()):
                    raise RejectedText("unlabelled symptom word")
        self._add_degrees(frame, text, found, symptoms)

    # -- language -----------------------------------------------------------------------------

    def _check_language(self, frame: Frame, text: str) -> None:
        bengali, latin = len(BENGALI.findall(text)), len(LATIN.findall(text))
        share = bengali / max(1, bengali + latin)
        words = {w.lower() for w in regex.findall(rf"{WORD}+", text)}
        banglish, english = len(words & self._banglish), len(words & self._english)
        ok = {
            "bn": share >= 0.95,
            "en": bengali == 0 and banglish == 0,
            "banglish": bengali == 0 and (banglish >= max(1, english)),
            "mixed": 0.12 <= share <= 0.88,
        }[frame.lang]
        # "45" or "১২" alone is a fine answer in any language with that script.
        if not ok and not (bengali + latin == 0 and frame.reply_to):
            raise RejectedText(f"wrong language for {frame.lang}")

    # -- negation -----------------------------------------------------------------------------

    def _cue_near(
        self, text: str, e: Entity, found: list[Entity], *, before: int, after: int
    ) -> str | None:
        """First negation cue in the same clause, skipping words inside other entities."""

        def scan(tokens: list["regex.Match[str]"], cues: set[str], limit: int) -> str | None:
            for m in tokens[:limit]:
                word: str = m[0].lower().replace("’", "'")  # noqa: RUF001
                if word in self._breaks:
                    return None
                inside = any(x.start <= m.start() < x.end for x in found)
                if word in cues and not inside:
                    return word
            return None

        tokens = list(TOKEN.finditer(text))
        left = [m for m in reversed(tokens) if m.end() <= e.start]
        right = [m for m in tokens if m.start() >= e.end]
        return scan(left, self._before, before) or scan(right, self._after, after)

    def _check_negation(self, text: str, e: Entity, found: list[Entity]) -> None:
        if e.negated:
            if not self._cue_near(text, e, found, before=8, after=8):
                raise RejectedText("negated symptom without a negation")
            return
        cue = self._cue_near(text, e, found, before=3, after=1)
        if cue is None:
            later = self._cue_near(text, e, found, before=0, after=3)
            cue = later if later in self._absence else None
        if cue:
            raise RejectedText("symptom is negated but should not be")

    # -- severity and frequency ---------------------------------------------------------------

    @staticmethod
    def _gap(text: str, a: Entity, b: Entity) -> int:
        """Words between two spans."""
        return len(text[min(a.end, b.end) : max(a.start, b.start)].split())

    def _nearest_to_symptom(self, text: str, hits: list[Entity], found: list[Entity]) -> Entity:
        """The hit that describes a present symptom; the others are "ektu bolben"."""
        symptoms = [e for e in found if e.label == "SYMPTOM"]
        if not symptoms:
            return hits[0]
        _, denied, best = min(
            ((self._gap(text, h, s), s.negated, h) for h in hits for s in symptoms),
            key=lambda x: x[:2],
        )
        if denied:
            raise RejectedText(f"{best.label} describes a denied symptom")
        return best

    def _add_degrees(
        self, frame: Frame, text: str, found: list[Entity], symptoms: list[Entity]
    ) -> None:
        planned = {"SEVERITY": frame.severity, "FREQUENCY": frame.frequency}
        for label, levels in self._levels.items():
            for m in self._pattern(levels).finditer(text):
                if any(m.start() < e.end and m.end() > e.start for e in found):
                    continue
                hit = Entity(m.start(), m.end(), label)
                gap = min((self._gap(text, hit, e) for e in symptoms if not e.negated), default=99)
                if gap > 1:
                    # "khub dhonnobad", "khub tension": the word is not about a symptom.
                    continue
                if planned[label] != levels[m["surface"].lower()]:
                    raise RejectedText(f"extra {label}")
                found.append(hit)
