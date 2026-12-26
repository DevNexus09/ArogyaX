"""The production model: train several seeds, export, evaluate, publish (Task 5.8)."""

import hashlib
import json
import random
import re
import tempfile
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

import typer

from arogya_ml.labeling.rows import INTENTS, Row
from arogya_ml.nlp.lexicon import load_lexicon
from arogya_ml.nlp.model.benchmark import ML, Candidate, load_candidates
from arogya_ml.nlp.model.data import TAGS, split_rows, to_example
from arogya_ml.nlp.model.final_report import pipeline_scores, render_card, render_final, targets
from arogya_ml.nlp.model.report import MAX_INT8_MB
from arogya_ml.synth.generate import load_rows, read_batch
from arogya_ml.synth.llm import load_env

TEST = ML / "data" / "test_llm" / "test_v1.jsonl"
SPLIT_SEED = 0  # one split for all seeds: scores on different rows cannot be compared
APP_FILES = ("model.int8.onnx", "tokenizer.json", "config.json", "labels.json")


class FinalError(Exception):
    """Something the owner has to decide or fix."""


def _write(path: Path, data: Any) -> None:
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", "utf-8")
    part.replace(path)


def _read(path: Path, hint: str) -> Any:
    try:
        return json.loads(path.read_text("utf-8"))
    except FileNotFoundError:
        raise FinalError(f"{path} is missing: {hint}") from None


# -- training ----------------------------------------------------------------------------------


def train_seeds(
    base: Candidate, settings: dict[str, Any], rows: Sequence[Row], seeds: int, folder: Path
) -> None:
    """Keeps the best seed by validation intent macro-F1. A new start continues after a stop."""
    import torch

    from arogya_ml.nlp.model import train as trainer

    folder.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(json.dumps([base, settings, rows], sort_keys=True).encode()).hexdigest()
    log, weights = folder / "training.json", folder / "model.pt"
    info = _read(log, "") if log.exists() else {}
    if info and info["key"] != key:
        raise FinalError(f"{folder} was trained with other data or settings: use a new version")
    if not info:
        info = {"key": key, "base": base.model, "revision": base.revision, "settings": settings,
                "training_rows": len(rows), "seed": None, "runs": []}  # fmt: skip
    training, val = ([to_example(r) for r in part] for part in split_rows(rows, SPLIT_SEED))
    for seed in range(seeds):
        if any(r["seed"] == seed for r in info["runs"]):
            typer.echo(f"seed {seed}: already done")
            continue
        typer.echo(f"seed {seed}: training")
        model, tokenizer, scores = trainer.train(
            (base.model, base.revision), (base.tokenizer, base.tokenizer_revision),
            training, val, settings, seed,
        )  # fmt: skip
        run = {"seed": seed, **{k: scores[k] for k in ("intent_macro_f1", "entity_f1", "epoch")}}
        best = max((r["intent_macro_f1"] for r in info["runs"]), default=-1.0)
        if run["intent_macro_f1"] > best:
            # The weights go first. If it stops before the log, this seed is trained again.
            tokenizer.save_pretrained(folder)
            model.encoder.config.to_json_file(folder / "config.json")
            unfinished = weights.with_suffix(".part")
            torch.save({k: v.cpu() for k, v in model.state_dict().items()}, unfinished)
            unfinished.replace(weights)
            info["seed"] = seed
        info["runs"].append(run)
        _write(log, info)
        typer.echo(f"seed {seed}: val intent macro-F1 {run['intent_macro_f1']:.4f}")
    typer.echo(f"best: seed {info['seed']}, saved in {folder}")


def load_trained(folder: Path) -> tuple[Any, Any, dict[str, Any]]:
    import torch
    from transformers import AutoConfig, AutoModel, AutoTokenizer

    from arogya_ml.nlp.model.joint import JointModel

    info: dict[str, Any] = _read(folder / "training.json", "run train-final first")
    if not (folder / "model.pt").exists():
        raise FinalError(f"{folder / 'model.pt'} is missing: export where the model was trained")
    encoder = AutoModel.from_config(AutoConfig.from_pretrained(folder))
    model = JointModel(encoder, len(INTENTS))
    model.load_state_dict(torch.load(folder / "model.pt", map_location="cpu", weights_only=True))
    return model.eval(), AutoTokenizer.from_pretrained(folder), info


# -- export ------------------------------------------------------------------------------------


