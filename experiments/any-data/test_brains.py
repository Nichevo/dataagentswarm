"""How well do the brains cope with files they are told nothing about?

    python test_brains.py --seeds 1 2 3 4 5

Five made-up businesses, each tried in four ways:

    plain      file and column names hidden, rows and columns shuffled, dates written in different ways
    messy      also wide tables with dates or things as headings, a file split by year, total rows,
               row numbers, notes, an empty column, and commas in large numbers
    short      as plain, but with only the last six months of history
    one less   each file taken away in turn

The brains only see what would be in the files today. They are marked on the 12 weeks after that.
"""
import argparse
import json
import re
import warnings
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from answering import AHEAD, Forecaster, how_long, late_by, stages
from businesses import BUSINESSES, KEPT_BACK, TODAY
from connecting import Data, connect
from reading import read

warnings.filterwarnings("ignore")
READS_AS = dict(start="when", stage="when", end="when", due="ahead", id="ignore")
WRITTEN = ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d %b %Y")


def visible(rows, kinds):
    """What would be in the file today."""
    rows, of = rows.copy(), lambda *k: [c for c, kind in kinds.items() if kind in k]
    if when := of("when"):
        dates = pd.DatetimeIndex(np.sort(rows[when[0]].unique()))
        done = rows[when[0]] <= dates[dates <= TODAY + pd.Timedelta(days=1)][-2 if dates[dates <= TODAY + pd.Timedelta(days=1)][-1] > TODAY else -1]
        if len(dates) < 60:                                     # months: the current one is not finished
            done = rows[when[0]] < TODAY.replace(day=1)
        rows[of("amount", "level")] = rows[of("amount", "level")].astype(float).where(done)
        return rows if of("ahead") else rows[done]
    if real := of("start", "stage", "end"):
        rows = rows[rows[real[0]] <= TODAY]
        rows[real] = rows[real].where(rows[real] <= TODAY)
    return rows


def last_months(rows, kinds, days=182):
    first = next((c for c, k in kinds.items() if k in ("when", "start")), None)
    return rows if first is None else rows[rows[first] > TODAY - pd.Timedelta(days=days)]


def disguise(files, rng, way):
    """Text files with nothing but values to go by. Also returns what each hidden name stands for."""
    messy = way == "messy"
    code = lambda: "".join(rng.choice(list("abcdefghjkmnpqrstuvwxyz"), 6))
    shown, key = {}, {}
    only = lambda name, kind: [c for c, k in files[name][1].items() if k == kind]
    numbers = lambda name: only(name, "amount") + only(name, "level") + only(name, "ahead")
    series = [n for n, (rows, kinds) in files.items() if "when" in kinds.values()]
    shared = lambda n: sum(set(files[n][0][only(n, "thing")[0]].astype(str)) <= set(files[m][0][c].astype(str)) for m in files if m != n for c in only(m, "thing")) > 0
    wide_dates = rng.choice([n for n in series if len(numbers(n)) == 1 and only(n, "thing") and files[n][0][only(n, "when")[0]].nunique() < 200]) if messy else None
    wide_things = rng.choice([n for n in series if len(numbers(n)) == 1 and len(only(n, "thing")) == 1 and shared(n) and n != wide_dates]) if messy else None
    rest = [n for n in series if n not in (wide_dates, wide_things) and only(n, "thing")]
    split, totals = rng.choice(rest, 2, replace=False) if messy else (None, None)

    for name, (rows, kinds) in files.items():
        rows = visible(rows, kinds)
        if way == "short":
            rows = last_months(rows, kinds)
        rows = rows.sample(frac=1, random_state=int(rng.integers(10 ** 6)))[list(rng.permutation(rows.columns))]
        if name == totals:
            thing = rng.choice(only(name, "thing"))
            by = [c for c in only(name, "when") + only(name, "thing") if c != thing]
            rows = pd.concat([rows, rows.groupby(by)[numbers(name)].sum(min_count=1).reset_index().assign(**{thing: "Total"})])
        form, order = str(rng.choice(WRITTEN)), rows.index.to_numpy()
        text = pd.DataFrame(index=rows.index)
        for c in rows:
            if pd.api.types.is_datetime64_any_dtype(rows[c]):
                text[c] = rows[c].dt.strftime(form)
            elif messy and kinds[c] in ("amount", "level", "ahead", "fixed", "moved"):
                text[c] = rows[c].map(lambda v: "" if pd.isna(v) else f"{v:,.10g}")
            else:
                text[c] = rows[c].map(lambda v: "" if pd.isna(v) else f"{v:.10g}" if isinstance(v, float) else str(v))
        hidden = {c: code() for c in text}
        if name in (wide_dates, wide_things):
            heading = only(name, "when" if name == wide_dates else "thing")[0]
            number, sides = numbers(name)[0], [c for c in text if c != heading and c != numbers(name)[0]]
            text = text.pivot(index=sides, columns=heading, values=number).reset_index()
            text.columns.name = None
            hidden = {c: hidden[c] for c in sides} | {heading: "(heading)", number: "(value)"}
        text = text.rename(columns=hidden)
        if messy:
            n = len(text)
            extra = {code(): np.arange(1, n + 1), code(): "", code(): [f"checked by {code()} on {code()} line" for _ in range(n)]}
            text = text.assign(**extra)[list(rng.permutation(list(text.columns) + list(extra)))]
        parts = [text]
        if name == split:
            year = pd.to_datetime(rows[only(name, "when")[0]]).dt.year.to_numpy()
            parts = [text[year == y] for y in np.unique(year)]
        for part in parts:
            label = code()
            shown[label] = part.reset_index(drop=True)
            key[label] = name, {v: k for k, v in hidden.items()}, order
    return shown, key


