"""Runs a batch: frames -> LLM -> checks -> noise -> JSONL. Safe to stop and run again."""

import csv
import json
import random
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import asdict
from pathlib import Path
from typing import Any

from arogya_ml.safety.evaluator import SafetyState, evaluate
from arogya_ml.synth.augment import add_noise
from arogya_ml.synth.dedup import Deduper
from arogya_ml.synth.frames import LANGS, Entity, Frame, Sampler
from arogya_ml.synth.labels import Labeler, RejectedText
from arogya_ml.synth.llm import Writer

Row = dict[str, Any]
MAX_ATTEMPTS = 6
FRAMES_PER_REQUEST = 20
RULES = json.loads(
    (Path(__file__).parents[4] / "content" / "safety" / "rules.json").read_text("utf-8")
)["items"]


def triage_intent(row: Row) -> str:
    """The intent, but a symptom report that fires an emergency red-flag rule is an emergency.
    shortcut: rows have no age in years, so the rules for babies and children do not fire;
    add the number to the rows when the model must learn those."""
    intent: str = row["intent"]
    if intent != "report_symptom":
        return intent
    symptoms = [e for e in row["entities"] if e["label"] == "SYMPTOM"]
    present = {e["code"] for e in symptoms if not e.get("negated")}
    state: SafetyState = {"symptoms": {code: {"present": True} for code in present}}
    if len(present) == 1 and row.get("severity"):  # else it is not known which one is severe
        state["symptoms"][next(iter(present))]["severity"] = row["severity"]
    fired = evaluate(RULES, state)
    return "emergency" if any(t["severity"] == "emergency" for t in fired) else intent


def load_rows(data_dir: Path) -> list[Row]:
    return [row for path in sorted(data_dir.glob("batch_*.jsonl")) for row in read_batch(path)]


def read_batch(path: Path) -> list[Row]:
    """Rows of one file. A half-written last line (crash, power cut) is cut off."""
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    rows = []
    for n, line in enumerate(lines):
        try:
            rows.append(json.loads(line))
        except ValueError:
            if n != len(lines) - 1:
                raise
            path.write_text("".join(lines[:-1]), encoding="utf-8")
    return rows


def write_all(writer: Writer, frames: list[Frame]) -> dict[int, str]:
    """Ask for all frames; if the whole request is refused, halve it to isolate the cause."""
    texts = writer(frames)
    if texts or len(frames) == 1:
        return texts
    half = len(frames) // 2
    rest = write_all(writer, frames[half:])
    return write_all(writer, frames[:half]) | {i + half: t for i, t in rest.items()}


def _entity_dict(e: Entity) -> Row:
    data = asdict(e)
    if e.label != "SYMPTOM":
        del data["code"], data["negated"]
    return data


def _requests(pending: dict[int, Frame], rng: random.Random) -> Iterator[list[int]]:
    """Slots grouped by language, intents shuffled together."""
    for lang in LANGS:
        slots = [s for s, f in pending.items() if f.lang == lang]
        rng.shuffle(slots)
        for i in range(0, len(slots), FRAMES_PER_REQUEST):
            yield slots[i : i + FRAMES_PER_REQUEST]


def generate_batch(
    sampler: Sampler, writer: Writer, batch: int, size: int, data_dir: Path, generator: Row
) -> Counter[str]:
    """Fill the batch file up to `size` rows. Returns how often each rejection reason occurred."""
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / f"batch_{batch:02d}.jsonl"
    read_batch(path)  # repairs the file before anything is appended
    labeler, dedup = Labeler(sampler), Deduper()
    for example in sampler.examples:  # also blocks copies of the prompt's style examples
        dedup.add(example)
    rows = load_rows(data_dir)
    for row in rows:
        dedup.add(row["text"])
    # By id, not by plan: an edited config changes the plans of rows that are already saved.
    saved = {row["id"] for row in rows}
    todo = [s for s in range(size) if f"syn-{batch:02d}-{s:04d}" not in saved]
    rejected: Counter[str] = Counter()
    rate = sampler.config["noise_rate"]
    for attempt in range(MAX_ATTEMPTS):
        pending = {s: sampler.frame(batch, size, s, attempt) for s in todo}
        order = random.Random(f"{batch}:{attempt}")  # noqa: S311
        for slots in _requests(pending, order):
            texts = write_all(writer, [pending[s] for s in slots])
            accepted = []
            for i, slot in enumerate(slots):
                frame = pending[slot]
                text = labeler.clean(texts.get(i, ""))
                try:
                    entities = labeler.label(frame, text)
                except RejectedText as exc:
                    rejected[str(exc)] += 1
                    continue
                rng = random.Random(frame.hash)  # noqa: S311
                noisy, entities, ops = add_noise(text, entities, rng, frame.lang, rate)
                if not dedup.add(noisy):
                    rejected["duplicate"] += 1
                    continue
                todo.remove(slot)
                accepted.append(_row(batch, slot, frame, noisy, entities, ops, generator))
            with path.open("a", encoding="utf-8") as fh:
                fh.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in accepted)
    rejected["gave up"] = len(todo)
    return rejected