def export_version(folder: Path, texts: Sequence[str], force: bool = False) -> dict[str, Any]:
    """Texts are normalized. Fails when int8 answers differently or is too large."""
    from arogya_ml.nlp.model.export import OnnxModel, export_int8, latency_ms, parity

    model, tokenizer, info = load_trained(folder)
    max_len = info["settings"]["max_len"]
    int8 = folder / "model.int8.onnx"
    with tempfile.TemporaryDirectory() as temporary:
        fp32_mb, int8_mb = export_int8(model, Path(temporary))
        int8.write_bytes((Path(temporary) / "int8.onnx").read_bytes())
    p50, p95 = latency_ms(int8, tokens=min(64, max_len))
    agreement = parity(model, OnnxModel(int8), tokenizer, texts, max_len)
    result = {
        "parity": agreement,
        "fp32_mb": fp32_mb, "int8_mb": int8_mb, "p50_ms": p50, "p95_ms": p95,
    }  # fmt: skip
    _write(folder / "labels.json",
           {"intents": list(INTENTS), "tags": list(TAGS), "max_len": max_len})  # fmt: skip
    _write(folder / "export.json", result)
    if force:
        return result
    if not agreement["passed"]:
        raise FinalError(f"parity is too low, do not use this file: {agreement}")
    if int8_mb > MAX_INT8_MB:
        raise FinalError(f"{int8_mb:.0f} MB is over {MAX_INT8_MB} MB: smaller base or pruning")
    return result


# -- evaluation --------------------------------------------------------------------------------


def evaluate_version(folder: Path, version: str, test: Path) -> dict[str, Any]:
    """The int8 file in the full pipeline: normalize, model, lexicon, negation rules."""
    from transformers import AutoTokenizer

    from arogya_ml.nlp.model.export import OnnxModel
    from arogya_ml.nlp.model.train import predict, score, symptom_spans, top_errors

    info = _read(folder / "training.json", "run train-final first")
    exported = _read(folder / "export.json", "run export first")
    rows = read_batch(test)
    examples = [to_example(r) for r in rows]
    outputs = predict(OnnxModel(folder / "model.int8.onnx"), AutoTokenizer.from_pretrained(folder),
                      examples, info["settings"]["max_len"], batch_size=1)  # fmt: skip
    scores = score(outputs, examples)
    spans = [symptom_spans(o, e) for o, e in zip(outputs, examples, strict=True)]
    symptoms = pipeline_scores(rows, spans, load_lexicon())
    for lang, more in symptoms.pop("by_lang").items():
        scores["by_lang"][lang] |= more
    pairs = [(e.intent, o.prediction.intent) for e, o in zip(examples, outputs, strict=True)]
    emergency = {
        "found": pairs.count(("emergency", "emergency")),
        "total": sum(gold == "emergency" for gold, _ in pairs),
        "false_alarms": sum(g != "emergency" and f == "emergency" for g, f in pairs),
    }
    return {
        "version": version, "date": datetime.now(UTC).date().isoformat(),
        "test": f"{test.name}, {len(rows)} rows", "sources": sorted({r["source"] for r in rows}),
        **{k: info[k] for k in ("base", "seed", "runs", "training_rows")},
        **{k: exported[k] for k in ("parity", "int8_mb", "p50_ms", "p95_ms")},
        **scores, **symptoms, "emergency": emergency, "errors": top_errors(outputs, examples),
    }  # fmt: skip


# -- publishing --------------------------------------------------------------------------------


def publish_version(
    folder: Path, card: Path, version: str, repo: str, hub: Any
) -> list[dict[str, Any]]:
    """One commit with all files. A published version never changes: apps keep it in their cache."""
    from huggingface_hub import CommitOperationAdd

    if not _read(folder / "export.json", "run export first")["parity"]["passed"]:
        raise FinalError("the export failed the parity check")
    if not card.exists():
        raise FinalError(f"{card} is missing: run evaluate first")
    target = f"models/nlp/{version}"
    if hub.file_exists(repo, f"{target}/{APP_FILES[0]}"):
        raise FinalError(f"{version} is already published: use a new version")
    sources = {**{name: folder / name for name in APP_FILES}, "README.md": card}
    files = []
    for name, path in sources.items():
        data = path.read_bytes()
        files.append({"path": f"{target}/{name}", "size": len(data),
                      "sha256": hashlib.sha256(data).hexdigest()})  # fmt: skip
    hub.create_commit(
        repo,
        [CommitOperationAdd(f"{target}/{name}", str(path)) for name, path in sources.items()],
        commit_message=f"Add NLP model {version}",
    )
    return files


