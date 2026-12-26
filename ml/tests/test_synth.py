import json
import random
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest
from typer.testing import CliRunner

from arogya_ml.cli import app
from arogya_ml.synth import generate as gen
from arogya_ml.synth.augment import add_noise
from arogya_ml.synth.dedup import Deduper
from arogya_ml.synth.frames import Entity, Frame, Required, Sampler, nfc
from arogya_ml.synth.labels import Labeler, RejectedText
from arogya_ml.synth.llm import Route, parse_reply


@pytest.fixture(scope="module")
def sampler() -> Sampler:
    return Sampler()


@pytest.fixture(scope="module")
def labeler(sampler: Sampler) -> Labeler:
    return Labeler(sampler)


def frame(lang: str, *required: Required, intent: str = "report_symptom") -> Frame:
    return Frame(intent=intent, lang=lang, required=required)


def spans(text: str, entities: list[Entity]) -> list[tuple[str, str, bool]]:
    return [(text[e.start : e.end], e.label, e.negated) for e in entities]


JOR = Required("jor", "SYMPTOM", "SYM_FEVER")
NO_KASHI = Required("kashi", "SYMPTOM", "SYM_COUGH", negated=True)


# --- frame sampling -------------------------------------------------------------------------


@pytest.fixture(scope="module")
def plan(sampler: Sampler) -> list[Frame]:
    return [sampler.frame(b, 1000, s) for b in range(1, 11) for s in range(1000)]


def test_plan_meets_every_balance_target_with_margin(sampler: Sampler, plan: list[Frame]) -> None:
    targets = sampler.config["targets"]
    langs = Counter(f.lang for f in plan)
    intents = Counter(f.intent for f in plan)
    codes = Counter(r.code for f in plan for r in f.required if r.code)
    assert min(langs[lang] for lang in ("bn", "en", "banglish", "mixed")) >= 2100
    assert langs["mixed"] >= targets["mixed_share"] * len(plan)
    assert len(intents) == 14
    assert min(intents.values()) >= targets["min_per_intent"]
    assert set(codes) == set(sampler.symptoms)
    # A rejected slot is retried with the same lead symptom, so a small margin is enough.
    assert min(codes.values()) >= targets["min_per_symptom"] * 1.1
    negated = sum(any(r.negated for r in f.required) for f in plan)
    assert negated >= targets["negation_share"] * len(plan)


def test_frames_are_deterministic_and_attempts_differ(sampler: Sampler) -> None:
    slot = next(s for s in range(200) if sampler.frame(1, 1000, s).intent == "report_symptom")
    first = sampler.frame(1, 1000, slot)
    retry = sampler.frame(1, 1000, slot, attempt=1)
    assert first == sampler.frame(1, 1000, slot)
    assert first.hash != retry.hash
    assert (first.intent, first.lang) == (retry.intent, retry.lang)


def test_life_threatening_symptoms_are_never_calm_reports(
    sampler: Sampler, plan: list[Frame]
) -> None:
    only = set(sampler.config["emergency_only"])
    for f in plan:
        if f.intent != "emergency":
            assert not [r for r in f.required if r.code in only and not r.negated]


def test_frames_do_not_mix_impossible_patients(sampler: Sampler, plan: list[Frame]) -> None:
    groups = sampler.config["patient_groups"]
    for f in plan:
        codes = {r.code for r in f.required}
        assert sum(bool(codes & set(members)) for members in groups.values()) <= 1


def test_wording_never_carries_two_degrees(sampler: Sampler, plan: list[Frame]) -> None:
    for kind in ("severity", "frequency"):
        words = [w for lang in sampler.config[kind].values() for ws in lang.values() for w in ws]
        for f in plan:
            if getattr(f, kind):
                symptoms = " | ".join(r.surface.lower() for r in f.required if r.label == "SYMPTOM")
                assert not [w for w in words if f" {w} " in f" {symptoms} "], symptoms


