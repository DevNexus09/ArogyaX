"""Trains the en/banglish model that langid.py and langid.ts share."""

import json
import math
from collections import Counter, defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import typer
from rich.console import Console

from arogya_ml.nlp.langid import BUCKETS, WEIGHTS, buckets, identify
from arogya_ml.nlp.normalize import normalize
from arogya_ml.synth.generate import load_rows, read_batch

DATA = Path(__file__).parents[3] / "data"
CONTENT = WEIGHTS.parents[1]
FIXTURES = CONTENT / "fixtures" / "nlp" / "langid.jsonl"

app = typer.Typer(help="Shared NLP models.", no_args_is_help=True)
console = Console(soft_wrap=True)


def training_texts() -> list[tuple[str, str]]:
    """(normalized text, "en" or "banglish") from the synthetic data and the ontology only."""
    found = [
        (r["text"], r["lang"])
        for r in load_rows(DATA / "synthetic")
        if r["lang"] in ("en", "banglish")
    ]
    ontology = json.loads((CONTENT / "ontology" / "symptoms.json").read_text("utf-8"))
    for item in ontology["items"]:
        found += [(text, "en") for text in (item["label_en"], *item["en_variants"])]
        found += [(text, "banglish") for text in item["banglish_variants"]]
    langs: defaultdict[str, set[str]] = defaultdict(set)
    for text, lang in found:
        langs[normalize(text).text].add(lang)
    # "migraine" and "loose motion" are listed as both: they teach nothing.
    return [(text, min(its)) for text, its in langs.items() if len(its) == 1]


def train(texts: list[tuple[str, str]]) -> dict[str, Any]:
    # Imported here: it is slow, and every arogya-ml command loads this file.
    from sklearn.feature_extraction import DictVectorizer
    from sklearn.linear_model import LogisticRegression

    vectorizer = DictVectorizer()
    features = vectorizer.fit_transform(
        [{b: 1 / math.sqrt(len(found)) for b in found} for found in (buckets(t) for t, _ in texts)]
    )
    # The solver refuses the 64-bit indices that DictVectorizer makes.
    features.indices = features.indices.astype("int32")
    features.indptr = features.indptr.astype("int32")
    # L1 keeps a few hundred of 26,000 weights: the file goes to every phone. Cross-validated
    # accuracy: 99.6% on messages and 96.4% on short symptom names (L2: 99.7% and 97.4%).
    model = LogisticRegression(l1_ratio=1, alpha=0.03, solver="newton-cd")
    model.fit(features, [lang == "banglish" for _, lang in texts])
    weights = zip(vectorizer.feature_names_, model.coef_[0], strict=True)
    return {
        "buckets": BUCKETS,
        "threshold": 0.5,
        "bias": round(float(model.intercept_[0]), 6),
        "weights": {str(b): w for b, weight in sorted(weights) if (w := round(float(weight), 6))},
    }


def accuracy(rows: Iterable[dict[str, Any]]) -> dict[str, tuple[int, int]]:
    """{language: (right, total)}"""
    right: Counter[str] = Counter()
    total: Counter[str] = Counter()
    for row in rows:
        total[row["lang"]] += 1
        right[row["lang"]] += identify(normalize(row["text"]).text).lang == row["lang"]
    return {lang: (right[lang], n) for lang, n in sorted(total.items())}


def _refresh_fixtures() -> None:
    """Write the new confidences. The expected languages are set by hand and stay."""
    cases = [json.loads(line) for line in FIXTURES.read_text("utf-8").splitlines()]
    for case in cases:
        case["confidence"] = round(identify(normalize(case["input"]).text).confidence, 6)
    FIXTURES.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases), "utf-8")


@app.command("train-langid")
def train_langid() -> None:
    """Train on synthetic and ontology texts, write the weights, score the test sets."""
    texts = training_texts()
    model = train(texts)
    WEIGHTS.write_text(json.dumps(model, separators=(",", ":")) + "\n", "utf-8")
    _refresh_fixtures()
    console.print(f"{len(texts)} texts, {len(model['weights'])} weights written to {WEIGHTS}")
    for path in sorted(DATA.glob("test_*/test_v*.jsonl")):
        console.print(f"{path.relative_to(DATA)} (evaluation only)")
        for lang, (right, total) in accuracy(read_batch(path)).items():
            console.print(f"  {lang}: {right}/{total} = {right / total:.1%}")