def after_today(files, key, data):
    """The same tables with the next 12 weeks filled in, to mark the answers."""
    tables = {}
    for t in data.tables.values():
        name, names, order = key[t.name]
        rows = files[name][0].rename(columns={v: k for k, v in names.items()})
        if t.shape == "events":
            rows = rows.loc[order].reset_index(drop=True)
        tables[t.name] = replace(t, rows=rows.assign(**{c: rows[c].astype(str) for c in t.columns("thing")}))
    full = object.__new__(Data)
    full.tables, full.today, full.family = tables, data.today + pd.Timedelta(days=AHEAD), data.family
    return full


def marked(files, truth, shown, key):
    tables, today = read(shown)
    data = Data(tables, today)
    found = connect(data)
    real = lambda n: f"{key[n.table][0]}.{key[n.table][1].get(n.column, 'count')}"
    named = {hidden: c for _, names, _ in key.values() for hidden, c in names.items()} | {hidden: name for hidden, (name, *_) in key.items()}
    plain = lambda tool: re.sub(r"\w+", lambda w: named.get(w[0], w[0]), tool)
    at = lambda n: real(n) + (f" at {key[n.table][1][n.when]}" if len(stages(data.tables[n.table])) > 1 else "")

    wrong, asked, columns = [], [], 0
    for t in tables:
        name, names, _ = key[t.name]
        for hidden, c in names.items():
            want = READS_AS.get(files[name][1][c], files[name][1][c])
            got = t.kind.get(hidden, "ignore")
            columns += 1
            if hidden in t.unsure:
                asked.append(f"{name}.{c}")
            elif got != want and not (want == "moved" and got in ("amount", "fixed")):
                wrong.append(f"{name}.{c}: {got}, not {want}")

    here = {key[t.name][0] for t in tables}
    base = lambda text: text.split(" by ")[0]
    claims = {("in and out", real(level), *sorted(at(n) for n, _ in flows)) for level, (flows, _) in found["balance"].items()}
    claims |= {("goes into", real(x), real(y)) for y, (x, _) in found["mix"].items()}
    claims |= {("plan for", real(p), real(y)) for y, p in found["plan"].items()}
    drivers = {(real(d), at(y)) for y, ds in found["driver"].items() for _, _, d in ds}
    known = [t for t in truth if all(base(x).split(".")[0] in here for x in t[1:])]
    right = {(t[0], t[1], *sorted(map(base, t[2:]))) if t[0] == "in and out" else t for t in known if t[0] != "moves"}
    movers = {t[1] for t in truth if t[0] == "moves"}
    missed = sorted(right - claims) + [t for t in known if t[0] == "moves" and t[1:] not in drivers]
    false = sorted(claims - right) + sorted({d for d, _ in drivers} - movers)

    full, ask, nexts, waits = after_today(files, key, data), Forecaster(data, found), {}, {}
    for n in data.numbers("amount", "level"):
        tools = ask.tools(data, n, ask.dates(data, n))
        simple = next(iter(tools))
        nexts[real(n)] = dict(tool=plain(ask.pick(n)), miss=ask.miss(full, n, tools[ask.pick(n)]()), simple=ask.miss(full, n, tools[simple]()))
    for t in tables:
        if t.shape == "events" and len(stages(t)) > 1:
            tool, tools, now = how_long(data, t.name)
            off = {k: late_by(full.tables[t.name], now, today, v(now, today)).mean() for k, v in tools.items()}
            waits[key[t.name][0]] = dict(tool=plain(tool), days_off=off[tool], promised=off.get("the promised date"), usual=off["usual time"])
    return dict(columns=columns, wrong=wrong, asked=asked, connections=len(known), missed=[" ".join(m) for m in missed],
                false=[f if isinstance(f, str) else " ".join(f) for f in false], next=nexts, wait=waits)