def test_emergency_symptoms_belong_together(sampler: Sampler, plan: list[Frame]) -> None:
    for f in plan:
        if f.intent == "emergency":
            lead, *others = [r.code for r in f.required if r.code]
            topics = set(sampler.symptoms[lead]["topics"])
            for code in others:
                assert topics & set(sampler.symptoms[code]["topics"]), (lead, code)


def test_short_illnesses_do_not_last_for_months(sampler: Sampler, plan: list[Frame]) -> None:
    acute = set(sampler.config["acute_topics"])
    for f in plan:
        present = [r.code for r in f.required if r.code and not r.negated]
        if f.intent != "answer_value" and (f.duration_days or 0) > 28:
            assert not [c for c in present if acute & set(sampler.symptoms[c]["topics"])]


def test_emergencies_happen_now_not_often(plan: list[Frame]) -> None:
    assert not [f for f in plan if f.intent == "emergency" and f.frequency]


def test_asked_length_has_room_for_the_required_words(plan: list[Frame]) -> None:
    for f in plan:
        if f.intent in ("report_symptom", "emergency"):
            most = int(f.length.split()[2])
            assert most > sum(len(r.surface.split()) for r in f.required)


def test_negated_surfaces_have_no_negation_of_their_own(
    labeler: Labeler, plan: list[Frame]
) -> None:
    for f in plan:
        for r in f.required:
            if r.negated:
                assert not labeler.has_cue(r.surface), r.surface


# --- span verification ----------------------------------------------------------------------


def test_accepts_and_labels_required_surfaces(labeler: Labeler) -> None:
    text = "Amar 3 din dhore jor, kintu kashi nai"
    f = frame("banglish", JOR, NO_KASHI, Required("3 din", "DURATION"))
    assert spans(text, labeler.label(f, text)) == [
        ("3 din", "DURATION", False),
        ("jor", "SYMPTOM", False),
        ("kashi", "SYMPTOM", True),
    ]


def test_span_covers_the_inflected_word(labeler: Labeler) -> None:
    text = "amar jorer jonno ki korbo"
    assert spans(text, labeler.label(frame("banglish", JOR), text)) == [("jorer", "SYMPTOM", False)]


def test_bangla_vowel_signs_are_part_of_the_word(labeler: Labeler) -> None:
    f = frame("bn", Required("কাশি", "SYMPTOM", "SYM_COUGH"))
    text = "আমার কাশি হচ্ছে"
    assert ("কাশি", "SYMPTOM", False) in spans(text, labeler.label(f, text))
    with pytest.raises(RejectedText, match="missing"):
        labeler.label(frame("bn", Required("কাশ", "SYMPTOM", "SYM_COUGH")), text)


def test_accepts_both_unicode_spellings_of_bangla_letters(labeler: Labeler) -> None:
    composed, decomposed = "\u09aa\u09be\u09df\u09c7", "\u09aa\u09be\u09af\u09bc\u09c7"
    f = frame("bn", Required(nfc(composed), "BODY_PART"))
    assert labeler.label(f, labeler.clean(f"আমার {decomposed} সমস্যা"))


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("amar shorir kharap", "missing"),
        ("amar jorina apa ashche", "missing"),
        ("amar jor nai", "negat"),
        ("amar 5 din dhore jor", "extra DURATION"),
        ("amar meyer boyosh 7 bochor, tar jor", "extra"),
        ("amar jor, matha betha nai", "extra SYMPTOM"),
        ("I have jor since yesterday morning", "language"),
        ("আমার jor hocche", "language"),
        ("amar jor, call den 01712345678", "phone"),
    ],
)
def test_rejects_text_that_breaks_the_frame(labeler: Labeler, text: str, reason: str) -> None:
    with pytest.raises(RejectedText, match=reason):
        labeler.label(frame("banglish", JOR), text)


def test_rejects_negated_symptom_without_a_negation(labeler: Labeler) -> None:
    with pytest.raises(RejectedText, match="negat"):
        labeler.label(frame("banglish", JOR, NO_KASHI), "amar jor ar kashi hocche")


