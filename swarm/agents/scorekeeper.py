"""Scorekeeper: did it come true?

Reads   what earlier runs wrote down (told, slices, runs_out, too_much), and what the files say now about the same dates
Writes  told: what this run says about every date to come, for a later run to look back on. came_true: what earlier runs said, next to what came
Cares   about holding the swarm to what it really told you, and not to what it would say with what it knows now

The Judge tries methods on earlier days of the files of today. This is something else: the forecast that was on your page, perhaps with what you asked to change in it, next to what the
files say since. It stands next to the simplest rule, the same as the weeks before, because being close is only worth something if that rule was further off.

    forecast    every number, as a total and thing by thing, over the dates that are known by now
    ran out     the things that should run out within four weeks: how many did, and how many ran out that were not in the list
    too much    the things that were called too much: of how many was less sold than there was, once the weeks of the forecast have passed
"""
import numpy as np
import pandas as pd

from ..tools.dates import DAY, ends
from ..tools.folder import at_once, slug
from ..tools.wanted import added_up

EMPTY, SOON, SHOULD = .02, 28, .5               # as the Stock watcher and the Adviser have them: what empty is, how far ahead a warning looks, and how likely it has to be
LATELY = 91                                     # days. The simplest rule is the average of these
RUNS = 26                                       # earlier runs that are looked back on


def work(run):
    keep(run)
    rows, olds = [], {}
    for old in run.earlier_runs():              # the newest one of each day
        day = old.about("today")
        if day and pd.Timestamp(day) < run.today and len(old.read("told")):
            olds.setdefault(pd.Timestamp(day), old)
    for day, old in list(olds.items())[:RUNS]:
        for look in (forecasts, ran_out, too_much):
            try:
                rows += look(run, old, day)
            except Exception:                   # one run that cannot be read again is no reason to say nothing about the others
                pass
    done = {(r[0], r[1], r[2]) for r in rows}
    last = next((r.read("came_true") for r in run.earlier_runs() if len(r.read("came_true"))), None)
    rows += [tuple(r) for r in last.itertuples(index=False) if (r.kind, r.day, r.number) not in done] if last is not None else []         # what was looked back on before, and is not kept any more
    run.write("came_true", sorted(rows, key=lambda r: (-pd.Timestamp(r[1]).value, r[0], r[2])))


def keep(run):
    """Writes down the forecast of every number as it is now, with what a person wanted different about it."""
    rows = []
    (run.folder / "told").mkdir(exist_ok=True)
    for number in run.read("chosen").number:
        ahead = run.forecast(number)
        if ahead is not None and len(ahead):
            with at_once(run.folder / "told" / f"{slug(number)}.quick") as part:
                ahead[ahead.index > run.today].astype("float32").to_pickle(part)
            rows.append((number, f"told/{slug(number)}.quick"))
    run.write("told", rows)


def name(thing):
    return ", ".join(map(str, thing)) if isinstance(thing, tuple) else str(thing)


def forecasts(run, old, day):
    """Each number that was forecast then and is still there: what was said about the dates that are known by now, what came, and how far off it was thing by thing, next to the simplest rule."""
    rows, ranges = [], old.read("slices").query("by == ''").set_index("number")
    for r in old.read("told").itertuples():
        if r.number not in set(run.read("numbers").number) or not (old.folder / r.file).exists():
            continue
        n = run.number(r.number)
        then, y, step, level = pd.read_pickle(old.folder / r.file).astype(float), run.history(n), run.step(n), run.is_level(n)
        dates, things = then.index[(ends(then.index, step) <= run.today) & then.index.isin(y.index)], then.columns.intersection(y.columns)
        if not len(dates) or not len(things):
            continue
        add = (lambda x: x.mean()) if level else (lambda x: x.sum())
        said, real, before = add(then.loc[dates, things]), add(y.loc[dates, things]), y.loc[y.index <= day, things]
        simple = before.iloc[-1] if level else before[before.index > day - LATELY * DAY].mean() * len(dates)
        off = lambda x: (x - real).abs().sum() / max(real.abs().sum(), 1e-9)
        whole = len(dates) == len(then)
        low, high = ranges.loc[r.number, ["low", "high"]] if whole and r.number in ranges.index and len(things) == then.shape[1] else (np.nan, np.nan)
        rows.append(("forecast", day, r.number, (ends(dates, step)[-1] - day).days, "yes" if whole else "no", said.sum(), real.sum(), low, high, off(said), off(simple), np.nan, np.nan, np.nan))
    return rows


def ran_out(run, old, day):
    """The warnings of then: how many of those things ran out within four weeks, and how many things ran out in all."""
    rows, soon, known = [], old.read("runs_out"), set(run.read("numbers").number)
    for number, some in soon[~(soon.chance < SHOULD) & soon.number.isin(known)].groupby("number"):
        y = run.history(run.number(number))
        past, later = y[y.index <= day], y[(y.index > day) & (y.index <= day + SOON * DAY)]
        if not len(past) or not len(later):
            continue
        line = EMPTY * past.mean()
        empty, listed = ((later <= line).any() & (past.iloc[-1] > line)).to_numpy(), pd.Index(map(name, y.columns)).isin(some.thing)
        whole = run.today >= day + SOON * DAY
        rows.append(("ran out", day, number, min(SOON, (run.today - day).days), "yes" if whole else "no", np.nan, np.nan, np.nan, np.nan, np.nan, np.nan, (empty & listed).sum(), listed.sum(), empty.sum()))
    return rows


def too_much(run, old, day):
    """The stock that was called too much: of how many things was less sold than there was, in the weeks that the forecast covered? And how many pieces were said to be left, next to how many were."""
    rows, last = [], day + old.ahead * DAY
    if run.today < last:
        return []
    known = set(run.read("numbers").number)
    for (number, taken, columns), some in old.read("too_much").groupby(["number", "taken", "by"]):
        if not {number, *taken.split("|")} <= known:             # a file that is not there any more
            continue
        n = run.number(number)
        like = [run.family(n.table, c) for c in columns.split("|")]
        sold = sum(added_up(run, m, run.history(m).loc[lambda y: (y.index > day) & (y.index <= last)], like).sum() for m in map(run.number, taken.split("|")))
        sold = pd.Series(sold.to_numpy(), map(name, sold.index)).reindex(some.thing).fillna(0).to_numpy()
        there = (some.stock + some.coming.fillna(0)).to_numpy()
        rows.append(("too much", day, number, old.ahead, "yes", some.left.sum(), np.clip(there - sold, 0, None).sum(), np.nan, np.nan, np.nan, np.nan, (sold < there).sum(), len(some), np.nan))
    return rows
