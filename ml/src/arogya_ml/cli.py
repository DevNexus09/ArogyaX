from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from arogya_ml.content.cli import app as content_app
from arogya_ml.datasets.checksums import ManifestError, verify_manifest
from arogya_ml.nlp.model.benchmark import benchmark
from arogya_ml.nlp.model.final import evaluate, export, publish, train_final
from arogya_ml.nlp.train_langid import app as nlp_app
from arogya_ml.synth.cli import app as synth_app
from arogya_ml.testset import app as testset_app
from arogya_ml.testset import label

app = typer.Typer(help="ArogyaX ML tooling: datasets, training, evaluation.", no_args_is_help=True)
data_app = typer.Typer(help="Dataset utilities.", no_args_is_help=True)
app.add_typer(data_app, name="data")
app.add_typer(content_app, name="content")
app.add_typer(nlp_app, name="nlp")
app.add_typer(synth_app, name="synth")
app.add_typer(testset_app, name="testset")
app.command()(label)
for command in (benchmark, train_final, export, evaluate, publish):
    nlp_app.command()(command)

console = Console()

DEFAULT_MANIFEST = Path("data/MANIFEST.json")


@data_app.command("verify")
def data_verify(
    manifest: Annotated[
        Path, typer.Option(help="Path to MANIFEST.json ({file: sha256}, paths relative to it).")
    ] = DEFAULT_MANIFEST,
) -> None:
    """Check every dataset file listed in the manifest against its sha256."""
    try:
        result = verify_manifest(manifest)
    except ManifestError as exc:
        console.print(f"[red]error:[/red] {exc}")
        raise typer.Exit(2) from exc
    for rel in result.mismatched:
        console.print(f"[red]MISMATCH[/red] {rel}")
    for rel in result.missing:
        console.print(f"[yellow]MISSING[/yellow]  {rel}")
    console.print(
        f"{len(result.ok)} ok, {len(result.mismatched)} mismatched, {len(result.missing)} missing"
    )
    if not result.passed:
        raise typer.Exit(1)