def _row(
    batch: int,
    slot: int,
    frame: Frame,
    text: str,
    entities: list[Entity],
    noise: list[str],
    generator: Row,
) -> Row:
    row: Row = {
        "id": f"syn-{batch:02d}-{slot:04d}",
        "text": text,
        "lang": frame.lang,
        "intent": frame.intent,
        "entities": [_entity_dict(e) for e in entities],
    }
    optional = {
        "duration_days": frame.duration_days,
        "severity": frame.severity,
        "frequency": frame.frequency,
        "reply_to": frame.reply_to,
        "noise": noise,
    }
    row |= {k: v for k, v in optional.items() if v}
    row["intent"] = triage_intent(row)
    return row | {"source": "synthetic", "frame_hash": frame.hash, "generator": generator}


# -- review and stats -------------------------------------------------------------------------


def review_sample(rows: list[Row], pct: float, seed: int) -> list[Row]:
    """pct% of every (language, intent) group, at least one row from each."""
    groups: defaultdict[tuple[str, str], list[Row]] = defaultdict(list)
    for row in rows:
        groups[row["lang"], row["intent"]].append(row)
    rng = random.Random(seed)  # noqa: S311
    return [
        row
        for key in sorted(groups)
        for row in rng.sample(groups[key], max(1, round(len(groups[key]) * pct / 100)))
    ]


def write_review(rows: list[Row], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    # utf-8-sig: without the marker Excel shows Bangla as garbage.
    with out.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            ["id", "lang", "intent", "text", "entities", "duration_days", "severity", "frequency",
             "reply_to", "label_ok (y/n)", "natural (y/n)", "comment"]
        )  # fmt: skip
        for row in rows:
            entities = " | ".join(
                f"{row['text'][e['start'] : e['end']]} = {e['label']}"
                + (f" {e['code']}" if e.get("code") else "")
                + (" NOT" if e.get("negated") else "")
                for e in row["entities"]
            )
            extra = [row.get(k, "") for k in ("duration_days", "severity", "frequency", "reply_to")]
            writer.writerow(
                [row["id"], row["lang"], row["intent"], row["text"], entities, *extra, "", "", ""]
            )


def balance(rows: list[Row], sampler: Sampler) -> list[tuple[str, float, float]]:
    """(what, actual, wanted) for every target in config.yaml."""
    t = sampler.config["targets"]
    langs = Counter(r["lang"] for r in rows)
    intents = Counter(r["intent"] for r in rows)
    codes = Counter(c for r in rows for c in {e.get("code") for e in r["entities"]} if c)
    negated = sum(any(e.get("negated") for e in r["entities"]) for r in rows)
    total = max(1, len(rows))
    return [
        # A few percent of slots may be given up; the design allows 8-12k.
        ("rows", len(rows), t["total"] * 0.95),
        *((f"language {x}", langs[x], t["min_per_language"]) for x in LANGS),
        ("mixed share", langs["mixed"] / total, t["mixed_share"]),
        ("negation share", negated / total, t["negation_share"]),
        *((f"intent {x}", intents[x], t["min_per_intent"])
          for x in sampler.config["intent_shares"]),
        *((f"symptom {x}", codes[x], t["min_per_symptom"]) for x in sampler.symptoms),
    ]  # fmt: skip