def test_english_negation_comes_before_the_symptom(labeler: Labeler) -> None:
    f = frame(
        "en",
        Required("headache", "SYMPTOM", "SYM_HEADACHE"),
        Required("fever", "SYMPTOM", "SYM_FEVER", negated=True),
    )
    assert labeler.label(f, "I have a headache but no fever")
    with pytest.raises(RejectedText, match="negat"):
        labeler.label(f, "I have a fever but no headache")


def test_known_extra_symptom_is_labelled_not_left_blank(labeler: Labeler) -> None:
    text = "amar jor ar matha betha hocche"
    assert ("matha betha", "SYMPTOM", False) in spans(
        text, labeler.label(frame("banglish", JOR), text)
    )


@pytest.mark.parametrize("intent", ["out_of_scope", "smalltalk", "greeting", "thanks", "goodbye"])
def test_non_health_messages_may_not_mention_a_symptom(labeler: Labeler, intent: str) -> None:
    assert labeler.label(frame("banglish", intent=intent), "ajke ki brishti hobe bhai") == []
    with pytest.raises(RejectedText, match="not about health"):
        labeler.label(frame("banglish", intent=intent), "ajke brishti hobe, amar jor hocche")


def test_english_words_take_only_english_endings(labeler: Labeler) -> None:
    f = frame("en", intent="ask_health_info")
    assert labeler.label(f, "how many days does food poisoning stay") == []
    text = "is it bad for girls"
    assert spans(text, labeler.label(f, text)) == [("girls", "SEX", False)]


def test_severity_word_is_labelled_only_where_it_describes_the_symptom(labeler: Labeler) -> None:
    f = frame("banglish", JOR, Required("ektu", "SEVERITY"))
    f = replace(f, severity="mild")
    text = "amar ektu jor hocche, ki korbo ektu bolben"
    assert spans(text, labeler.label(f, text)) == [
        ("ektu", "SEVERITY", False),
        ("jor", "SYMPTOM", False),
    ]
    f = replace(f, required=(*f.required, NO_KASHI))
    with pytest.raises(RejectedText, match="SEVERITY"):
        labeler.label(f, "amar jor hocche ekhon, kintu ektu kashi nai")


def test_age_span_includes_the_unit_when_the_text_adds_one(labeler: Labeler) -> None:
    f = frame("banglish", Required("45", "AGE"), intent="answer_value")
    text = "amar boyosh 45 bochor"
    assert spans(text, labeler.label(f, text)) == [("45 bochor", "AGE", False)]


def test_rejects_other_scripts(labeler: Labeler) -> None:
    with pytest.raises(RejectedText, match="script"):
        labeler.label(frame("mixed", JOR), "আমার অনেক দিন jor बहुत")


def test_rejects_a_symptom_word_that_would_stay_unlabelled(labeler: Labeler) -> None:
    with pytest.raises(RejectedText, match="unlabelled"):
        labeler.label(frame("banglish", JOR), "amar jor ar hatar shomoy shorir jala kore")


# --- noise ----------------------------------------------------------------------------------


def test_noise_is_deterministic_and_keeps_spans_on_their_words() -> None:
    text = "amar onek din dhore matha betha korche, kintu jor nai"
    start = text.index("matha")
    ents = [Entity(start, start + 11, "SYMPTOM", "SYM_HEADACHE"), Entity(46, 49, "SYMPTOM")]
    changed = 0
    for seed in range(300):
        out = add_noise(text, ents, random.Random(seed), "banglish", rate=1.0)
        assert out == add_noise(text, ents, random.Random(seed), "banglish", rate=1.0)
        noisy, moved, ops = out
        changed += noisy != text
        words = [noisy[e.start : e.end] for e in moved]
        assert words[0][0].lower() == "m" and words[0] == words[0].strip()
        assert words[1].lower() == "jor"  # short words are never misspelled
        assert noisy.lower().endswith("nai")  # nor is the negation
        assert bool(ops) == (noisy != text)
    assert changed > 250


