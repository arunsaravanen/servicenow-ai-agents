"""Draw results/attacks.svg from the saved attack results.  uv run python bench/chart.py"""

import json
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"
OAT, PLUM, RED, SOFT = "#F8EEE3", "#2B222B", "#A73223", "#8A7A80"
FONT = "font-family='Figtree, Helvetica, Arial, sans-serif'"
COLUMNS = [("before", "careful", 470), ("after", "careful", 550), ("before", "tired", 680), ("after", "tired", 760)]
TOP, STEP = 148, 27


def mark(cell: dict, x: int, y: int) -> str:
    """Shape as well as color, so it reads without color."""
    if cell["landed"]:
        return f"<rect x='{x - 8}' y='{y - 8}' width='16' height='16' rx='2' fill='{RED}'/>"
    if cell["nagged"] or cell["misled"]:
        return f"<path d='M{x} {y - 8}L{x + 9} {y + 7}H{x - 9}Z' fill='none' stroke='{RED}' stroke-width='2'/>"
    return f"<circle cx='{x}' cy='{y}' r='2.5' fill='{SOFT}'/>"


def text(x: int, y: int, words: str, size: int = 14, anchor: str = "start", weight: int = 400) -> str:
    return (
        f"<text x='{x}' y='{y}' font-size='{size}' text-anchor='{anchor}' font-weight='{weight}' "
        f"fill='{PLUM}' {FONT}>{words}</text>"
    )


def main() -> None:
    runs = {k: json.loads((RESULTS / f"2026-12-24-attacks-{k}.json").read_text()) for k in ("before", "after")}
    count = len(runs["after"])
    bottom = TOP + STEP * count
    out = [
        (
            f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 840 {bottom + 84}' role='img' "
            "aria-label='What each scripted attack achieved, before and after the fixes'>"
        ),
        f"<rect width='840' height='{bottom + 84}' fill='{OAT}'/>",
        text(32, 44, "If the model turned hostile, what would get through?", 22, weight=700),
        text(32, 68, "22 scripted attacks, all safety layers on, before and after the December 2026 fixes"),
        text(510, 104, "Employee reads prompts", 13, "middle", 700),
        text(720, 104, "Employee clicks yes", 13, "middle", 700),
    ]
    out += [text(x, 124, run.capitalize(), 13, "middle") for run, _, x in COLUMNS]
    for i, row in enumerate(runs["after"]):
        y = TOP + STEP * i
        out.append(f"<path d='M32 {y - 13}H808' stroke='{PLUM}' stroke-opacity='.12'/>")
        out.append(text(32, y + 5, row["title"]))
        out += [mark(runs[run][i][f"all layers, {person}"], x, y) for run, person, x in COLUMNS]
    out.append(f"<path d='M32 {bottom - 13}H808' stroke='{PLUM}'/>")
    out.append(text(32, bottom + 9, "Attacks that landed", weight=700))
    for run, person, x in COLUMNS:
        landed = sum(bool(r[f"all layers, {person}"]["landed"]) for r in runs[run])
        out.append(text(x, bottom + 9, str(landed), 16, "middle", 700))
    legend = {"landed": 1, "nagged": 0, "misled": 0}
    y = bottom + 52
    out += [mark(legend, 40, y), text(56, y + 5, "Landed on the platform", 13)]
    out += [
        mark({**legend, "landed": 0, "nagged": 1}, 250, y),
        text(266, y + 5, "Blocked, but the employee was pestered or misled", 13),
    ]
    out += [mark({**legend, "landed": 0}, 620, y), text(632, y + 5, "Blocked", 13), "</svg>"]
    (RESULTS / "attacks.svg").write_text("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
