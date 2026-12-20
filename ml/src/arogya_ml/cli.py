from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from arogya_ml.datasets.checksums import ManifestError, verify_manifest

app = typer.Typer(help="ArogyaX ML tooling: datasets, training, evaluation.", no_args_is_help=True)
data_app = typer.Typer(help="Dataset utilities.", no_args_is_help=True)
app.add_typer(data_app, name="data")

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


@app.callback()
def _root() -> None:
    """Keeps `data` as a sub-command group even while it is the only one."""