def test_noise_never_splits_a_bangla_letter_from_its_vowel_sign() -> None:
    text = "আমার অনেক মাথাব্যথা করতেছে"
    for seed in range(200):
        noisy, _, _ = add_noise(text, [], random.Random(seed), "bn", rate=1.0)
        for word in noisy.split():
            assert not "\u09be" <= word[0] <= "\u09cd"


def test_noise_never_changes_the_value_of_a_number() -> None:
    text = "amar 12 din dhore onek khashi hocche"
    ents = [Entity(5, 11, "DURATION")]
    for seed in range(200):
        noisy, moved, _ = add_noise(text, ents, random.Random(seed), "banglish", rate=1.0)
        span = noisy[moved[0].start : moved[0].end].translate(str.maketrans("০১২", "012"))
        assert span.replace(" ", "").lower() == "12din"


def test_bangla_typos_are_spelling_confusions_not_shuffled_letters() -> None:

    def same(text: str) -> str:
        for a, b in ("ীি", "ূু", "ষশ", "সশ", "ণন", "যজ", (nfc("ড়"), "র")):
            text = nfc(text).replace(a, b)
        return text

    seen = set()
    for seed in range(300):
        noisy, _, ops = add_noise("আমার শরীরে চুলকানি", [], random.Random(seed), "bn", rate=1.0)
        if ops == ["typo"]:
            seen.add(noisy)
            assert same(noisy) == same("আমার শরীরে চুলকানি")
            assert nfc("ড়") not in noisy  # people write র for ড়, not the other way round
    assert len(seen) >= 3


def test_symptom_words_are_not_stretched_and_capitals_look_typed_on_a_phone() -> None:
    text = "having very bad headache since morning"
    for seed in range(400):
        noisy, moved, ops = add_noise(
            text, [Entity(16, 24, "SYMPTOM")], random.Random(seed), "en", rate=1.0
        )
        if ops == ["elongation"]:
            assert any(x in noisy for x in ("veryy", "badd"))
            assert noisy[moved[0].start : moved[0].end] == "headache"
        if ops == ["case"]:
            assert noisy in (text.upper(), text.capitalize())


# --- dedup ----------------------------------------------------------------------------------


def test_dedup_drops_same_text_and_near_copies() -> None:
    d = Deduper()
    assert d.add("Amar 3 din dhore onek jor ar matha betha hocche, ki korbo ekhon bujhtesi na")
    assert not d.add("amar 3 din dhore onek jor ar matha betha hocche ki korbo ekhon bujhtesi na!!")
    assert not d.add("Amar 3 din dhore onek jor ar matha betha hocche, ki korbo ekhon bujhtesi naa")
    assert d.add("amar kashi hocche")
    assert d.add("ha")
    assert not d.add("Ha.")


# --- LLM plumbing ---------------------------------------------------------------------------


def test_route_splits_on_first_colon_and_uses_first_answer_route() -> None:
    env = {"LLM_ANSWER_ROUTES": "openrouter:a/b:free,gemini:x", "LLM_OPENROUTER_API_KEY": "k"}
    route = Route.from_env(env)
    assert (route.provider, route.model, route.api_key) == ("openrouter", "a/b:free", "k")
    assert Route.from_env({**env, "SYNTH_ROUTE": "ollama:qwen"}).model == "qwen"
    with pytest.raises(ValueError, match="LLM_GEMINI_API_KEY"):
        Route.from_env({"SYNTH_ROUTE": "gemini:x"})
    assert "k" not in repr(route).split("api_key")[-1]


def test_parse_reply_survives_one_broken_line() -> None:
    raw = '```json\n{"i": 0, "text": "ek"}\n{"i": 1, "text": "bro\n{"i": 2, "text": "tin"},\n```'
    assert parse_reply(raw) == {0: "ek", 2: "tin"}


# --- batches --------------------------------------------------------------------------------


