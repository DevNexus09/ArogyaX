"""Asks an OpenAI-compatible model to write one natural sentence per frame."""

import json
import os
import random
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from openai import APIConnectionError, InternalServerError, OpenAI, RateLimitError
from rich.console import Console
from tenacity import RetryCallState, retry, retry_if_exception_type, stop_after_attempt
from tenacity import wait_random_exponential as wait_exponential

from arogya_ml.synth.frames import Frame

PROMPT_VERSION = "synth-v3"
TEMPERATURE = 0.9
ENV_FILE = Path(__file__).parents[4] / ".env"
BASE_URLS = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
    "openrouter": "https://openrouter.ai/api/v1",
    "ollama": "http://localhost:11434/v1",
}

Writer = Callable[[list[Frame]], dict[int, str]]
console = Console(stderr=True)


def load_env(path: Path = ENV_FILE) -> dict[str, str]:
    """The repo's .env, with real environment variables winning over it."""
    values: dict[str, str] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if m := re.match(r"\s*([A-Z][A-Z0-9_]*)=(.*)", line):
                values[m[1]] = m[2].strip().strip("\"'")
    return {**values, **os.environ}


@dataclass(frozen=True)
class Route:
    provider: str
    model: str
    base_url: str
    api_key: str = field(repr=False)

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Route":
        spec = env.get("SYNTH_ROUTE") or env.get("LLM_ANSWER_ROUTES", "").split(",")[0]
        provider, _, model = spec.strip().partition(":")  # model ids may contain colons (":free")
        if provider not in BASE_URLS or not model:
            raise ValueError("SYNTH_ROUTE must be provider:model (gemini, openrouter or ollama)")
        base_url = BASE_URLS[provider]
        if provider == "ollama":
            return cls(
                provider,
                model,
                env.get("LLM_OLLAMA_BASE_URL") or base_url,
                env.get("LLM_OLLAMA_TOKEN") or "ollama",
            )
        name = f"LLM_{provider.upper()}_API_KEY"
        if not env.get(name):
            raise ValueError(f"{name} is empty: set it in .env")
        return cls(provider, model, base_url, env[name])


INTENTS = {
    "report_symptom": "tells about a health problem",
    "emergency": "life-threatening situation, needs urgent help now",
    "ask_health_info": "asks a general question about a health topic, not about being ill now",
    "answer_yes": "answers yes to the question",
    "answer_no": "answers no to the question",
    "answer_value": "answers the question with the given value",
    "book_doctor": "wants to book, change or cancel a doctor's appointment",
    "nutrition_help": "wants help with food or diet",
    "cost_help": "wants to know the price of a test, medicine or hospital",
    "out_of_scope": "asks a health app for something that is not about health",
    "greeting": "greets",
    "thanks": "thanks",
    "goodbye": "says goodbye",
    "smalltalk": "chats with the app, not about health",
}

LANGUAGES = {
    "bn": """Language: everyday spoken Bangla, ONLY in Bangla script (no Latin letters at all).
Use chat Bangla as people in Bangladesh type it, not book language. Vary verb forms between people:
হচ্ছে / হইতেছে / হইতাছে,
করছে / করতেছে, খেতে পারি না / খাইতে পারি না.
Good: "দুই দিন ধরে মাথা ঘুরতেছে, উঠে দাঁড়াইতে পারি না" / "আম্মার হাঁটুতে ব্যথা, সিঁড়ি ভাঙতে কষ্ট হয়"
Bad (too bookish): "আমি অত্যন্ত অসুস্থ বোধ করিতেছি, অনুগ্রহ করে পরামর্শ প্রদান করুন" """,
    "en": """Language: English as Bangladeshi phone users write it: simple words, short, often not
perfect grammar. No Bangla or Banglish words. No American slang.
Good: "having stomach pain after eating, what should i do" / "my son is not eating anything today"
Bad (too polished): "I have been experiencing considerable abdominal discomfort." """,
    "banglish": """Language: Banglish = Bangla typed in Latin letters, ONLY Latin script. Spelling
is not standard, so different people must spell differently: hocche / hochche / hosse / hoitese,
korbo / krbo, ache / ase, bhalo / valo, amar / amr. Common English words (doctor, office, tension,
please) are fine, but the grammar is Bangla.
Good: "amr pet e khub gas hoise, kichu khaite partesi na" / "vai matha ghurtese ki korbo ekhon"
Bad (English, not Banglish): "I have gas in my stomach" """,
    "mixed": """Language: code-mixed. Every message MUST contain BOTH Bangla-script words AND
Latin-script words, at least a quarter of the letters in each script. Switch where a real person
would: English nouns inside a Bangla sentence, or Banglish with some words in Bangla script.
Keep every required phrase in the script it is given in.
Good: "আমার stomach pain হচ্ছে since morning, কি medicine খাব" / "amar মাথা ঘুরতেছে, office e jaite partesi na" """,  # noqa: E501
}

