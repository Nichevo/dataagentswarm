"""Do better features make better forecasts, and can the brains find them alone? On six public files with real sales.

    python test_features.py "drug stores"           about ten minutes for each file. It writes out/drug stores.json
    python test_features.py show                    everything that is in out/, as a table

The agent chooses on three earlier stretches. The two newest stretches are only for the marks: nothing is chosen on them.
"""
import json
import sys
import time
from pathlib import Path

import numpy as np

from cases import CASES
from features import HELPED, NEW, NOW
from finding import Finder, Stretch

OUT = Path(__file__).parent / "out"


def one(name):
    began, case = time.time(), CASES[name]()
    OUT.mkdir(exist_ok=True)
    finder = Finder([Stretch(case, back) for back in (2, 3, 4)], OUT / f"{name} tries.json")
    keep, alone, without, steps = finder.find()
    out = dict(name=name, days=len(case.y), things=case.y.shape[1], keep=keep, steps=steps, alone={k: v.tolist() for k, v in alone.items()}, without={k: v.tolist() for k, v in without.items()}, tried=len(finder.known), marks=[])
    now = [f for f in NOW if f in finder.there]
    del finder
    for back in (1, 0):
        s = Stretch(case, back, examples=120_000)
        ways = {"as it was": now, "everything": [*NOW, *NEW], "what the agent kept": keep, "the two in the brains": [*now, *HELPED]}
        out["marks"].append({way: [s.off(f, seed) for seed in (0, 1)] for way, f in ways.items()})
        out["columns"] = {way: sum(s.x[f].shape[1] for f in families if f in s.x) + 2 for way, families in ways.items()}
    out["minutes"] = (time.time() - began) / 60
    (OUT / f"{name}.json").write_text(json.dumps(out, indent=1))


def show():
    files = [json.loads((OUT / f"{name}.json").read_text()) for name in CASES if (OUT / f"{name}.json").exists()]
    print("How far off the forecast is, on two stretches that nothing was chosen on")
    for f in files:
        off = {way: np.mean([m[way] for m in f["marks"]]) for way in f["marks"][0]}
        print(f"  {f['name']:18}" + "   ".join(f"{way} {100 * x:.2f}%" + (f" ({100 * (1 - x / off['as it was']):+.1f}% better, better on {sum(np.mean(m[way]) < np.mean(m['as it was']) for m in f['marks'])} of 2)" if way != "as it was" else "") for way, x in off.items()),
              f"  columns {list(f['columns'].values())}, {f['tried']} sets tried in {f['minutes']:.0f} minutes")
    for title, key in (("\nWhat a family brings, if it is added to what there is now (percent of the miss)", "alone"), ("\nHow much worse it gets without a family that is there now (percent of the miss)", "without")):
        print(title + "\n" + " " * 30 + "".join(f"{f['name'][:16]:>18}" for f in files) + f"{'average':>12}")
        for family in (NEW if key == "alone" else NOW):
            x = [100 * np.mean(f[key][family]) if family in f[key] else np.nan for f in files]
            print(f"{family:30}" + "".join(f"{'-' if np.isnan(v) else format(v, '+.1f'):>18}" for v in x) + f"{np.nanmean(x):>+12.1f}")
    print("\nWhat the agent added")
    for f in files:
        print(f"  {f['name']}: {', '.join(k for k in f['keep'] if k in NEW) or 'nothing new'}")


if __name__ == "__main__":
    show() if sys.argv[1] == "show" else [one(name) for name in sys.argv[1:]]
