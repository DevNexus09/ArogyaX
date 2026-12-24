"""Held-out test sets: counts, freezing and the leakage guard.

A test set is a folder ml/data/test_<name>/ with labels.jsonl (work in progress) and frozen
test_vN.jsonl files, whose sha256 is in ml/data/MANIFEST.json.
"""

import json
from collections import Counter
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from arogya_ml.datasets.checksums import sha256_file
from arogya_ml.labeling.cli_labeler import label_file
from arogya_ml.labeling.labelstudio import convert
from arogya_ml.labeling.rows import SOURCES, Codes, Row, load_codes, problems
from arogya_ml.synth.dedup import grams, norm_key
from arogya_ml.synth.frames import LANGS
from arogya_ml.synth.generate import load_rows, read_batch

DATA = Path(__file__).parents[2] / "data"
MAX_JACCARD = 0.8

app = typer.Typer(help="Held-out NLP test sets.", no_args_is_help=True)
console = Console(soft_wrap=True)


class FreezeError(Exception):
    pass


def _symptoms(row: Row) -> list[Row]:
    return [e for e in row["entities"] if e["label"] == "SYMPTOM"]


def minimums(rows: list[Row]) -> list[tuple[str, int, int]]:
    """(what, actual, wanted)"""
    langs = Counter(r["lang"] for r in rows)
    return [
        ("total", len(rows), 300),
        *((lang, langs[lang], 75) for lang in LANGS),
        ("negated", sum(any(e["negated"] for e in _symptoms(r)) for r in rows), 60),
        ("multi-symptom", sum(len(_symptoms(r)) > 1 for r in rows), 40),
        ("emergency", sum(r["intent"] == "emergency" for r in rows), 30),
    ]


def find_leaks(test: list[Row], training: list[Row]) -> list[tuple[str, str, float]]:
    """(test id, training id, similarity) for each test text that is also in the training data."""
    seen = [(r["id"], key, grams(key)) for r in training if (key := norm_key(r["text"]))]
    leaks = []
    for row in test:
        key = norm_key(row["text"])
        mine = grams(key)
        for other, other_key, theirs in seen:
            # Sets of very different size cannot be similar; skipping them keeps this fast.
            if key != other_key and not MAX_JACCARD < len(mine) / len(theirs) < 1 / MAX_JACCARD:
                continue
            score = 1.0 if key == other_key else len(mine & theirs) / len(mine | theirs)
            if score > MAX_JACCARD:
                leaks.append((row["id"], other, score))
                break
    return leaks


def freeze(folder: Path, version: int, codes: Codes) -> Path:
    """Copy labels.jsonl to test_v<version>.jsonl and record its sha256. Never overwrites."""
    target = folder / f"test_v{version}.jsonl"
    manifest = folder.parent / "MANIFEST.json"
    entries = json.loads(manifest.read_text(encoding="utf-8"))
    name = target.relative_to(folder.parent).as_posix()
    if target.exists() or name in entries:
        raise FreezeError(f"{name} is already frozen; use --version {version + 1}")
    rows = read_batch(folder / "labels.jsonl")
    bad = [f"{r['id']}: {p}" for r in rows for p in problems(r, codes)]
    bad += [f"{what}: {n} of {wanted}" for what, n, wanted in minimums(rows) if n < wanted]
    bad += [f"text used twice: {t}" for t, n in Counter(r["text"] for r in rows).items() if n > 1]
    if folder.name == "test_handwritten" and any(r["source"] != "handwritten" for r in rows):
        bad.append("test_handwritten/ takes only rows with source handwritten")
    leaks = find_leaks(rows, load_rows(folder.parent / "synthetic"))
    bad += [f"{t} is in the training data ({s})" for t, s, _ in leaks]
    if bad:
        raise FreezeError("\n".join(bad))
    target.write_bytes((folder / "labels.jsonl").read_bytes())
    entries[name] = sha256_file(target)
    manifest.write_text(json.dumps(dict(sorted(entries.items())), indent=2) + "\n", "utf-8")
    return target


