"""Memory: keeps what was learned, with a score for each line. Nobody has to look after it.

Reads   beliefs, examined, columns, connections, chosen, waits
Writes  memory, removed
Cares   that a person always wins

    column      what a column is: an amount, a level, or something known in advance
    link        which numbers go together, and how
    method      which method has the job for a number, and how far off it expects to be
    time        which way tells best how long something takes

Every line has a `y` or an `n` for each time it was put to the test, the newest last, and newer tests count for more. In the column `yours` a person can write what is right,
or "no" if a line is wrong. A line that somebody takes out stays away, as long as it is in removed.csv.
"""
import numpy as np
import pandas as pd

FADES = .8                                      # every test counts a fifth less than the one after it
LONG = 20                                       # tests that are kept


def score(tests):
    weights = FADES ** np.arange(len(tests))[::-1]
    return (1 + sum(weights[[t == "y" for t in tests]])) / (2 + weights.sum())


def work(run):
    old, held = run.read("beliefs"), {(e.kind, e.about, e.says): e.held for e in run.read("examined").itertuples()}
    out = {(b.kind, b.about, b.says if b.kind == "link" else ""): b._asdict() for b in old.itertuples(index=False)}
    for b in out.values():
        if (test := held.get((b["kind"], b["about"], b["says"]))) and b["yours"] != "no":
            b["tests"] = (b["tests"] + test[0])[-LONG:]
    removed = run.taken_out()
    for kind, about, says, expects, looked in now(run):
        key = kind, about, says if kind == "link" else ""
        if (kind, about, says) in removed:
            continue
        b = out.get(key)
        if b is None or b["says"] != says and not b["yours"]:                   # something new starts with a clean sheet
            out[key] = dict(kind=kind, about=about, says=says, expects=expects, tests="yy", since=run.today, checked=run.today, yours="")
        elif looked:
            b |= dict(expects=expects, checked=run.today)
    files = set(run.names())
    lines = [b | dict(score=round(score(b["tests"]), 2)) for b in out.values() if any(b["about"].startswith(f + ".") for f in files) or b["yours"]]
    order = {"column": 0, "link": 1, "time": 2, "method": 3}
    run.write("memory", pd.DataFrame(sorted(lines, key=lambda b: (order.get(b["kind"], 9), b["about"]))))
    run.write("removed", sorted(removed))


def now(run):
    """Everything that this run found out: kind, about, what it says, how far off it expects to be, and whether everything was looked at again."""
    for r in run.read("columns").itertuples():
        if (r.kind in ("amount", "level", "ahead") and r.sure == "yes" or r.kind == "state"):
            yield "column", f"{r.file}.{r.column}", r.kind, np.nan, True
    for r in run.read("connections").itertuples():
        yield "link", r.number, f"{r.kind}: {r.other}", np.nan, True
    for r in run.read("waits").itertuples():
        yield "time", f"{r.file}.{r.to}", r.method, r.off, True
    for r in run.read("chosen").itertuples():
        if r.days:
            yield "method", r.number, r.method, r.miss, r.why != "it already had the job"
