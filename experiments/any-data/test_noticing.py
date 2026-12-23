"""Hide the cause. Do the brains still see that something happened, and how well do they cope without it?

    python test_noticing.py --seeds 1 2 3 4 5

Every made-up business has one outside influence, such as promotions, the weather or school holidays. Each is
tried three ways:

    there      the file with the cause is there
    hidden     it is not
    listed     it is replaced by a short list, the way a person would write it down: from, until, what

A surprise is at the right time if the cause was stronger on those dates than on 4 out of 5 other stretches
of the same length, and pushed the same way. By luck that happens 1 time in 5.
"""
import argparse
import json
import re
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from answering import Forecaster
from businesses import BUSINESSES, TODAY
from connecting import Data, Number, connect
from noticing import unexplained
from reading import read, stages, yearly
from test_brains import after_today, disguise

warnings.filterwarnings("ignore")


def as_list(rows, kinds, column):
    """The same facts as (thing), from, until, what."""
    when, things = next(c for c, k in kinds.items() if k == "when"), [c for c, k in kinds.items() if k == "thing"]
    step, out = pd.Timedelta(days=np.median(np.diff(np.sort(rows[when].unique())) / np.timedelta64(1, "D"))), []
    for name, r in rows.groupby(things) if things else [((), rows)]:
        r = r[r[column] > 0].sort_values(when)
        for _, run in r.groupby(((r[when].diff() > step) | (r[column] != r[column].shift())).cumsum()):
            out.append((*name, run[when].iloc[0], run[when].iloc[-1] + step - pd.Timedelta(days=1), run[column].iloc[0]))
    short = pd.DataFrame(out, columns=[*things, "from", "until", column])
    if short[column].nunique() == 1:
        short = short.drop(columns=column).assign(what=column.replace("_", " "))
    return short.assign(**{c: short[c].dt.strftime("%d %b %Y") for c in ("from", "until")}).astype(str)


def at_the_right_time(surprise, cause, sign, span):
    step = float(np.median(np.diff(cause.index) / np.timedelta64(1, "D")))
    length = max(round(((surprise.last - surprise.first).days + span) / step), 1)
    runs = cause.rolling(length).mean() * sign
    runs = runs[[str(surprise.thing)]] if str(surprise.thing) in runs else runs.mean(axis=1).to_frame()
    end = min(cause.index.searchsorted(surprise.first + pd.Timedelta(days=length * step - 1), "right") - 1, len(cause) - 1)
    here, every = runs.iloc[end, 0], runs.to_numpy()[~np.isnan(runs.to_numpy())]
    share = ((every < here).mean() + (every <= here).mean()) / 2
    return bool((share if surprise.size > 0 else 1 - share) > .8)


def one(job):
    name, seed, way = job
    files, truth = BUSINESSES[name](np.random.default_rng(seed))
    (file, column), (about, number) = (x.split(" at ")[0].split(".") for x in next(t for t in truth if t[0] == "moves")[1:])
    rows, kinds = files[file]
    shown, key = disguise(files, np.random.default_rng([seed, 1]), "plain")
    if way != "there":
        shown = {k: v for k, v in shown.items() if key[k][0] != file}
    if way == "listed":
        if kinds[column] != "ahead" or len(set(kinds.values()) & {"amount", "level"}):
            return job, None
        shown["context"] = as_list(rows, kinds, column)
    tables, today = read(shown)
    data = Data(tables, today)
    found = connect(data)
    table = next(k for k in shown if key.get(k, [""])[0] == about)
    names = {c: hidden for hidden, c in key[table][1].items()}
    n = Number(table, names.get(number), stages(data.tables[table])[0], tuple(data.tables[table].columns("thing")))

    left = unexplained(data, found, n)
    when, things = next(c for c, k in kinds.items() if k == "when"), [c for c, k in kinds.items() if k == "thing"]
    cause = rows[rows[when] <= TODAY].pivot_table(column, when, things or (lambda _: 0), "sum").sort_index()
    cause.columns = [str(c) for c in cause.columns]
    cause = cause - yearly(cause.index, cause)
    y = data.wide(n, cause.index).sum(axis=1) if not things else data.wide(n, cause.index).T.groupby(level=-1).sum().T
    y = pd.DataFrame(y)
    y = y - yearly(y.index, y)
    sign = np.sign(np.corrcoef(cause.to_numpy().ravel(), y.to_numpy().ravel())[0, 1]) if y.shape == cause.shape else 1
    out = dict(surprises=len(left), first=min(len(left), 10), right=sum(at_the_right_time(s, cause, sign, data.tables[table].step or 7) for s in left[:10]))
    if number in names:
        ask, real = Forecaster(data, found), object.__new__(Data)
        real.tables, real.today, real.family = {k: t for k, t in data.tables.items() if k in key}, today, data.family
        named = {hidden: c for _, names, _ in key.values() for hidden, c in names.items()} | {hidden: k for hidden, (k, *_) in key.items()}
        out |= dict(tool=re.sub(r"\w+", lambda w: named.get(w[0], w[0]), ask.pick(n)), miss=ask.mark(after_today(files, key, real), n, ask.answer(data, n))[0])
    return job, out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1])
    parser.add_argument("--businesses", nargs="+", default=list(BUSINESSES))
    parser.add_argument("--save", type=Path, help="file to write the results to")
    args = parser.parse_args()
    results = {}
    with ProcessPoolExecutor(4) as pool:
        for (name, seed, way), r in pool.map(one, [(b, s, w) for b in args.businesses for s in args.seeds for w in ("there", "hidden", "listed")]):
            results.setdefault(name, {}).setdefault(way, {})[f"seed-{seed}"] = r
    if args.save:
        args.save.write_text(json.dumps(json.loads(json.dumps(results, default=float), parse_float=lambda v: round(float(v), 4)), indent=1) + "\n")
    print(f"{'':10s} {'surprises: hidden':>18s} {'there':>6s}   {'first ones at the right time':>28s}   {'miss: hidden':>12s} {'listed':>7s} {'there':>6s}")
    for name, ways in results.items():
        get = lambda way, what: [r[what] for r in ways[way].values() if r and what in r]
        miss = lambda way: f"{100 * np.mean(get(way, 'miss')):.1f}%" if get(way, "miss") else ""
        print(f"{name:10s} {sum(get('hidden', 'surprises')):18d} {sum(get('there', 'surprises')):6d}   "
              f"{sum(get('hidden', 'right')):>21d} of {sum(get('hidden', 'first')):3d}   {miss('hidden'):>12s} {miss('listed'):>7s} {miss('there'):>6s}")


if __name__ == "__main__":
    main()
