"""arogya-ml nlp benchmark: trains every candidate and writes the report for gate G3."""

import hashlib
import json
import tempfile
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, NamedTuple

import typer
import yaml

from arogya_ml.labeling.rows import Row
from arogya_ml.nlp.lexicon import ModelSpan, load_lexicon
from arogya_ml.nlp.model.data import decode_spans, split_rows, to_example
from arogya_ml.nlp.model.pipeline import Symptoms, find_symptoms
from arogya_ml.nlp.model.report import Run, recommend, render
from arogya_ml.synth.generate import load_rows, read_batch

__all__ = ["Candidate", "benchmark", "load_candidates", "recommend", "run_all"]

ML = Path(__file__).parents[4]


class Candidate(NamedTuple):
    name: str
    model: str
    revision: str
    tokenizer: str
    tokenizer_revision: str


def load_candidates(path: Path) -> tuple[dict[str, Any], list[Candidate]]:
    data = yaml.safe_load(path.read_text("utf-8"))
    candidates = []
    for c in data["candidates"]:
        own = {"tokenizer": c["model"], "tokenizer_revision": c["revision"]}
        candidates.append(Candidate(**(own | c)))
    return data["settings"], candidates


def run_all(
    candidates: Sequence[Candidate], seeds: int, folder: Path, key: str,
    run_one: Callable[[Candidate, int], Run],
) -> list[Run]:  # fmt: skip
    """One JSON file per finished run, so that a new start continues after the last one.
    `key` stands for the settings and data; results with another key are made again."""
    folder.mkdir(parents=True, exist_ok=True)
    runs = []
    for candidate in candidates:
        for seed in range(seeds):
            path = folder / f"{candidate.name}_seed{seed}.json"
            try:
                run = json.loads(path.read_text("utf-8"))
            except (FileNotFoundError, ValueError):
                run = {}
            if run.get("key") == key:
                typer.echo(f"{candidate.name} seed {seed}: already done")
            else:
                typer.echo(f"{candidate.name} seed {seed}: training")
                run = {**run_one(candidate, seed), "key": key}
                part = path.with_suffix(".part")
                part.write_text(json.dumps(run, ensure_ascii=False), "utf-8")
                part.replace(path)
            runs.append(run)
    return runs


def _symptom_scores(rows: Sequence[Row], found: Sequence[Symptoms]) -> dict[str, Any]:
    from arogya_ml.nlp.model.metrics import gold_symptoms, symptom_f1, uncoded

    def scores(mine: Sequence[int]) -> dict[str, Any]:
        gold, given = [gold_symptoms(rows[i]) for i in mine], [found[i] for i in mine]
        return {
            "symptom_f1": symptom_f1(gold, given, negation=False),
            "symptom_negation_f1": symptom_f1(gold, given, negation=True),
            "symptom_uncoded": uncoded(given),
        }

    langs = sorted({r["lang"] for r in rows})
    return {
        **scores(range(len(rows))),
        "by_lang": {x: scores([i for i, r in enumerate(rows) if r["lang"] == x]) for x in langs},
    }


