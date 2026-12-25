"""Examiner: does what was learned still hold, now that there is more data?

Reads   beliefs, columns, connections, waits, and what the run before this one forecast
Writes  examined, and the connections that are believed although they did not show this time
Cares   about the new rows only, as a belief already did well on the old ones

It only says what held and what did not. The Memory keeps the score.
"""
import numpy as np

from ..tools.dates import ends
from ..tools.scores import mark

KEEP = .5                                       # a link with at least this score is still used if the Connector misses it once


def work(run):
    before, beliefs, out = run.before(), run.read("beliefs"), []
    if before is None or not len(beliefs):
        return
    columns = {f"{r.file}.{r.column}": r.kind for r in run.read("columns").itertuples()}
    links = {(c.number, f"{c.kind}: {c.other}") for c in run.read("connections").itertuples()}
    files, missing = set(run.names()), []
    for b in beliefs.itertuples():
        if b.kind == "column" and b.about in columns:
            out.append((b.kind, b.about, b.says, "yes" if columns[b.about] == b.says else "no", f"now it looks like {columns[b.about]}"))
        elif b.kind == "link" and any(b.about.startswith(f + ".") for f in files):
            held = (b.about, b.says) in links
            out.append((b.kind, b.about, b.says, "yes" if held else "no", ""))
            if not held and b.yours != "no" and (b.yours or b.score >= KEEP):
                missing.append((b.about, b.says))
        elif b.kind == "method":
            try:
                held = on_new_rows(run, before, b)
            except Exception:                   # a number that is not there any more, or has other things in it
                held = None
            if held is not None:
                out.append((b.kind, b.about, b.says, *held))
    run.write("examined", out)
    old = before.read("connections")
    still = [r for r in old.itertuples(index=False) if (r.number, f"{r.kind}: {r.other}") in missing and columns_there(r, columns, files)]
    if still:
        run.write("connections", [tuple(r) for r in still], "remembered")


def columns_there(link, columns, files):
    """Are both sides of a link still in the files?"""
    there = lambda name: name.split(" by ")[0] in columns or any(name.startswith(f"{f}.count by ") for f in files)
    return there(link.number) and there(link.other)


def on_new_rows(run, before, belief):
    """Was the method better than the simplest one, on what has come in since? None if there is nothing new to tell by."""
    n, said = run.number(belief.about), before.forecast(belief.about)
    if said is None:
        return None
    y = run.wide(n, said.index).fillna(0) if n.events else run.wide(n)
    said = said[np.asarray(ends(said.index, run.step(n)) <= run.today)]
    came = y.reindex(index=said.index, columns=said.columns)
    if not len(said) or not came.notna().any().any():
        return None
    old = before.history(before.number(belief.about)).reindex(columns=said.columns)
    level, simple = run.is_level(n), said * 0 + (old.iloc[-1] if run.is_level(n) else old.tail(8).mean()).fillna(0)
    miss, plain = (mark(x, came, level, run.step(n))[0] for x in (said, simple))
    if abs(miss - plain) < .02 * max(miss, plain, 1e-9):
        return None                             # these rows cannot tell
    return ("yes" if miss < plain else "no"), f"{miss:.4f}|{plain:.4f}|{belief.expects:.4f}"
