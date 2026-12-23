from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from arogya_ml.content.items import ITEM_TYPES, ItemType, load_items
from arogya_ml.content.review import export_review, unapproved
from arogya_ml.content.validate import validate_all

app = typer.Typer(help="Doctor-reviewed content: validate and review.", no_args_is_help=True)
# Messages contain [ids] and long paths: no markup, no wrapping.
console = Console(markup=False, highlight=False, soft_wrap=True)

DEFAULT_CONTENT = Path(__file__).parents[4] / "content"  # the repo's content/, from any folder
ContentDir = Annotated[Path, typer.Option(exists=True, file_okay=False, help="Content folder.")]


def _require_valid(root: Path) -> None:
    issues = validate_all(root)
    for issue in issues:
        console.print(str(issue))
    if issues:
        console.print(f"{len(issues)} issues")
        raise typer.Exit(1)


@app.command("validate")
def validate(
    content_dir: Annotated[
        Path, typer.Argument(exists=True, file_okay=False, help="Content folder.")
    ] = DEFAULT_CONTENT,
) -> None:
    """Check schemas, ids, references, template limits and banned phrases."""
    _require_valid(content_dir)
    console.print(f"{len(load_items(content_dir)[0])} items, no issues")


@app.command("export-review")
def export_review_command(
    out: Annotated[Path, typer.Option(help="The .xlsx file to write.")],
    type_: Annotated[
        ItemType | None, typer.Option("--type", help="Only this type. Default: all.")
    ] = None,
    content_dir: ContentDir = DEFAULT_CONTENT,
) -> None:
    """Write a spreadsheet for doctors who prefer one, with a sheet per item type."""
    _require_valid(content_dir)
    types: list[str] = [type_] if type_ else list(ITEM_TYPES)
    items = [item for item in load_items(content_dir)[0] if item.type in types]
    export_review(items, types, out)
    console.print(f"{len(items)} items written to {out}")


@app.command("approvals-status")
def approvals_status(content_dir: ContentDir = DEFAULT_CONTENT) -> None:
    """List the items whose current version has no approval."""
    _require_valid(content_dir)
    pending = unapproved(content_dir)
    for item in pending:
        console.print(f"{item.type}  {item.id}  {item.hash[:12]}  {item.path}")
    console.print(f"{len(pending)} of {len(load_items(content_dir)[0])} items need approval")