Folder = Annotated[Path, typer.Option("--set", help="Folder of the test set.")]
Source = Annotated[str, typer.Option(help=f"Who wrote the text: {' or '.join(SOURCES)}.")]
HANDWRITTEN = DATA / "test_handwritten"


def _check_source(source: str) -> None:
    if source not in SOURCES:
        raise typer.BadParameter(f"must be one of {', '.join(SOURCES)}")


def label(
    input_: Annotated[Path, typer.Option("--input", exists=True, dir_okay=False)],
    source: Source = "handwritten",
) -> None:
    """Label a text file, one utterance per line. Run again to continue."""
    _check_source(source)
    label_file(input_, input_.with_name("labels.jsonl"), source, load_codes())


@app.command("import-labelstudio")
def import_labelstudio(
    export: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    folder: Folder = HANDWRITTEN,
    source: Source = "handwritten",
) -> None:
    """Turn a Label Studio JSON export into labels.jsonl."""
    _check_source(source)
    out = folder / "labels.jsonl"
    if out.exists():
        console.print(f"[red]error:[/red] {out} exists; move it away first")
        raise typer.Exit(1)
    try:
        rows = convert(json.loads(export.read_text(encoding="utf-8")), source, load_codes())
    except ValueError as exc:
        console.print(f"[red]error:[/red] {exc}", markup=True)
        raise typer.Exit(1) from exc
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8")
    console.print(f"{len(rows)} rows written to {out}")


@app.command()
def stats(folder: Folder = HANDWRITTEN) -> None:
    """Count labels.jsonl. Exit code 1 below a minimum or if a label is broken."""
    rows, codes = read_batch(folder / "labels.jsonl"), load_codes()
    for intent, n in Counter(r["intent"] for r in rows).most_common():
        console.print(f"      {intent}: {n}")
    failed = False
    for what, actual, wanted in minimums(rows):
        failed |= actual < wanted
        state = "[red]short[/red]" if actual < wanted else "[green]ok[/green]   "
        console.print(f"{state} {what}: {actual} (minimum {wanted})")
    for row in rows:
        for problem in problems(row, codes):
            failed = True
            console.print(f"{row['id']}: {problem}", style="red", markup=False)
    if failed:
        raise typer.Exit(1)


@app.command("freeze")
def freeze_command(
    folder: Folder = HANDWRITTEN, version: Annotated[int, typer.Option(min=1)] = 1
) -> None:
    """Freeze labels.jsonl as test_vN.jsonl. A frozen version never changes."""
    try:
        target = freeze(folder, version, load_codes())
    except FreezeError as exc:
        console.print(f"not frozen:\n{exc}", style="red", markup=False)
        raise typer.Exit(1) from exc
    console.print(f"frozen: {target}")


@app.command("check-leakage")
def check_leakage(data: Annotated[Path, typer.Option(help="The ml/data folder.")] = DATA) -> None:
    """Fail if a frozen test set was edited, or if one of its texts is in the training data."""
    hashes = json.loads((data / "MANIFEST.json").read_text(encoding="utf-8"))
    training = load_rows(data / "synthetic")
    frozen = sorted(data.glob("test_*/test_v*.jsonl"))
    if not frozen or not training:
        console.print("[red]error:[/red] no frozen test set or no training data to check")
        raise typer.Exit(1)
    failed = False
    for path in frozen:
        rows = read_batch(path)
        leaks = find_leaks(rows, training)
        edited = hashes.get(path.relative_to(data).as_posix()) != sha256_file(path)
        failed |= edited or bool(leaks)
        if edited:
            console.print(f"[red]{path.relative_to(data)} is not the version that was frozen[/red]")
        console.print(f"{path.relative_to(data)}: {len(rows)} texts, {len(leaks)} leaked")
        for test_id, train_id, score in leaks:
            console.print(f"  {test_id} ~ {train_id} ({score:.2f})")
    if failed:
        raise typer.Exit(1)
