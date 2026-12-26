"""The benchmark report, made only from the saved results."""

from collections.abc import Sequence
from statistics import mean, pstdev
from typing import Any

MAX_INT8_MB = 130  # design §6.4
SCORES = {
    "intent_acc": "Intent acc", "intent_macro_f1": "Intent macro-F1", "entity_f1": "Entity F1",
    "symptom_f1": "Pipeline symptom F1", "symptom_negation_f1": "… with negation",
    "symptom_uncoded": "Messages with an unnamed symptom",
}  # fmt: skip

Run = dict[str, Any]


def _by_name(runs: Sequence[Run]) -> dict[str, list[Run]]:
    groups: dict[str, list[Run]] = {}
    for run in runs:
        groups.setdefault(run["name"], []).append(run)
    return groups


def _size(runs: Sequence[Run]) -> dict[str, float]:
    size: dict[str, float] = next(r["size"] for r in runs if r.get("size"))
    return size


def recommend(runs: Sequence[Run]) -> list[str]:
    """Candidates that fit the size limit, best test macro-F1 first."""
    groups = _by_name(runs)
    fits = [n for n, mine in groups.items() if _size(mine)["int8_mb"] <= MAX_INT8_MB]
    return sorted(fits, key=lambda n: -mean(r["test"]["intent_macro_f1"] for r in groups[n]))


def _spread(values: Sequence[float]) -> str:
    return f"{mean(values):.3f} ± {pstdev(values):.3f}"


def _table(head: Sequence[str], rows: Sequence[Sequence[Any]]) -> list[str]:
    lines = [head, ["---"] * len(head), *rows]
    cells = [[str(c).replace("|", "\\|").replace("\n", " ") for c in line] for line in lines]
    return [f"| {' | '.join(line)} |" for line in cells] + [""]


def _advice(groups: dict[str, list[Run]], ranked: Sequence[str]) -> str:
    if not ranked:
        return f"No candidate has an int8 file of at most {MAX_INT8_MB} MB."
    best = ranked[0]
    runs = groups[best]
    f1 = _spread([r["test"]["intent_macro_f1"] for r in runs])
    langs = {
        lang: mean(r["test"]["by_lang"][lang]["intent_macro_f1"] for r in runs)
        for lang in runs[0]["test"]["by_lang"]
    }
    weakest = min(langs, key=lambda lang: langs[lang])
    text = (
        f"**{best}** has the best test intent macro-F1 ({f1}) of the candidates whose int8 file is "
        f"at most {MAX_INT8_MB} MB ({_size(runs)['int8_mb']:.0f} MB). Its weakest language is "
        f"{weakest} ({langs[weakest]:.3f})."
    )
    if len(ranked) > 1:
        other = _spread([r["test"]["intent_macro_f1"] for r in groups[ranked[1]]])
        text += (
            f" Next is {ranked[1]} ({other}); if the ranges overlap, treat them as equal and "
            "choose by entity F1, weakest language and size."
        )
    for name, mine in groups.items():
        scores = [r["test"]["intent_macro_f1"] for r in mine]
        if name not in ranked and mean(scores) > mean(r["test"]["intent_macro_f1"] for r in runs):
            text += (
                f" {name} scores higher ({_spread(scores)}) but is {_size(mine)['int8_mb']:.0f} MB."
            )
    return text


def render(runs: Sequence[Run], baseline: dict[str, Any], info: dict[str, Any]) -> str:
    groups = _by_name(runs)
    lines = [f"# NLP model benchmark — {info['date']}", ""]
    if info["sources"] != ["handwritten"]:
        lines += [
            f"> **The test set is not hand-written** (source: {', '.join(info['sources'])}). Use "
            "these scores to compare the candidates, not as the accuracy on real patients. They "
            "are likely too high.", "",
        ]  # fmt: skip
    lines += [f"- {key}: {value}" for key, value in info.items() if key != "date"]
    lines += ["", "Scores are the mean ± standard deviation over the seeds.", ""]
    for split in ("test", "val"):
        # The validation rows are synthetic; the full pipeline only runs on the test set.
        keys = [k for k in SCORES if split == "test" or not k.startswith("symptom")]
        rows = [
            [n, *(_spread([r[split][k] for r in mine]) for k in keys)] for n, mine in groups.items()
        ]
        if split == "test":
            rows.append(
                ["lexicon only (5.6)",
                 *(f"{baseline[k]:.3f}" if k in baseline else "n/a" for k in keys)]
            )  # fmt: skip
        lines += [
            f"## {split.capitalize()} scores",
            "",
            *_table(["Model", *(SCORES[k] for k in keys)], rows),
        ]
    lines += ["## Size and speed", "", "One message of 64 tokens on one CPU thread. This is not "
              "the speed on a phone: the 300 ms target has to be measured there.", ""]  # fmt: skip
    lines += _table(
        ["Model", "Params (M)", "fp32 MB", "int8 MB", f"≤ {MAX_INT8_MB} MB", "p50 ms", "p95 ms"],
        [
            [n, f"{s['params'] / 1e6:.1f}", f"{s['fp32_mb']:.0f}", f"{s['int8_mb']:.0f}",
             "yes" if s["int8_mb"] <= MAX_INT8_MB else "no", f"{s['p50_ms']:.1f}",
             f"{s['p95_ms']:.1f}"]
            for n, mine in groups.items() for s in [_size(mine)]
        ],
    )  # fmt: skip
    lines += ["## Test scores per language", ""]
    per_lang = [
        [n, lang, *(f"{mean(r['test']['by_lang'][lang][k] for r in mine):.3f}" for k in SCORES)]
        for n, mine in groups.items() for lang in mine[0]["test"]["by_lang"]
    ]  # fmt: skip
    per_lang += [
        ["lexicon only (5.6)", lang, *(f"{s[k]:.3f}" if k in s else "n/a" for k in SCORES)]
        for lang, s in baseline["by_lang"].items()
    ]
    lines += _table(["Model", "Language", *SCORES.values()], per_lang)
    lines += ["## Recommendation", "", _advice(groups, recommend(runs)), "",
              "The owner decides (gate G3) and records it in ADR-0002.", ""]  # fmt: skip
    for n, mine in groups.items():
        first = mine[0]
        names = first["test"]["intents"]
        lines += [f"## {n}: confusion matrix (seed {first['seed']}, rows are the true intent)", ""]
        lines += _table(
            ["", *names],
            [[a, *row] for a, row in zip(names, first["test"]["confusion"], strict=True)],
        )
        lines += [f"## {n}: top {len(first['errors'])} errors (seed {first['seed']})", ""]
        lines += _table(
            ["Text", "Expected", "Found"],
            [[e["text"], e["expected"], e["found"]] for e in first["errors"]],
        )
    return "\n".join(lines)
