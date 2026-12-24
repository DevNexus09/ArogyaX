"""Decides WHAT each synthetic message says (intent, language, exact words) before any LLM call."""

import hashlib
import json
import random
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

import yaml

from arogya_ml.content.cli import DEFAULT_CONTENT

CONFIG_PATH = Path(__file__).with_name("config.yaml")
LANGS = ("bn", "en", "banglish", "mixed")
BANGLA_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


@dataclass(frozen=True)
class Required:
    """Words that must appear in the text exactly as written here."""

    surface: str
    label: str
    code: str | None = None
    negated: bool = False


@dataclass(frozen=True)
class Entity:
    start: int
    end: int
    label: str
    code: str | None = None
    negated: bool = False


@dataclass(frozen=True)
class Frame:
    intent: str
    lang: str
    required: tuple[Required, ...] = ()
    duration_days: float | None = None
    severity: str | None = None
    frequency: str | None = None
    reply_to: str | None = None  # template id of the question this message answers
    question: str | None = None
    speaker: str = ""
    style: str = ""
    length: str = ""
    situation: str = ""

    @property
    def hash(self) -> str:
        blob = json.dumps(asdict(self), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(blob.encode()).hexdigest()[:16]


def _overlap(a: str, b: str) -> bool:
    return a.lower() in b.lower() or b.lower() in a.lower()


def _pick(rng: random.Random, weights: dict[Any, float]) -> Any:
    return rng.choices(list(weights), list(weights.values()))[0]


class Sampler:
    def __init__(self, content: Path = DEFAULT_CONTENT, config: Path = CONFIG_PATH) -> None:
        # NFC everywhere: Bangla য়/ড় have two encodings, and spans are matched by exact characters.
        self.config: dict[str, Any] = yaml.safe_load(nfc(config.read_text(encoding="utf-8")))

        def items(name: str) -> list[dict[str, Any]]:
            data = json.loads(nfc((content / name).read_text(encoding="utf-8")))
            return list(data["items"])

        self.symptoms: dict[str, dict[str, Any]] = {
            s["code"]: s for s in items("ontology/symptoms.json")
        }
        self.questions = {
            t["id"]: t["text"]
            for name in ("screening", "conversation")
            for t in items(f"templates/{name}.json")
        }
        self.code_by_feature = {
            s["uci_feature"]: code for code, s in self.symptoms.items() if s["uci_feature"]
        }
        topics = yaml.safe_load((content / "guidance/_topics.yaml").read_text(encoding="utf-8"))
        self.topics = [t["title_en"] for t in topics]
        notes = nfc((content / "ontology/_field_notes.md").read_text(encoding="utf-8"))
        # Style examples for the prompt: lines like "- kal rat theke [gaye jor jor lagtese]".
        self.examples = [
            re.sub(r"\s+", " ", re.sub(r"[\[\]]", "", line[2:])).strip()
            for line in notes.splitlines()
            if re.match(r"- .*\[.+\]", line)
        ]

    # -- plan ---------------------------------------------------------------------------------

    @cached_property
    def _lead_codes(self) -> dict[str, list[str]]:
        cfg = self.config
        urgent = cfg["emergency_only"] + cfg["emergency_too"]
        calm = [c for c in self.symptoms if c not in set(cfg["emergency_only"])]
        random.Random(cfg["seed"]).shuffle(calm)  # noqa: S311
        return {"report_symptom": calm, "emergency": urgent}

    def _stratum(self, batch: int, size: int, slot: int) -> tuple[str, str, int]:
        """(intent, language, running number of this intent), spread evenly over the batch."""
        intents, langs = self.config["intent_shares"], self.config["language_shares"]
        offset = random.Random(f"{self.config['seed']}:{batch}").random()  # noqa: S311
        point = (slot + offset) / size
        for intent, share in intents.items():
            if point < share or intent == list(intents)[-1]:
                break
            point -= share
        number = int(point * size)
        # Golden-ratio steps: neighbouring messages differ in language, shares still come out right.
        shift = random.Random(f"{self.config['seed']}:{batch}:{intent}").random()  # noqa: S311
        u = (number * 0.6180339887 + shift) % 1
        for lang, share in langs.items():
            if u < share or lang == "mixed":
                break
            u -= share
        return intent, lang, round((batch - 1) * size * intents[intent]) + number

    def frame(self, batch: int, size: int, slot: int, attempt: int = 0) -> Frame:
        """Same arguments, same frame. A new attempt keeps intent, language and lead symptom."""
        intent, lang, number = self._stratum(batch, size, slot)
        rng = random.Random(f"{self.config['seed']}:{batch}:{slot}:{attempt}")  # noqa: S311
        if intent in self._lead_codes:
            return self._symptom_frame(rng, intent, lang, number)
        if intent.startswith("answer_"):
            return self._answer_frame(rng, intent, lang)
        lists: list[list[str]] = list(self.config["situations"][intent])
        if intent == "ask_health_info":
            lists = [[f"topic: {t}" for t in self.topics], *lists]
        return Frame(
            intent=intent,
            lang=lang,
            situation="; ".join(rng.choice(options) for options in lists),
            **self._voice(rng, "any"),
        )

    def _voice(self, rng: random.Random, group: str, words: int = 0) -> dict[str, Any]:
        """How it sounds. `words` = words it must contain, so the length has to be above that."""
        cfg = self.config
        lengths = [x for x in cfg["lengths"] if int(x.split()[2]) > words] or cfg["lengths"][-1:]
        return {
            "speaker": rng.choice(cfg["speakers"][group]),
            "style": rng.choice(cfg["styles"]),
            "length": rng.choice(lengths),
        }

    # -- wording ------------------------------------------------------------------------------

    def _word_lang(self, rng: random.Random, lang: str) -> str:
        """Mixed text takes each word from a random language."""
        return rng.choice(["en", "en", "bn", "bn", "banglish"]) if lang == "mixed" else lang

    def symptom_surfaces(self, code: str, lang: str) -> list[str]:
        """Ontology wording. The plain label counts double: it is what people say most."""
        s = self.symptoms[code]
        surfaces = list(s[f"{lang}_variants"])
        label = s.get(f"label_{lang}", "")
        if label and len(label.split()) <= 4 and not re.search(r"[/(]| or | বা ", label):
            label = label if lang == "bn" else label[0].lower() + label[1:]
            surfaces += [label, label]
        return surfaces

    def _symptom(
        self, rng: random.Random, code: str, lang: str, negated: bool, taken: Sequence[Required]
    ) -> Required | None:
        surfaces = self.symptom_surfaces(code, self._word_lang(rng, lang))
        if negated:
            # "mukhe ruchi nai" already denies something, and long phrases cannot be denied cleanly.
            surfaces = [
                s
                for s in surfaces
                if len(s.split()) <= 3 and not re.search(r"\d", s) and not self.has_cue(s)
            ]
        surfaces = [s for s in surfaces if not any(_overlap(s, t.surface) for t in taken)]
        return Required(rng.choice(surfaces), "SYMPTOM", code, negated) if surfaces else None

    @cached_property
    def _cues(self) -> set[str]:
        cues = self.config["negation_cues"]
        return {*cues["before"], *cues["after"]}

    def has_cue(self, text: str) -> bool:
        return any(w.strip(".,?!।").lower() in self._cues for w in text.split())

    def _number(self, rng: random.Random, n: int, lang: str) -> str:
        words = self.config["number_words"][lang]
        if n <= len(words) and rng.random() < 0.35:
            return str(words[n - 1])
        digits = str(n)
        return digits.translate(BANGLA_DIGITS) if lang == "bn" and rng.random() < 0.7 else digits

    def _duration(
        self, rng: random.Random, lang: str, sudden: bool = False, short: bool = False
    ) -> tuple[Required, float | None]:
        word_lang = self._word_lang(rng, lang)
        if not sudden and rng.random() < 0.3:
            phrases = self.config["time_phrases"][word_lang]
            if short:
                phrases = {p: d for p, d in phrases.items() if (d or 0) <= 28}
            phrase = rng.choice(list(phrases))
            return Required(phrase, "DURATION"), phrases[phrase]
        weights = self.config["unit_weights"]
        if short:
            weights = {u: w for u, w in weights.items() if u not in ("month", "year")}
        unit = "hour" if sudden else _pick(rng, weights)
        spec = self.config["units"][unit]
        n = rng.randint(1, spec["max"])
        name = rng.choice(spec[word_lang])
        if word_lang == "en" and n == 1:
            number, name = ("one" if unit == "hour" else rng.choice(["1", "one"])), name[:-1]
        else:
            number = self._number(rng, n, word_lang)
        return Required(f"{number} {name}", "DURATION"), round(n * spec["days"], 2)

    def _age(self, rng: random.Random, lang: str, group: str) -> Required:
        word_lang = self._word_lang(rng, lang)
        unit = "month" if group == "baby" else "year"
        low, high = {"baby": (2, 11), "child": (2, 14), "woman": (18, 45)}.get(group, (18, 80))
        number = str(rng.randint(low, high))
        if word_lang == "bn" and rng.random() < 0.7:
            number = number.translate(BANGLA_DIGITS)
        name = rng.choice(self.config["age_units"][unit][word_lang])
        return Required(f"{number} {name}", "AGE")

    def _degree(self, rng: random.Random, kind: str, lang: str) -> tuple[Required, str]:
        levels = self.config[kind][self._word_lang(rng, lang)]
        level = rng.choice([k for k in levels if k != "rare"] * 3 + list(levels))
        return Required(rng.choice(levels[level]), kind.upper()), level

    def _has_degree(self, kind: str, required: Sequence[Required]) -> bool:
        said = " | ".join(r.surface.lower() for r in required)
        return any(
            f" {word} " in f" {said} "
            for levels in self.config[kind].values()
            for words in levels.values()
            for word in words
        )

    # -- symptom messages ---------------------------------------------------------------------

    def _group(self, code: str) -> str | None:
        groups: dict[str, list[str]] = self.config["patient_groups"]
        return next((g for g, members in groups.items() if code in members), None)

    def _companion(
        self, rng: random.Random, codes: list[str], negated: bool, related_only: bool
    ) -> str | None:
        """Another symptom, usually from the same illness so that the combination makes sense."""
        relatives = codes[:1] if related_only else codes
        topics = {t for c in relatives for t in self.symptoms[c]["topics"]}
        taken_groups = {self._group(c) for c in codes} - {None}
        blocked = set() if negated else set(self.config["emergency_only"])
        pool = [
            c
            for c in self.symptoms
            if c not in codes
            and c not in blocked
            and (not taken_groups or self._group(c) is None or self._group(c) in taken_groups)
        ]
        related = [c for c in pool if topics & set(self.symptoms[c]["topics"])]
        if related_only and not related:
            return None
        if not related or (not related_only and rng.random() < 0.2):
            return rng.choice(pool)
        # Weakness or fever belong to many illnesses; without weights they would crowd out the rest.
        return rng.choices(related, [1 / len(self.symptoms[c]["topics"]) for c in related])[0]

    def _symptom_frame(self, rng: random.Random, intent: str, lang: str, number: int) -> Frame:
        cfg = self.config
        rates = cfg["detail_rates"]
        leads = self._lead_codes[intent]
        lead = leads[number % len(leads)]

        denies = rng.random() < rates["negation"][intent]
        only_denies = denies and intent == "report_symptom" and rng.random() < rates["only_negated"]
        count = _pick(rng, rates["symptoms"])
        if denies and not only_denies:
            count = max(count, 2)
        required: list[Required] = []
        codes = [lead]
        first = self._symptom(rng, lead, lang, only_denies, required)
        if first is None:  # no wording of this symptom can be denied: report it instead
            only_denies = False
            first = self._symptom(rng, lead, lang, False, required)
        if first is None:
            raise ValueError(f"{lead} has no wording for {lang}")
        required.append(first)
        denied = rng.randint(1, count - 1) if denies and count > 1 else 0
        for i in range(1, count):
            negated = only_denies or i >= count - denied
            for _ in range(20):
                code = self._companion(rng, codes, negated, intent == "emergency")
                if code is None:
                    break
                extra = self._symptom(rng, code, lang, negated, required)
                if extra:
                    required.append(extra)
                    codes.append(code)
                    break

        group = next((g for g in map(self._group, codes) if g), None)
        speaker_group = group or _pick(rng, {"any": 6, "adult": 3, "child": 1.5})
        fields: dict[str, Any] = {}

        def add(extra: Required) -> bool:
            if any(_overlap(extra.surface, r.surface) for r in required):
                return False
            required.append(extra)
            return True

        sudden = any(r.code in cfg["sudden"] for r in required if not r.negated)
        present = [r.code for r in required if not r.negated]
        plain = bool(present) and not set(present) & set(cfg["no_degree"])
        moment = intent == "emergency" and lead in cfg["sudden"]  # "drowning for 12 hours"
        if present and not moment and rng.random() < rates["duration"][intent]:
            acute = set(cfg["acute_topics"])
            short = any(acute & set(self.symptoms[c]["topics"]) for c in present if c)
            item, days = self._duration(rng, lang, sudden or intent == "emergency", short)
            if add(item):
                fields["duration_days"] = days
        # A phrase such as "khub khide lage" already says how bad or how often it is.
        if (
            plain
            and not self._has_degree("severity", required)
            and rng.random() < rates["severity"]
        ):
            item, level = self._degree(rng, "severity", lang)
            if add(item):
                fields["severity"] = level
        calm = (
            plain
            and not sudden
            and intent != "emergency"
            and not self._has_degree("frequency", required)
        )
        if calm and rng.random() < rates["frequency"]:
            item, level = self._degree(rng, "frequency", lang)
            if add(item):
                fields["frequency"] = level
        if required[0].code in cfg["body_part_symptoms"] and rng.random() < rates["body_part"]:
            add(Required(rng.choice(cfg["body_parts"][self._word_lang(rng, lang)]), "BODY_PART"))
        if rng.random() < rates["age"]:
            add(self._age(rng, lang, speaker_group))
        if rng.random() < rates["sex"]:
            words = cfg["sex_words"][self._word_lang(rng, lang)]
            # Each list alternates by meaning, not order, so pick by the group's own words.
            male = {"ছেলে", "পুরুষ", "boy", "male", "son", "man", "chele", "purush"}
            if group in ("woman", "man"):
                words = [w for w in words if (w in male) == (group == "man")]
            young = {"ছেলে", "মেয়ে", "boy", "girl", "son", "daughter", "chele", "meye"}
            if speaker_group in ("baby", "child"):
                words = [w for w in words if w in young]
            add(Required(rng.choice(words), "SEX"))

        angles = "emergency_angles" if intent == "emergency" else "symptom_angles"
        return Frame(
            intent=intent,
            lang=lang,
            required=tuple(required),
            situation=rng.choice(cfg[angles]),
            **self._voice(rng, speaker_group, sum(len(r.surface.split()) for r in required)),
            **fields,
        )

    # -- answers to the assistant's own questions ---------------------------------------------

    def _answer_frame(self, rng: random.Random, intent: str, lang: str) -> Frame:
        required: tuple[Required, ...] = ()
        days: float | None = None
        situation = ""
        if intent == "answer_value":
            question = rng.choice(["q_age", "q_age", "q_gender", "ask_patient_age", "ask_more"])
            if question == "ask_more":
                item, days = self._duration(rng, lang)
                situation = "tells only how long, does not name any symptom"
            elif question == "q_gender":
                item = Required(
                    rng.choice(self.config["sex_words"][self._word_lang(rng, lang)]), "SEX"
                )
            else:
                item = self._age(rng, lang, "any" if question == "q_age" else "child")
                if rng.random() < 0.3:
                    item = Required(item.surface.split()[0], "AGE")  # only "45"
            required = (item,)
        else:
            feature = rng.choice(
                [q for q in self.questions if q.startswith("q_") and q not in ("q_age", "q_gender")]
            )
            question = feature
            code = self.code_by_feature.get(feature[2:])
            no = intent == "answer_no"
            situation = "says no" if no else "says yes"
            if code and rng.random() < self.config["detail_rates"]["answer_echo"]:
                echo = self._symptom(rng, code, lang, no, ())
                if echo:
                    required = (echo,)
                    situation += " and repeats the symptom"
        text = self.questions[question]
        voice = self._voice(rng, "any")
        voice["length"] = rng.choice(["1 to 4 words", "2 to 6 words", "5 to 10 words"])
        return Frame(
            intent=intent,
            lang=lang,
            required=required,
            duration_days=days,
            reply_to=question,
            question=text["bn" if lang == "mixed" else lang],
            situation=situation,
            **voice,
        )