def benchmark(
    candidates: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    seeds: Annotated[int, typer.Option(min=1)] = 3,
    out: Annotated[
        Path, typer.Option(help="Folder for finished runs. On Colab: a Google Drive folder.")
    ] = ML / "artifacts" / "nlp_benchmark",
    report_dir: Annotated[Path, typer.Option()] = ML / "reports",
    test: Annotated[Path, typer.Option(exists=True, dir_okay=False)] = ML
    / "data" / "test_llm" / "test_v1.jsonl",
    only: Annotated[str | None, typer.Option(help="Run just this candidate.")] = None,
    limit: Annotated[int | None, typer.Option(min=20, help="Smoke run: use N rows.")] = None,
    epochs: Annotated[int | None, typer.Option(min=1)] = None,
) -> None:  # fmt: skip
    """Train and compare the candidates. Run the same command again to continue after a stop."""
    try:
        import torch

        from arogya_ml.nlp.model.export import export_int8, latency_ms
        from arogya_ml.nlp.model.train import Output, device, predict, score, train
    except ImportError as exc:
        typer.echo(f"error: {exc}. Install the training group: uv sync --group train")
        raise typer.Exit(2) from exc

    settings, chosen = load_candidates(candidates)
    if epochs:
        settings["epochs"] = epochs
    if only:
        chosen = [c for c in chosen if c.name == only]
        if not chosen:
            raise typer.BadParameter(f"no candidate {only!r}", param_hint="--only")
    rows, test_rows = load_rows(ML / "data" / "synthetic")[:limit], read_batch(test)
    lexicon = load_lexicon()
    tested = [to_example(r) for r in test_rows]
    key = hashlib.sha256(
        json.dumps([settings, chosen, rows, test_rows], sort_keys=True).encode()
    ).hexdigest()
    typer.echo(f"device: {device()}, {len(rows)} training rows, {len(test_rows)} test rows")

    def errors(outputs: Sequence[Output]) -> list[dict[str, str]]:
        """Wrong intents first, the most certain ones on top; then wrong tags."""
        wrong = [
            (o.prediction.intent == e.intent, -o.intent_prob, e, o)
            for o, e in zip(outputs, tested, strict=True)
            if (o.prediction.intent, o.prediction.tags) != (e.intent, e.tags)
        ]
        wrong.sort(key=lambda w: w[:2])

        def show(text: str, intent: str, tags: list[str]) -> str:
            spans = decode_spans(text, tags, [1.0] * len(tags))
            return "; ".join([intent, *(f"{x[2]}={text[x[0] : x[1]]}" for x in spans)])

        return [
            {"text": e.text, "expected": show(e.text, e.intent, e.tags),
             "found": show(e.text, o.prediction.intent, o.prediction.tags)}
            for _, _, e, o in wrong[:20]
        ]  # fmt: skip

    def run_one(c: Candidate, seed: int) -> Run:
        training, val = split_rows(rows, seed)
        model, tokenizer, val_scores = train(
            (c.model, c.revision), (c.tokenizer, c.tokenizer_revision),
            [to_example(r) for r in training], [to_example(r) for r in val], settings, seed,
        )  # fmt: skip
        outputs = predict(model, tokenizer, tested, settings["max_len"])
        scores = score(outputs, tested)
        found = []
        for row, e, o in zip(test_rows, tested, outputs, strict=True):
            spans = [
                ModelSpan(start, end, prob, None)
                for start, end, label, prob in decode_spans(e.text, o.prediction.tags, o.tag_probs)
                if label == "SYMPTOM"
            ]
            found.append(find_symptoms(row["text"], lexicon, spans))
        symptoms = _symptom_scores(test_rows, found)
        for lang, more in symptoms.pop("by_lang").items():
            scores["by_lang"][lang] |= more
        run: Run = {"name": c.name, "seed": seed, "val": val_scores, "test": scores | symptoms,
                    "errors": errors(outputs)}  # fmt: skip
        if seed == 0:  # size and speed do not depend on the seed
            params = sum(p.numel() for p in model.parameters())
            with tempfile.TemporaryDirectory() as folder:
                fp32, int8 = export_int8(model, Path(folder))
                p50, p95 = latency_ms(Path(folder) / "int8.onnx")
            run["size"] = {"params": params, "fp32_mb": fp32, "int8_mb": int8,
                           "p50_ms": p50, "p95_ms": p95}  # fmt: skip
        del model
        torch.cuda.empty_cache()
        return run

    runs = run_all(chosen, seeds, out, key, run_one)
    baseline = _symptom_scores(
        test_rows, [find_symptoms(r["text"], lexicon, []) for r in test_rows]
    )
    date = datetime.now(UTC).date().isoformat()
    info = {
        "date": date,
        "test": f"{test.name}, {len(test_rows)} rows",
        "sources": sorted({r["source"] for r in test_rows}),
        "training rows": f"{len(rows)} (10% of them for validation)",
        "seeds": seeds,
        "settings": settings,
        "device": str(device()),
    }
    report_dir.mkdir(parents=True, exist_ok=True)
    path = report_dir / f"nlp_benchmark_{date}.md"
    path.write_text(render(runs, baseline, info), "utf-8")
    typer.echo(f"report: {path}")
