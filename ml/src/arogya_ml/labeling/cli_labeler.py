"""Terminal labeler: one utterance per line in, one JSON row per line out."""

import json
from collections.abc import Callable, Iterable
from pathlib import Path

from rich.console import Console
from rich.markup import escape

from arogya_ml.labeling.rows import (
    FREQUENCIES,
    INTENTS,
    LABELS,
    SEVERITIES,
    Codes,
    Row,
    build_row,
    find_code,
)
from arogya_ml.synth.frames import LANGS
from arogya_ml.synth.generate import read_batch
from arogya_ml.synth.labels import Labeler

Ask = Callable[[str], str]
console = Console()
HELP = (
    "Tab completes. Empty = none / next. :r restart this line, :u undo the last one, :q save + quit"
)


class Command(Exception):
    pass


def _tab_completion(words: list[str]) -> None:
    """Complete the whole line, so wordings with spaces work."""
    try:
        import readline
    except ImportError:  # Windows: no completion, everything else works
        return
    readline.set_completer_delims("")
    readline.set_completer(
        lambda typed, n: next(
            iter([w for w in words if w.lower().startswith(typed.lower())][n : n + 1]), None
        )
    )
    libedit = "libedit" in (readline.__doc__ or "")
    readline.parse_and_bind("bind ^I rl_complete" if libedit else "tab: complete")


def _ask(ask: Ask, prompt: str, words: Iterable[str] = ()) -> str:
    _tab_completion(list(words))
    answer = " ".join(ask(f"  {prompt}: ").split())
    if answer in (":r", ":u", ":q"):
        raise Command(answer)
    return answer


def _choose(ask: Ask, prompt: str, options: tuple[str, ...], *, optional: bool = False) -> str:
    while True:
        answer = _ask(ask, f"{prompt} ({'/'.join(options)})", options)
        if answer in options or (optional and not answer):
            return answer
        console.print("  [red]not one of the options[/red]")


def _entities(ask: Ask, text: str, codes: Codes) -> list[Row]:
    wordings = [w for words in codes.values() for w in words]
    found: list[Row] = []
    while words := _ask(ask, "words to mark, exactly as in the text"):
        start = text.find(words)
        while any(start < e["end"] and start + len(words) > e["start"] for e in found):
            start = text.find(words, start + 1)  # already marked: take the next occurrence
            if start < 0:
                break
        if start < 0:
            console.print("  [red]not in the text, or already marked[/red]")
            continue
        entity: Row = {"start": start, "end": start + len(words)}
        entity["label"] = _choose(ask, "label", LABELS)
        if entity["label"] == "SYMPTOM":
            while not (code := find_code(_ask(ask, "code or wording", [*codes, *wordings]), codes)):
                console.print("  [red]not in the ontology[/red]")
            entity |= {"code": code, "negated": _choose(ask, "negated", ("y", "n")) == "y"}
            console.print(f"  {code}")
        found.append(entity)
    return found


def _days(ask: Ask) -> float | None:
    while answer := _ask(ask, "duration in days"):
        try:
            days = float(answer)
        except ValueError:
            days = -1
        if 0 <= days < 36500:
            return int(days) if days.is_integer() else days
        console.print("  [red]a number of days, such as 3 or 0.5[/red]")
    return None


def _label(ask: Ask, row_id: str, text: str, source: str, codes: Codes) -> Row:
    lang = _choose(ask, "language", LANGS)
    intent = _choose(ask, "intent", INTENTS)
    return build_row(
        row_id, text, lang, intent, _entities(ask, text, codes),
        duration_days=_days(ask),
        severity=_choose(ask, "severity", SEVERITIES, optional=True),
        frequency=_choose(ask, "frequency", FREQUENCIES, optional=True),
        reply_to=_ask(ask, "id of the question") if intent.startswith("answer_") else "",
        source=source,
    )  # fmt: skip


def label_file(raw: Path, out: Path, source: str, codes: Codes, ask: Ask = input) -> int:
    """Label every line that is not in `out` yet. Returns how many are left."""
    lines: dict[str, str] = {}
    for n, line in enumerate(raw.read_text(encoding="utf-8").splitlines(), 1):
        if text := Labeler.clean(line):
            lines.setdefault(text, f"{source}-{n:04d}")
    rows = read_batch(out)
    console.print(HELP)
    while True:
        done = {row["text"] for row in rows}
        todo = [text for text in lines if text not in done]
        if not todo:
            break
        console.print(f"\n[bold]{escape(todo[0])}[/bold]  [dim]{len(todo)} left[/dim]")
        try:
            row = _label(ask, lines[todo[0]], todo[0], source, codes)
        except (Command, EOFError, KeyboardInterrupt) as stop:
            if str(stop) == ":r":
                continue
            if str(stop) != ":u":
                break
            rows = rows[:-1]
            _write(out, rows)
        else:
            rows.append(row)
            _write(out, rows)
    console.print(f"{len(rows)} labelled, {len(todo)} left -> {out}", soft_wrap=True)
    return len(todo)


def _write(path: Path, rows: list[Row]) -> None:
    """Replace the file in one step, so a crash cannot lose earlier work."""
    part = path.with_suffix(".part")
    part.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8")
    part.replace(path)