SYSTEM = """You write realistic chat messages that patients in Bangladesh type on their phone to a \
health app. The messages train a language model, so they must sound like many different real \
people, not like one writer. You are the PATIENT, never the assistant.

{language}

You get one JSON object per line. Write exactly ONE message for each. Rules:
1. Copy every "include" phrase into the message letter by letter: same spelling, same script. Do \
not translate, correct or split it. You may add a grammatical ending directly to its last word. \
If a phrase is awkward, build the sentence around it. Use each phrase once.
2. A phrase marked HAS is a problem the patient has now. A phrase marked HAS NOT must be clearly \
denied with a negation word in the SAME clause ({negation}). Never deny a HAS phrase. Put HAS and \
HAS NOT phrases in different clauses.
3. Mention NO other symptom, illness, body part, age, number of days or time span than given. \
Do not add words like "very", "a lot", "often" ({degree}) to a symptom unless given.
4. "speaker", "style", "length" and "situation" describe the message. Express them in \
your own words, different every time; never quote them and never write "patient" for a relative. \
Respect the length.
5. Only messages about a health problem may mention feeling ill or a patient. \
No names, phone numbers, addresses, medicine doses, emojis or quotation marks. No diagnosis.
6. Vary how messages start and end. Do not start most of them with "I", "ami", "amar" or "আমার". \
Not every message is a question, not every message has perfect punctuation.

Answer with one JSON object per line and nothing else: {{"i": <same i>, "text": "<message>"}}"""

NEGATION = {
    "bn": "নাই, নেই, না, হয় না",
    "en": "no, not, don't have, without; the negation comes BEFORE the phrase",
    "banglish": "nai, nei, na, hoy na",
    "mixed": "নাই, nai, na, no",
}
DEGREE = {
    "bn": "খুব, অনেক, একটু, বারবার",
    "en": "severe, mild, sometimes",
    "banglish": "khub, onek, ektu, bar bar",
    "mixed": "khub, অনেক, very, ektu",
}
ROLES = {
    "DURATION": "how long",
    "SEVERITY": "how bad, put it right next to a HAS phrase",
    "FREQUENCY": "how often, put it right next to a HAS phrase",
    "BODY_PART": "where on the body",
    "AGE": "age of the patient",
    "SEX": "who the patient is",
}


def build_prompt(frames: list[Frame], examples: list[str]) -> tuple[str, str]:
    """(system, user) for frames that share one language."""
    lang = frames[0].lang
    system = SYSTEM.format(language=LANGUAGES[lang], negation=NEGATION[lang], degree=DEGREE[lang])
    if examples:
        system += "\n\nTone examples (never copy them):\n" + "\n".join(f"- {e}" for e in examples)
    lines = []
    for i, f in enumerate(frames):
        item: dict[str, object] = {"i": i, "message": INTENTS[f.intent]}
        if f.question:
            item["question_from_app"] = f.question
        if f.required:
            item["include"] = {
                r.surface: ("HAS NOT" if r.negated else "HAS")
                if r.label == "SYMPTOM"
                else ROLES[r.label]
                for r in f.required
            }
        if lang == "mixed":
            given = "".join(r.surface for r in f.required)
            if given:  # name the script that is still missing, or half the messages forget it
                bangla = bool(re.search(r"[\u0980-\u09ff]", given))
                latin = bool(re.search(r"[A-Za-z]", given))
                item["also_use"] = (
                    "both scripts"
                    if bangla == latin
                    else "several words in Latin letters"
                    if bangla
                    else "several words in Bangla script"
                )
            else:
                item["also_use"] = "both scripts"
        if f.intent in ("report_symptom", "emergency"):
            item["speaker"] = f.speaker
        item |= {
            "situation": f.situation,
            "style": f.style,
            "length": f.length,
        }
        lines.append(json.dumps(item, ensure_ascii=False))
    return system, "\n".join(lines)


def parse_reply(raw: str) -> dict[int, str]:
    """One JSON object per line; a broken line loses only that message."""
    out: dict[int, str] = {}
    for line in raw.splitlines():
        try:
            data = json.loads(line.strip().rstrip(","))
            out[int(data["i"])] = str(data["text"])
        except (ValueError, KeyError, TypeError):
            continue
    return out


def _log_retry(state: RetryCallState) -> None:
    error = state.outcome.exception() if state.outcome else None
    wait = state.next_action.sleep if state.next_action else 0
    console.print(f"[yellow]{type(error).__name__}[/yellow], waiting {wait:.0f}s")


def make_writer(route: Route, examples: list[str], rpm: int) -> Writer:
    client = OpenAI(api_key=route.api_key, base_url=route.base_url, max_retries=0, timeout=120)
    rng = random.Random(0)  # noqa: S311
    last = 0.0

    @retry(
        retry=retry_if_exception_type((RateLimitError, APIConnectionError, InternalServerError)),
        wait=wait_exponential(multiplier=4, max=90),
        stop=stop_after_attempt(8),
        before_sleep=_log_retry,
        reraise=True,
    )
    def ask(system: str, user: str) -> str:
        nonlocal last
        time.sleep(max(0.0, last + 60 / rpm - time.monotonic()))
        last = time.monotonic()
        reply = client.chat.completions.create(
            model=route.model,
            temperature=TEMPERATURE,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        )
        # A blocked prompt can come back with no choices at all.
        return (reply.choices[0].message.content or "") if reply.choices else ""

    def write(frames: list[Frame]) -> dict[int, str]:
        lang = frames[0].lang
        bangla = [e for e in examples if not e.isascii()]
        pool = {"bn": bangla, "banglish": [e for e in examples if e.isascii()]}.get(lang, [])
        return parse_reply(ask(*build_prompt(frames, rng.sample(pool, min(4, len(pool))))))

    return write
