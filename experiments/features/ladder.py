"""What does LightGBM gain, step by step, from features made out of the dates and the past? On the same six public files.

    python ladder.py "drug stores"          one to three minutes for each file. It writes out/ladder <name>.json
    python ladder.py show

It starts with what stands in the file, such as promotions and holidays, and how much each thing sold lately. Then come the features that somebody has to make.
Only the two newest stretches are used, and nothing is chosen on them.
"""
import json
import sys

import numpy as np

import finding
from cases import CASES
from trends import GROWS, OUT, SEASON, SMOOTH, Trends, off

STEPS = {"only what the file says": ("known ahead",), "and the date": ("the calendar",), "and the past": ("recent averages", "how regular", "same weekday", "its groups", "a year ago"),
         "and near a promotion or holiday": ("before and after", "its own answer"), "and growth, and the season ahead": (GROWS, SEASON, SMOOTH)}


def one(name):
    finding.Features, case, marks = Trends, CASES[name](), {step: [] for step in STEPS}
    for back in (1, 0):
        s, use = finding.Stretch(case, back, examples=finding.EXAMPLES), ()
        for step, more in STEPS.items():
            use += more
            marks[step].append(off(s, use, (), 0, before=()))
        print(name, back, {k: f"{v[-1]:.4f}" for k, v in marks.items()}, flush=True)
    OUT.mkdir(exist_ok=True)
    (OUT / f"ladder {name}.json").write_text(json.dumps(dict(name=name, marks=marks), indent=1))


def show():
    files = [json.loads(f.read_text()) for f in sorted(OUT.glob("ladder *.json"))]
    print("How far off the model is, on the two newest stretches\n" + " " * 34 + "".join(f"{f['name']:>18}" for f in files))
    for step in STEPS:
        print(f"{step:34}" + "".join(f"{100 * np.mean(f['marks'][step]):>17.1f}%" for f in files))


if __name__ == "__main__":
    show() if sys.argv[1] == "show" else [one(name) for name in sys.argv[1:]]
