"""What still needs the doctor's approval, and a spreadsheet for reviewing it offline."""

import json
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font

from arogya_ml.content.items import Item, load_items
from arogya_ml.content.validate import load_approvals, load_validators

# column -> width
COLUMNS = {
    "id": 28,
    "hash": 14,
    "bn": 60,
    "en": 60,
    "banglish": 60,
    "sources": 40,
    "decision": 20,
    "comment": 40,
}


def unapproved(root: Path) -> list[Item]:
    """Items whose latest decision on their current hash is not an approval."""
    approvals, _ = load_approvals(root, load_validators(root)["approval"])
    approvals.sort(key=lambda a: datetime.fromisoformat(a["decided_at"]))
    latest = {(a["item_type"], a["item_id"], a["content_hash"]): a["decision"] for a in approvals}
    items, _ = load_items(root)
    return [i for i in items if latest.get((i.type, i.id, i.hash)) != "approved"]


def _texts(item: Item) -> dict[str, str]:
    data = item.data
    if item.type == "symptom":
        return {
            lang: "\n".join([*label, *data[f"{lang}_variants"]])
            for lang, label in (
                ("bn", [data["label_bn"]]),
                ("en", [data["label_en"]]),
                ("banglish", []),
            )
        }
    if item.type == "template":
        return dict(data["text"])
    if item.type == "guidance":
        return {item.lang: f"{data[f'title_{item.lang}']}\n\n{item.body}"}
    # Rules and workflows are logic: show all of it.
    return {"en": json.dumps(data, ensure_ascii=False, indent=2)}


def export_review(items: list[Item], types: list[str], out: Path) -> None:
    """One sheet per type. Decision and comment are left empty for the doctor."""
    book = Workbook()
    book.remove(book.worksheets[0])
    for type_ in types:
        sheet = book.create_sheet(type_)
        sheet.append(list(COLUMNS))
        for item in items:
            if item.type != type_:
                continue
            sources = [f"{s['name']}: {s['url']}" for s in item.data.get("sources", [])]
            row = {"id": item.id, "hash": item.hash, "sources": "\n".join(sources)} | _texts(item)
            sheet.append([row.get(column) for column in COLUMNS])
        for cells in sheet.iter_rows():
            for cell in cells:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
        for cell, width in zip(sheet[1], COLUMNS.values(), strict=True):
            cell.font = Font(bold=True)
            sheet.column_dimensions[cell.column_letter].width = width
        sheet.freeze_panes = "B2"
    out.parent.mkdir(parents=True, exist_ok=True)
    book.save(out)