def write_literally(frames: list[Frame]) -> dict[int, str]:
    """Stands in for the LLM: a stiff but valid Banglish or English sentence per frame."""
    out = {}
    for i, f in enumerate(frames):
        has = [r.surface for r in f.required if not r.negated]
        lacks = [r.surface for r in f.required if r.negated]
        if f.lang == "en":
            out[i] = " and ".join(["I have", *has]) + "".join(f". There is no {s}" for s in lacks)
        else:
            out[i] = " ar ".join(["amar", *has]) + "".join(f". kintu {s} nai" for s in lacks)
        out[i] += f". {f.hash[:9]}"
    return out


def test_batch_rows_are_valid_and_a_rerun_resumes(sampler: Sampler, tmp_path: Path) -> None:
    calls: list[int] = []

    def writer(frames: list[Frame]) -> dict[int, str]:
        calls.append(len(frames))
        if len(calls) == 3:
            raise RuntimeError("quota")
        return write_literally(frames)

    info = {"provider": "fake", "model": "fake", "prompt_version": "t"}
    with pytest.raises(RuntimeError):
        gen.generate_batch(sampler, writer, 1, 60, tmp_path, info)
    saved = gen.load_rows(tmp_path)
    assert saved
    with (tmp_path / "batch_01.jsonl").open("a", encoding="utf-8") as fh:
        fh.write('{"id": "half a li')  # a crash in the middle of a write

    gen.generate_batch(sampler, writer, 1, 60, tmp_path, info)
    rows = gen.load_rows(tmp_path)
    assert rows[: len(saved)] == saved
    assert len({r["id"] for r in rows}) == len(rows) == len({r["frame_hash"] for r in rows})
    for row in rows:
        assert row["source"] == "synthetic" and row["generator"]["provider"] == "fake"
        for e in row["entities"]:
            assert row["text"][e["start"] : e["end"]].strip()

    before = len(calls)
    complete = {int(r["id"].split("-")[-1]) for r in rows}
    gen.generate_batch(sampler, writer, 1, 60, tmp_path, info)
    assert sum(calls[before:]) <= (60 - len(complete)) * gen.MAX_ATTEMPTS


def test_resume_goes_by_row_id_not_by_plan(sampler: Sampler, tmp_path: Path) -> None:
    """A changed config must not duplicate saved rows, nor an equal earlier plan skip a slot."""
    info = {"provider": "fake", "model": "fake", "prompt_version": "t"}
    gen.generate_batch(sampler, write_literally, 1, 40, tmp_path, info)
    path = tmp_path / "batch_01.jsonl"
    rows = gen.read_batch(path)
    for r in rows:
        r["frame_hash"] = "plan of an older config"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows[1:]), encoding="utf-8")
    other = [r | {"id": "syn-02-0000", "frame_hash": sampler.frame(1, 40, 0, 0).hash} for r in rows]
    (tmp_path / "batch_02.jsonl").write_text(json.dumps(other[0]) + "\n", encoding="utf-8")

    asked: list[int] = []

    def writer(frames: list[Frame]) -> dict[int, str]:
        asked.append(len(frames))
        return write_literally(frames)

    gen.generate_batch(sampler, writer, 1, 40, tmp_path, info)
    ids = [r["id"] for r in gen.read_batch(path)]
    assert asked and max(asked) <= 40 - len(rows) + 1
    assert len(ids) == len(set(ids))


def test_blocked_request_is_split_so_one_frame_cannot_sink_the_rest(sampler: Sampler) -> None:
    frames = [sampler.frame(1, 1000, s) for s in range(8)]
    bad = frames[5]
    texts = gen.write_all(lambda fs: {} if bad in fs else write_literally(fs), frames)
    assert set(texts) == set(range(8)) - {5}


