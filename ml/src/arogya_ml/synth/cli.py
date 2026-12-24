from pathlib import Path
from typing import Annotated

import typer
from openai import OpenAIError
from rich.console import Console

from arogya_ml.synth.frames import Sampler
from arogya_ml.synth.generate import (
    balance,
    generate_batch,
    load_rows,
    read_batch,
    review_sample,
    write_review,
)
from arogya_ml.synth.llm import PROMPT_VERSION, TEMPERATURE, Route, load_env, make_writer

app = typer.Typer(help="Synthetic NLP training data.", no_args_is_help=True)
console = Console()

DEFAULT_DATA = Path(__file__).parents[3] / "data" / "synthetic"
DataDir = Annotated[Path, typer.Option(help="Folder with the batch_NN.jsonl files.")]


@app.command()
def generate(
    batch: Annotated[int, typer.Option(min=0, max=99)],
    size: Annotated[int, typer.Option(min=1, max=10000)] = 1000,
    data_dir: DataDir = DEFAULT_DATA,
    rpm: Annotated[int, typer.Option(min=1, help="Requests per minute (free tiers).")] = 10,
) -> None:
    """Generate one batch. Run the same command again to continue after a stop."""
    try:
        route = Route.from_env(load_env())
    except ValueError as exc:
        console.print(f"[red]error:[/red] {exc}")
        raise typer.Exit(2) from exc
    sampler = Sampler()
    info = {
        "provider": route.provider,
        "model": route.model,
        "prompt_version": PROMPT_VERSION,
        "temperature": TEMPERATURE,
        "seed": sampler.config["seed"],
    }
    writer = make_writer(route, sampler.examples, rpm)
    try:
        rejected = generate_batch(sampler, writer, batch, size, data_dir, info)
    except OpenAIError as exc:
        console.print(f"[red]stopped:[/red] {type(exc).__name__}: {str(exc)[:300]}")
        console.print("Finished rows are saved. Run the same command again to continue.")
        raise typer.Exit(1) from exc
    rows = read_batch(data_dir / f"batch_{batch:02d}.jsonl")
    console.print(f"batch {batch}: {len(rows)}/{size} rows")
    for reason, count in rejected.most_common():
        console.print(f"  {count:5} {reason}")


@app.command("sample-review")
def sample_review(
    batch: Annotated[int, typer.Option(min=0, max=99)],
    out: Annotated[Path, typer.Option(help="CSV to write, for Excel or Google Sheets.")],
    pct: Annotated[float, typer.Option(min=0.1, max=100)] = 5,
    data_dir: DataDir = DEFAULT_DATA,
) -> None:
    """Write a stratified sample of a batch for the owner to check."""
    rows = read_batch(data_dir / f"batch_{batch:02d}.jsonl")
    if not rows:
        console.print(f"[red]error:[/red] batch {batch} has no rows")
        raise typer.Exit(1)
    sample = review_sample(rows, pct, seed=batch)
    write_review(sample, out)
    console.print(f"{len(sample)} rows written to {out}")


@app.command()
def stats(data_dir: DataDir = DEFAULT_DATA) -> None:
    """Check the balance targets in synth/config.yaml. Exit code 1 if any is missed."""
    short = 0
    checks = balance(load_rows(data_dir), Sampler())
    for what, actual, wanted in checks:
        ok = actual >= wanted
        short += not ok
        if not ok or not what.startswith("symptom"):
            state = "[green]ok[/green]   " if ok else "[red]short[/red]"
            console.print(f"{state} {what}: {actual:g} (target {wanted:g})")
    console.print(f"{len(checks) - short}/{len(checks)} targets met")
    if short:
        raise typer.Exit(1)