def one(job):
    name, seed, way = job
    files, truth = BUSINESSES[name](np.random.default_rng(seed))
    rng = np.random.default_rng([seed, 1])
    if way != "one less":
        return job, marked(files, truth, *disguise(files, rng, way))
    shown, key = disguise(files, rng, way)
    return job, {key[gone][0]: marked(files, truth, {k: v for k, v in shown.items() if k != gone}, key) for gone in shown}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1])
    parser.add_argument("--businesses", nargs="+", default=list(BUSINESSES))
    parser.add_argument("--ways", nargs="+", default=["plain", "messy", "short", "one less"])
    parser.add_argument("--save", type=Path, help="file to write the results to")
    args = parser.parse_args()
    jobs = [(name, seed, way) for way in args.ways for name in args.businesses for seed in args.seeds]
    results = {}
    with ProcessPoolExecutor(4) as pool:
        for (name, seed, way), result in pool.map(one, jobs):
            results.setdefault(way, {}).setdefault(name, {})[f"seed-{seed}"] = result
    text = json.dumps(json.loads(json.dumps(results, default=float), parse_float=lambda v: round(float(v), 4)), indent=1)
    if args.save:
        args.save.write_text(text + "\n")
    summarise(json.loads(text))


def summarise(results):
    mean = lambda x: float(np.mean(list(x)))
    for way in [w for w in results if w != "one less"]:
        print(f"\n{way}\n{'':11s}{'columns right':>15s}{'asked':>7s}{'connections':>13s}{'false':>7s}{'miss, simple':>14s}{'brains':>8s}{'days off, promise':>19s}{'usual':>7s}{'brains':>8s}")
        for name, runs in results[way].items():
            r = list(runs.values())
            n = sum(x["columns"] for x in r)
            waits = [w for x in r for w in x["wait"].values()]
            promised = [w["promised"] for w in waits if w["promised"] is not None]
            print(f"{name:11s}{n - sum(len(x['wrong']) + len(x['asked']) for x in r):>8d} of {n:<4d}{sum(len(x['asked']) for x in r):>6d}"
                  f"{sum(x['connections'] - len(x['missed']) for x in r):>8d} of {sum(x['connections'] for x in r):<3d}{sum(len(x['false']) for x in r):>5d}"
                  f"{100 * mean(v['simple'] for x in r for v in x['next'].values()):>13.1f}%{100 * mean(v['miss'] for x in r for v in x['next'].values()):>7.1f}%"
                  f"{mean(promised) if promised else np.nan:>18.1f}{mean(w['usual'] for w in waits):>8.1f}{mean(w['days_off'] for w in waits):>8.1f}" + ("   (kept back)" if name in KEPT_BACK else ""))
    if "one less" in results:
        runs = [(name, gone, x, results["plain"][name][seed]) for name, seeds in results["one less"].items() for seed, r in seeds.items() for gone, x in r.items()] if "plain" in results else []
        print(f"\none less: {len(runs)} runs finished")


if __name__ == "__main__":
    main()