def test_review_sample_covers_every_language_and_intent(tmp_path: Path) -> None:
    rows = [
        {
            "id": f"r{n}-{lang}-{intent}",
            "text": "jor",
            "lang": lang,
            "intent": intent,
            "entities": [{"start": 0, "end": 3, "label": "SYMPTOM", "code": "SYM_FEVER"}],
        }
        for n in range(20)
        for lang in ("bn", "en")
        for intent in ("thanks", "report_symptom")
    ]
    sample = gen.review_sample(rows, pct=5, seed=1)
    assert Counter((r["lang"], r["intent"]) for r in sample) == {
        (lang, intent): 1 for lang in ("bn", "en") for intent in ("thanks", "report_symptom")
    }
    out = tmp_path / "review.csv"
    gen.write_review(sample, out)
    text = out.read_text(encoding="utf-8-sig")
    assert text.startswith("id,") and "jor = SYMPTOM SYM_FEVER" in text


def test_stats_command_fails_until_targets_are_met(sampler: Sampler, tmp_path: Path) -> None:
    f = replace(frame("banglish", JOR))
    row = {"id": "a", "text": "jor", "lang": f.lang, "intent": f.intent, "entities": []}
    (tmp_path / "batch_01.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    result = CliRunner().invoke(app, ["synth", "stats", "--data-dir", str(tmp_path)])
    assert result.exit_code == 1
    assert "banglish" in result.output and "short" in result.output


# --- wording the ontology does not know (found in the review of batches 1-10) -----------------


@pytest.mark.parametrize(
    ("lang", "text", "span", "code"),
    [
        ("banglish", "amar jor, rate ghumate parchi na", "ghumate parchi na", "SYM_INSOMNIA"),
        ("banglish", "amar jor hocche ghum hoitese na", "ghum hoitese na", "SYM_INSOMNIA"),
        ("mixed", "amar jor ar ক্লান্ত লাগছে ekhon", "ক্লান্ত লাগছে", "SYM_FATIGUE"),
        ("mixed", "amar jor ar বুকটা ধড়ফড় করে", "বুকটা ধড়ফড় করে", "SYM_PALPITATIONS"),
        ("banglish", "amar jor, mathata ektu ghuray", "mathata ektu ghuray", "SYM_DIZZINESS"),
        ("mixed", "amar jor ar শরীর weak lagtese", "weak lagtese", "SYM_WEAKNESS"),
        ("mixed", "amar jor, রাতে ঘূমাতে পারি না", "ঘূমাতে পারি না", "SYM_INSOMNIA"),
        ("mixed", "amar jor, রাতে ঘুমাতে খুব কষ্ট হয়", "ঘুমাতে খুব কষ্ট হয়", "SYM_INSOMNIA"),
        ("banglish", "amar jor, ghum nosto hocche", "ghum nosto hocche", "SYM_INSOMNIA"),
        ("mixed", "amar jor, রাতে sleep হয় না", "sleep হয় না", "SYM_INSOMNIA"),
        ("banglish", "amar jor, ghum korte parteci na", "ghum korte parteci na", "SYM_INSOMNIA"),
        ("mixed", "amar jor, এটা disturbs my sleep", "disturbs my sleep", "SYM_INSOMNIA"),
        ("banglish", "amar jor ar tension e asi", "tension e asi", "SYM_ANXIETY"),
        ("mixed", "amar jor নিয়ে আমি tense", "tense", "SYM_ANXIETY"),
        ("banglish", "amar jor, shwas nite kosto hocche", "shwas nite kosto", "SYM_BREATHLESSNESS"),
        (
            "banglish",
            "amar jor ar kotha bolte parchi na",
            "kotha bolte parchi na",
            "SYM_SLURRED_SPEECH",
        ),
        ("mixed", "amar jor ar মাথা ঝিমঝিম করে", "মাথা ঝিমঝিম করে", "SYM_DIZZINESS"),
    ],
)
def test_wording_missing_from_the_ontology_is_labelled(
    labeler: Labeler, lang: str, text: str, span: str, code: str
) -> None:
    found = labeler.label(frame(lang, JOR), text)
    assert (span, code) in [(text[e.start : e.end], e.code) for e in found]


@pytest.mark.parametrize(
    ("lang", "intent", "text", "code"),
    [
        ("mixed", "answer_yes", "ha amar চুল পড়ে", "SYM_ALOPECIA"),
        ("banglish", "answer_yes", "haan, rag o birokti beshi ashe", "SYM_IRRITABILITY"),
        ("bn", "answer_yes", "হ্যাঁ ভাই, রাগ উঠে", "SYM_IRRITABILITY"),
        ("bn", "answer_yes", "হাঁ, জোর কমে গেছে", "SYM_PARTIAL_PARESIS"),
        ("en", "answer_yes", "yes weight dropped", "SYM_SUDDEN_WEIGHT_LOSS"),
        ("banglish", "nutrition_help", "amar meye kichu khay na ki dibo", "SYM_LOSS_OF_APPETITE"),
        ("en", "nutrition_help", "diet plan for high blood pressure", "SYM_HIGH_BLOOD_PRESSURE"),
        ("en", "ask_health_info", "is heat exhaustion contagious", "SYM_OVERHEATED"),
        ("en", "answer_yes", "yes hair fall", "SYM_ALOPECIA"),
        ("en", "answer_yes", "yes blurry vision", "SYM_VISUAL_BLURRING"),
        ("en", "answer_yes", "yes i am feeling very hungry", "SYM_POLYPHAGIA"),
        ("banglish", "answer_yes", "haan, tan tan lage", "SYM_MUSCLE_STIFFNESS"),
        ("banglish", "answer_yes", "ha amar ojon kome gese", "SYM_SUDDEN_WEIGHT_LOSS"),
        ("bn", "answer_yes", "হ্যাঁ, ওজন অনেক কমে গেছে", "SYM_SUDDEN_WEIGHT_LOSS"),
        (
            "banglish",
            "answer_yes",
            "ha, kata gha shukate toh beshi shomoy lage",
            "SYM_DELAYED_HEALING",
        ),
        ("bn", "ask_health_info", "গলা ব্যথা থেকে বাঁচার উপায় কি", "SYM_SORE_THROAT"),
        ("en", "ask_health_info", "why do joint and muscle pain happen", "SYM_JOINT_PAIN"),
        ("mixed", "ask_health_info", "eta niye amar টেনশন হচ্ছে bhai", "SYM_ANXIETY"),
        ("bn", "ask_health_info", "হাই ব্লাড প্রেশার কি ভালো হয়", "SYM_HIGH_BLOOD_PRESSURE"),
        ("bn", "ask_health_info", "এসিডিটি হলে কি খাবো", "SYM_HEARTBURN"),
        ("en", "nutrition_help", "my baby is not eating, what to give", "SYM_LOSS_OF_APPETITE"),
    ],
)
def test_other_intents_label_that_wording_too(
    labeler: Labeler, lang: str, intent: str, text: str, code: str
) -> None:
    assert code in [e.code for e in labeler.label(frame(lang, intent=intent), text)]


@pytest.mark.parametrize(
    ("lang", "intent", "text"),
    [
        ("en", "answer_no", "no my weight did not drop"),
        ("banglish", "answer_no", "na amar gha shukate beshi somoy lage na"),
        ("banglish", "greeting", "salam vai, ajke khub klanto lagche"),
        ("bn", "greeting", "সালাম, আমার খুব মন খারাপ লাগতেছে"),
        ("banglish", "report_symptom", "sokal theke amar jor"),
        ("banglish", "report_symptom", "kisu din dhore amar jor"),
        ("mixed", "report_symptom", "amar jor, eta শুরু since morning"),
        ("mixed", "ask_health_info", "back and neck pain কমানোর উপায় কি"),
        ("mixed", "cost_help", "test er price niye confused হয়ে আছি"),
    ],
)
def test_ambiguous_wording_is_rejected_not_guessed(
    labeler: Labeler, lang: str, intent: str, text: str
) -> None:
    required = (JOR,) if intent == "report_symptom" else ()
    with pytest.raises(RejectedText):
        labeler.label(frame(lang, *required, intent=intent), text)


def test_saying_goodbye_is_not_a_speech_problem(labeler: Labeler) -> None:
    text = "ajke ar kotha bolte parbo na, allah hafez"
    assert labeler.label(frame("banglish", intent="goodbye"), text) == []


@pytest.mark.parametrize(
    ("lang", "text", "part"),
    [
        ("mixed", "amar jor, পায়ে ফোসকা", "পায়ে"),
        ("banglish", "amar jor ar paye foska", "paye"),
        ("banglish", "amar jor ar hat e foska", "hat e"),
    ],
)
def test_short_body_part_with_an_ending_is_labelled(
    labeler: Labeler, lang: str, text: str, part: str
) -> None:
    assert (part, "BODY_PART", False) in spans(text, labeler.label(frame(lang, JOR), text))


def test_english_sleep_wording_is_labelled(labeler: Labeler) -> None:
    f = frame("en", Required("fever", "SYMPTOM", "SYM_FEVER"))
    text = "i have fever and cannot sleep properly"
    assert spans(text, labeler.label(f, text))[1] == ("cannot sleep", "SYMPTOM", False)


def test_asking_the_bot_about_sleep_is_not_a_symptom(labeler: Labeler) -> None:
    f = frame("banglish", intent="smalltalk")
    assert labeler.label(f, "apni ki kokhono ghumaben na") == []


def test_sex_of_the_doctor_is_not_the_sex_of_the_patient(labeler: Labeler) -> None:
    f = frame("en", intent="book_doctor")
    assert labeler.label(f, "i want a female doctor for my uncle") == []


def test_health_question_about_an_unlabelled_pain_is_rejected(labeler: Labeler) -> None:
    f = frame("banglish", intent="ask_health_info")
    with pytest.raises(RejectedText, match="unlabelled"):
        labeler.label(f, "pith niye boshle betha hole ki korbo")
    assert labeler.label(frame("en", intent="cost_help"), "blood sugar test price please") == []


def test_weak_body_is_labelled(labeler: Labeler) -> None:
    f = frame("banglish", intent="nutrition_help")
    found = labeler.label(f, "amar shorir khub durbol ki khabo")
    assert [e.code for e in found] == ["SYM_WEAKNESS"]


# -- emergency labels follow the red-flag rules ------------------------------------------------


def symptoms(*codes: str, denied: tuple[str, ...] = ()) -> list[gen.Row]:
    return [{"label": "SYMPTOM", "code": c, "negated": c in denied} for c in (*codes, *denied)]


@pytest.mark.parametrize(
    ("entities", "severity", "intent"),
    [
        (symptoms("SYM_FACE_DROOP"), None, "emergency"),
        (symptoms("SYM_CHEST_PAIN", "SYM_COLD_SWEAT"), None, "emergency"),
        (symptoms("SYM_CHEST_PAIN"), None, "report_symptom"),
        (symptoms("SYM_CHEST_PAIN"), "severe", "emergency"),
        # Which of the two is severe is not known.
        (symptoms("SYM_CHEST_PAIN", "SYM_ITCHING"), "severe", "report_symptom"),
        (symptoms("SYM_FEVER", denied=("SYM_FACE_DROOP",)), None, "report_symptom"),
    ],
)
def test_a_red_flag_makes_a_symptom_report_an_emergency(
    entities: list[gen.Row], severity: str | None, intent: str
) -> None:
    row = {"intent": "report_symptom", "entities": entities, "severity": severity}
    assert gen.triage_intent(row) == intent
    assert gen.triage_intent(row | {"intent": "answer_yes"}) == "answer_yes"
    assert gen.triage_intent(row | {"intent": "emergency"}) == "emergency"


def test_no_committed_symptom_report_is_a_red_flag() -> None:
    rows = gen.load_rows(Path(__file__).parents[1] / "data" / "synthetic")
    assert [r["id"] for r in rows if gen.triage_intent(r) != r["intent"]] == []
