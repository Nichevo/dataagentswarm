"""Stock watcher: one list of what runs out in the next four weeks, so that no two pages say something else.

Reads   short (what the Planner says), reading, the forecast of every stock, and what the same method said on earlier days
Writes  runs_out: what should run out, how likely that is, when, and who says so
Cares   that a warning comes true. A forecast that was often wrong about this on earlier days has less to say now

    the plan                    plays the next weeks many times, with what is on its way. It has the last word if there is a network
    the forecast of a stock     knows the habits of each store, and sees some that the plan does not
    stock next to sales         for a stock that no file says more about than how much there is today
"""
import numpy as np
import pandas as pd

from ..tools.dates import DAY, ends
from ..tools.layouts import figure
from ..tools.network import index_of
from ..tools.words import a_list, percent

EMPTY, SOON = .02, 28                           # a stock has run out below this share of its average, and how many days ahead are looked at
LIKELY = .3                                     # what is less likely is not in the list


def work(run):
    reading = {r.what: (r.file, r.column) for r in run.read("reading").itertuples()}
    rows, failed = [], []
    levels = list(run.numbers("level"))
    about = {(n.table, n.column): sorted(run.family(n.table, c) for c in n.things) for n in levels}
    main = about.get(reading.get("stock"))
    levels = [n for n in levels if (n.table, n.column) == reading.get("stock") or about[n.table, n.column] != main or run.forecast(str(n)) is not None]       # not the stock of the network once more
    for n in levels:
        try:
            if n.things and not n.events:
                rows += watch(run, n, reading)
        except Exception as error:              # one stock that goes wrong is no reason to say nothing about the others
            failed.append(error)
    run.write("runs_out", sorted(rows, key=lambda r: (-np.nan_to_num(r[4]), r[5])))
    if failed and not rows:
        raise failed[0]


def watch(run, n, reading):
    """Everything in one stock that should run out: number, thing, item, place, chance, day, stock, on the way, pieces that will be missed, and why."""
    y, ahead = run.history(n), run.forecast(str(n))
    now, name = run.wide(n).ffill().iloc[-1], lambda thing: ", ".join(map(str, thing)) if isinstance(thing, tuple) else str(thing)
    if now.min() < 0 or len(y) and y.min().min() < 0:
        return []
    said = empty_soon(y, ahead, run.today) if ahead is not None and len(y) else sold_out(run, n, now)
    plan, cells = {}, {}
    if reading.get("stock") == (n.table, n.column):
        cells = dict(zip(now.index, index_of(run, n, now.index, reading["item"][1], reading.get("place", ("", ""))[1])))
        plan = {(r.item, r.place): r for r in run.read("short").itertuples()}
    right, of = came_true(run, n) if ahead is not None and said else (0, 0)
    trust, rows = (right + 1) / (of + 2), []
    for thing in now.index:
        day, r, why = said.get(thing), plan.get(cells.get(thing)), []
        chance = max(trust if day is not None and ahead is not None else 0, r.soon if r else 0)
        if now[thing] <= (EMPTY * y[thing].mean() if thing in y else 0) or day is None and chance < LIKELY:
            continue
        if r and r.soon >= .05:
            why.append(f"it happens in {percent(r.soon)} of the futures that were played")
        if day is not None and ahead is not None:
            why.append("the forecast of the stock itself says so" + (f", and on earlier days that came true {right} of {of} times" if of else ""))
        elif day is not None:
            why.append("that much should be sold by then. What is still on its way is not counted")
            chance = np.nan
        item, place = cells.get(thing, ("", ""))
        rows.append((str(n), name(thing), item, place, chance, r.week if r and (day is None or r.week <= run.today + SOON * DAY) else day, now[thing], r.coming if r else np.nan, r.pieces if r else np.nan, "; ".join(why)))
    return rows


def empty_soon(y, ahead, today):
    """Which things are not empty yet, and should be within four weeks: {thing: day}."""
    y, soon = y.reindex(columns=ahead.columns), ahead[(ahead.index > today) & (ahead.index <= today + SOON * DAY)] if len(ahead) else ahead
    if not len(soon) or not len(y):
        return {}
    line = EMPTY * y.mean()
    empty = ((soon <= line) & (y.iloc[-1] > line)).to_numpy()
    return {soon.columns[k]: soon.index[empty[:, k].argmax()] for k in np.flatnonzero(empty.any(axis=0))}


def came_true(run, n):
    """On earlier days, how often did this forecast say that something would run out, and how often did it? With everything after that day hidden from it, as the Judge does."""
    y, right, of = run.history(n), 0, 0
    method, marks = run.read("chosen").set_index("number").method[str(n)], run.read("marks")
    for day in marks.day[(marks.number == str(n)) & (marks.method == method) & (marks.quick == "no")].unique():
        file = run.try_file(str(n), method, day)
        if not file.exists():
            continue
        past, later = y[y.index <= day], y[(y.index > day) & (y.index <= day + SOON * DAY)]
        said = empty_soon(past, pd.read_pickle(file), day)
        line = EMPTY * past.mean()
        of += len(said)
        right += sum(bool((later[thing] <= line[thing]).any()) for thing in said)
    return right, of


def sold_out(run, n, now):
    """The same for a stock that is only known for today: when will more be sold than there is? {thing: day}"""
    family = lambda n: [run.family(n.table, c) for c in n.things]
    uses = [m for m in run.numbers("amount") if not m.events and sorted(family(m)) == sorted(family(n)) and run.forecast(str(m)) is not None]
    uses = uses if len(uses) == 1 else [m for m in uses if (figure(m.column) or figure(m.table)) == "sales"]
    if len(uses) != 1:
        if uses:
            run.ask("Stock watcher", n.table, f"What is taken from {n.table}? It could be {a_list(map(str, uses))}. Until you say so, nobody looks at when it runs out.")
        return {}
    ahead, order = run.forecast(str(uses[0])), [family(uses[0]).index(f) for f in family(n)]
    end = ends(ahead.index, run.step(uses[0]))
    total, at, out = ahead.cumsum(), {(tuple(np.array(c, object)[order]) if isinstance(c, tuple) else c): c for c in ahead.columns}, {}
    for thing, there in now[now > 0].items():
        if thing in at:
            gone = np.flatnonzero(total[at[thing]].to_numpy() >= there)
            if len(gone) and end[gone[0]] <= run.today + (SOON + run.step(uses[0])) * DAY:
                out[thing] = ahead.index[gone[0]]
    return {thing: day for thing, day in out.items() if day <= run.today + SOON * DAY}