# -- commands ----------------------------------------------------------------------------------


def _version(value: str) -> str:
    if not re.fullmatch(r"\d+\.\d+\.\d+(-[a-z0-9]+)?", value):
        raise typer.BadParameter("use a version like 1.0.0")
    return value


Version = Annotated[str, typer.Option(callback=_version)]
Out = Annotated[Path, typer.Option(help="Folder of all versions. On Colab: on Google Drive.")]
Reports = Annotated[Path, typer.Option()]
ARTIFACTS, REPORTS = ML / "artifacts" / "nlp", ML / "reports"


def _need_training_group() -> None:
    try:
        import onnxruntime  # noqa: F401
        import transformers  # noqa: F401
    except ImportError as exc:
        typer.echo(f"error: {exc}. Install the training group: uv sync --group train")
        raise typer.Exit(2) from exc


def _stop(exc: FinalError) -> typer.Exit:
    typer.echo(f"error: {exc}")
    return typer.Exit(1)


def train_final(
    base: Annotated[str, typer.Option(help="A name in config/candidates.yaml.")] = "minilm",
    version: Version = "1.0.0",
    seeds: Annotated[int, typer.Option(min=1)] = 5,
    out: Out = ARTIFACTS,
    limit: Annotated[int | None, typer.Option(min=20, help="Smoke run: use N rows.")] = None,
    epochs: Annotated[int | None, typer.Option(min=1)] = None,
) -> None:
    """Train the chosen model with several seeds and keep the best. Run again to continue."""
    _need_training_group()
    from arogya_ml.nlp.model.train import device

    settings, candidates = load_candidates(ML / "config" / "candidates.yaml")
    chosen = next((c for c in candidates if c.name == base), None)
    if chosen is None:
        raise typer.BadParameter(f"no candidate {base!r}", param_hint="--base")
    if epochs:
        settings["epochs"] = epochs
    rows = load_rows(ML / "data" / "synthetic")[:limit]
    typer.echo(f"device: {device()}, {len(rows)} training rows")
    try:
        train_seeds(chosen, settings, rows, seeds, out / version)
    except FinalError as exc:
        raise _stop(exc) from exc


def export(version: Version, out: Out = ARTIFACTS) -> None:
    """Write the int8 file and check it on 300 synthetic texts and all test texts."""
    _need_training_group()
    rows = random.Random(0).sample(load_rows(ML / "data" / "synthetic"), 300)  # noqa: S311
    texts = [to_example(r).text for r in (*rows, *read_batch(TEST))]
    try:
        result = export_version(out / version, texts)
    except FinalError as exc:
        raise _stop(exc) from exc
    typer.echo(json.dumps(result, indent=2))


def evaluate(
    version: Version, out: Out = ARTIFACTS, report_dir: Reports = REPORTS,
    test: Annotated[Path, typer.Option(exists=True, dir_okay=False)] = TEST,
) -> None:  # fmt: skip
    """Score the int8 file on the test set. Writes the final report and the model card."""
    _need_training_group()
    try:
        found = evaluate_version(out / version, version, test)
    except FinalError as exc:
        raise _stop(exc) from exc
    report_dir.mkdir(parents=True, exist_ok=True)
    for name, text in (("nlp_final", render_final(found)), ("model_card_nlp", render_card(found))):
        path = report_dir / f"{name}_{version}.md"
        path.write_text(text, "utf-8")
        typer.echo(f"written: {path}")
    for t in targets(found):
        state = "not measured" if t.passed is None else "passed" if t.passed else "MISSED"
        typer.echo(f"{state:12} {t.name}: {t.actual} (wanted {t.wanted})")


def publish(version: Version, out: Out = ARTIFACTS, report_dir: Reports = REPORTS) -> None:
    """Upload the app's files and the model card to the Hugging Face Hub."""
    _need_training_group()
    from huggingface_hub import HfApi

    env = load_env()
    token, repo = env.get("HF_TOKEN"), env.get("HF_MODELS_REPO")
    if not token or not repo:
        raise _stop(FinalError("set HF_TOKEN and HF_MODELS_REPO in .env first"))
    card = report_dir / f"model_card_nlp_{version}.md"
    try:
        files = publish_version(out / version, card, version, repo, HfApi(token=token))
    except FinalError as exc:
        raise _stop(exc) from exc
    for f in files:
        typer.echo(f"{f['sha256']}  {f['size']:>11}  {f['path']}")
