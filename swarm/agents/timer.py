"""Timer: how long does it take?

Reads   tables, columns, things, and every file with rows that start and end
Writes  waits, waits_by_group, when each open row is expected, and which ones will probably never come
Cares   about what is still open, and not only about what is already done

It tries a few ways to tell when something will be done: the promised date, the usual time, and stage by stage, each also for every supplier, item or whatever is on the rows.
Every way is tried on ten earlier months, with everything after that day hidden. The simplest one gets the job, unless another one clearly does better.
"""
import numpy as np
import pandas as pd

from ..tools.dates import MONTH
from ..tools.lasting import PROMISE, USUAL, given_up, ways
from ..tools.scores import pick, promise

EARLIER = range(1, 11)                          # months back
LEAST = 20                                      # rows that had finished by then. With fewer, there is too little to learn from
MANY = 200                                      # groups


def work(run):
    waits, groups, ahead, gone = [], [], [], []
    had = {b.about: b.yours or b.says for b in run.read("beliefs").itertuples() if b.kind == "time" and b.yours != "no"}           # the way that had the job in earlier runs
    for name, to in [(t.name, to) for t in map(run.table, run.names()) if t.shape == "events" for to in t.stages()[1:]]:
        t = run.table(name)
        took = (t.rows[to] - t.rows[t.stages()[0]]).dt.days
        if took.notna().sum() < LEAST:
            continue
        waits.append(choose(run, t, to, took, had.get(f"{name}.{to}")))
        groups += by_group(run, t, to, took)
        never = given_up(run, t, to)
        ahead += still_open(run, t, to, waits[-1][3], never)
        gone += [(name, to, row, *why) for row, why in never.items()]
    run.write("waits", waits)
    run.write("waits_by_group", groups)
    run.write("expected", ahead)
    run.write("given_up", gone)


def choose(run, t, to, took, had):
    every, marks = ways(run, t.name, to), {}

    def earlier(back):
        day = run.today - pd.Timedelta(days=MONTH * back)
        past = run.at(day).table(t.name).rows
        if past[to].notna().sum() < LEAST:
            return None
        real = (t.rows.loc[past.index, to] - day).dt.days.to_numpy(float)
        off = {way: (np.maximum(ask(day), 1) - real)[past[to].isna().to_numpy()] for way, ask in every.items()}
        return {way: (np.abs(x).mean(), x.mean()) for way, x in ((way, x[~np.isnan(x)]) for way, x in off.items()) if len(x)}
    for found in run.share(f"{t.name} {to}", EARLIER, earlier):
        if found is None:
            break
        for way, mark in found.items():
            marks.setdefault(way, []).append(mark)
    way = pick(marks, had) if marks else next(iter(every))
    due = t.columns("ahead")
    late = float((t.rows[to] > t.rows[due[0]])[t.rows[to].notna()].tail(500).mean()) if due and to == t.stages()[-1] else np.nan
    return t.name, t.stages()[0], to, way, float(took.dropna().tail(500).median()), late, promise(marks) if marks else np.nan, int(t.rows[to].isna().sum())


def still_open(run, t, to, way, never):
    """When each row that is not there yet should be, next to what was promised."""
    every = ways(run, t.name, to)
    left = np.maximum(every.get(way, every[USUAL])(run.today), 1)
    left[t.rows.index.isin(list(never))] = np.nan
    rows, due = t.rows[~np.isnan(left)], next((c for c in t.columns("ahead") if PROMISE in every), None)
    things = [", ".join(map(str, x)) for x in rows[t.columns("thing")].astype(object).fillna("").to_numpy()]
    return list(zip([t.name] * len(rows), [to] * len(rows), rows.index, things, rows[t.stages()[0]], rows[due] if due else [pd.NaT] * len(rows), run.today + pd.to_timedelta(np.round(left[~np.isnan(left)]), unit="D")))


def by_group(run, t, to, took):
    """How long it took in the last half year, and in the half year before that."""
    began, half, out = t.rows[to], pd.Timedelta(days=182), []
    for c in t.columns("thing"):
        if not 1 < t.rows[c].nunique() <= MANY:
            continue
        now, was = (took[(began > run.today - half * k) & (began <= run.today - half * (k - 1))].groupby(t.rows[c].astype(object)) for k in (1, 2))
        table = pd.DataFrame(dict(now=now.median(), was=was.median(), many=now.count()))
        out += [(t.name, to, c, group, r.now, r.was, r.many) for group, r in table.iterrows() if r.many >= 5]
    return out
