"""How well do the brains cope with files they are told nothing about?

    python test_brains.py --seeds 1 2 3 4 5

Eight made-up businesses, each tried in several ways:

    plain      file and column names hidden, rows and columns shuffled, dates written in different ways
    messy      also wide tables with dates or things as headings, a file split by year, total rows,
               row numbers, notes, an empty column, commas and dollar signs in numbers, and times after dates
    6 months   as plain, but with only the last six months of history. Any number of months will do
    one less   each file taken away in turn
    one only   each file on its own. The brains may then look at the clock, to tell what is still to come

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

from answering import AHEAD, Forecaster, ends, how_long, late_by
from businesses import BUSINESSES, TODAY
from connecting import Data, connect
from noticing import worth_asking
from reading import read, stages

warnings.filterwarnings("ignore")
READS_AS = dict(start="when", stage="when", end="when", due="ahead", id="ignore")
WRITTEN = ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d %b %Y")


def visible(rows, kinds, today=TODAY):
    """What would be in the file today."""
    rows, of = rows.copy(), lambda *k: [c for c, kind in kinds.items() if kind in k]
    if when := of("when"):
        dates = pd.DatetimeIndex(np.sort(rows[when[0]].unique()))
        done = rows[when[0]] <= max(d for d, end in ends(pd.Series(dates), np.median(np.diff(dates)) / np.timedelta64(1, "D")).items() if end <= today)
        rows[of("amount", "level")] = rows[of("amount", "level")].astype(float).where(done)
        return rows[rows[when[0]] <= today + pd.Timedelta(days=AHEAD)] if of("ahead") else rows[done]
    if real := of("start", "stage", "end"):
        rows = rows[rows[real[0]] <= today]
        rows[real] = rows[real].where(rows[real] <= today)
    return rows


def last_months(rows, kinds, days, today=TODAY):
    first = next((c for c, k in kinds.items() if k in ("when", "start")), None)
    return rows if first is None else rows[rows[first] > today - pd.Timedelta(days=days)]


def disguise(files, rng, way, today=TODAY):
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
    dollars = rng.choice([n for n in series if n not in (wide_dates, wide_things)]) if messy else None

    for name, (rows, kinds) in files.items():
        rows = visible(rows, kinds, today)
        if way.endswith(" months"):
            rows = last_months(rows, kinds, round(364 / 12 * int(way.split()[0])), today)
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
                if messy and "start" in kinds.values():
                    clock = pd.Series([f" {h:02d}:{m:02d}" for h, m in zip(rng.integers(24, size=len(rows)), rng.integers(60, size=len(rows)))], rows.index)
                    text[c] = text[c] + clock
            elif messy and kinds[c] in ("amount", "level", "ahead", "fixed", "moved"):
                text[c] = rows[c].map(lambda v: "" if pd.isna(v) else f"{'$' if name == dollars else ''}{v:,.10g}")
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
    """The same tables with the next 12 weeks filled in and the right kinds, to mark the answers."""
    tables = {}
    for t in data.tables.values():
        name, names, order = key[t.name]
        rows = files[name][0].rename(columns={v: k for k, v in names.items()})
        if t.shape == "events":
            rows = rows.loc[order].reset_index(drop=True)
        kind = {c: "level" if files[name][1][names[c]] == "level" else "amount" for c in t.columns("amount", "level")}
        tables[t.name] = replace(t, rows=rows.assign(**{c: rows[c].astype(str) for c in t.columns("thing")}), kind=t.kind | kind)
    full = object.__new__(Data)
    full.tables, full.today, full.family = tables, data.today + pd.Timedelta(days=AHEAD), data.family
    return full


def marked(files, truth, shown, key, clock=None):
    tables, today = read(shown, clock)
    data = Data(tables, today)
    found = connect(data)
    real = lambda n: f"{key[n.table][0]}.{key[n.table][1].get(n.column, 'count')}"
    named = {hidden: c for _, names, _ in key.values() for hidden, c in names.items()} | {hidden: name for hidden, (name, *_) in key.items()}
    plain = lambda tool: re.sub(r"\w+", lambda w: named.get(w[0], w[0]), tool)
    at = lambda n: real(n) + (f" at {key[n.table][1][n.when]}" if len(stages(data.tables[n.table])) > 1 else "")

    matters = {(n.table, n.column) for n in data.numbers("amount", "level") if n.column in data.tables[n.table].unsure and worth_asking(data, found, n)}
    wrong, asked, left_open, columns = [], [], [], 0
    for t in tables:
        name, names, _ = key[t.name]
        for hidden, c in names.items():
            want = READS_AS.get(files[name][1][c], files[name][1][c])
            got = t.kind.get(hidden, "ignore")
            columns += 1
            if hidden in t.unsure:
                (asked if t.shape == "events" or (t.name, hidden) in matters else left_open).append(f"{name}.{c}")
            elif got != want and not (want == "moved" and got in ("amount", "fixed")):
                wrong.append(f"{name}.{c}: {got}, not {want}")

    here = {key[t.name][0] for t in tables}
    claims = {("in and out", real(level), *sorted(at(n) for n, _ in flows)) for level, (flows, _) in found["balance"].items()}
    claims |= {("goes into", real(x), real(y)) for y, (x, _) in found["mix"].items()}
    claims |= {("plan for", real(p), real(y)) for y, p in found["plan"].items()}
    claims |= {("moves", real(d), at(y)) for y, ds in found["driver"].items() for _, _, d in ds}
    linked = any(t.shape == "links" for t in tables)
    known = [t for t in truth if t[0] != "also" and all(x.split(".")[0] in here for x in t[1:]) and (linked or t[0] != "goes into")]
    right = {(t[0], t[1], *sorted(t[2:])) for t in known}
    also = {(t[1], t[2], x) for t in truth if t[0] == "also" for x in t[3:]}
    missed = sorted(right - claims)
    unclear = [t for t in missed if t[0] == "goes into"][:len(found["ask"])]
    false = sorted(t for t in claims - right if (*t[:2], t[2].split(".")[0]) not in also)

    full, ask, nexts, waits = after_today(files, key, data), Forecaster(data, found), {}, {}
    for n in data.numbers("amount", "level"):
        tools = ask.tools(data, n, ask.dates(data, n))
        simple = next(iter(tools))
        (miss, lean, *_), (simple_miss, simple_lean, *_) = ask.mark(full, n, ask.answer(data, n)), ask.mark(full, n, tools[simple]())
        nexts[real(n)] = dict(tool=plain(ask.pick(n)), miss=miss, lean=lean, promised=ask.promised[n], simple=simple_miss, simple_lean=simple_lean)
    for t in tables:
        if t.shape == "events" and len(stages(t)) > 1:
            tool, tools, now, _ = how_long(data, t.name)
            off = {k: np.abs(late_by(full.tables[t.name], now, today, v(now, today))).mean() for k, v in tools.items()}
            waits[key[t.name][0]] = dict(tool=plain(tool), days_off=off[tool], promised=off.get("the promised date"), usual=off["usual time"])
    words = lambda some: [" ".join(x) for x in some]
    return dict(columns=dict(total=columns, asked=asked, open=left_open, wrong=wrong),
                connections=dict(total=len(known), asked=words(unclear), missed=words(t for t in missed if t not in unclear), false=words(false)),
                next=nexts, wait=waits)


def one(job):
    name, seed, way = job
    files, truth = BUSINESSES[name](np.random.default_rng(seed))
    rng = np.random.default_rng([seed, 1])
    shown, key = disguise(files, rng, way)
    if way == "one less":
        return job, {key[gone][0]: marked(files, truth, {k: v for k, v in shown.items() if k != gone}, key) for gone in shown}
    if way == "one only":
        return job, {key[k][0]: marked(files, truth, {k: v}, key, TODAY + pd.Timedelta(days=1)) for k, v in shown.items()}
    return job, marked(files, truth, shown, key)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1])
    parser.add_argument("--businesses", nargs="+", default=list(BUSINESSES))
    parser.add_argument("--ways", nargs="+", default=["plain", "messy", "6 months", "one less", "one only"])
    parser.add_argument("--save", type=Path, help="file to write the results to")
    args = parser.parse_args()
    jobs = [(name, seed, way) for way in args.ways for name in args.businesses for seed in args.seeds]
    results = {}
    with ProcessPoolExecutor(4) as pool:
        for (name, seed, way), result in pool.map(one, jobs):
            results.setdefault(way, {}).setdefault(name, {})[f"seed-{seed}"] = result
    text = json.dumps(json.loads(json.dumps(results, default=float), parse_float=lambda v: round(float(v), 4), parse_constant=lambda _: None), indent=1)
    if args.save:
        args.save.write_text(text + "\n")
    summarise(json.loads(text))


def summarise(results):
    mean = lambda x: float(np.mean(list(x)))

    def right(runs, what):
        """Such as "160 of 165, 2 asked"."""
        total, bad = sum(r[what]["total"] for r in runs), {k: sum(len(r[what].get(k, [])) for r in runs) for k in ("asked", "open", "wrong", "missed")}
        return f"{total - sum(bad.values())} of {total}" + "".join(f", {bad[k]} {k}" for k in ("asked", "open") if bad[k])

    def table(head, rows):
        width = [max(len(r[i]) for r in [head, *rows]) for i in range(len(head))]
        print("\n".join("  ".join(x.ljust(w) if i == 0 else x.rjust(w) for i, (x, w) in enumerate(zip(r, width))) for r in [head, *rows]))

    for way in [w for w in results if w != "one less"]:
        rows = []
        for name, runs in results[way].items():
            r = list(runs.values()) if way != "one only" else [x for files in runs.values() for x in files.values()]
            nexts, waits = [v for x in r for v in x["next"].values()], [w for x in r for w in x["wait"].values()]
            waits = [w for w in waits if w["days_off"] is not None]             # leave out files with nothing unfinished to ask about
            promised = [w["promised"] for w in waits if w["promised"] is not None]
            rows.append([name, right(r, "columns"), right(r, "connections"), str(sum(len(x["connections"]["false"]) for x in r)),
                         f"{100 * mean(v['simple'] for v in nexts):.1f}%", f"{100 * mean(v['miss'] for v in nexts):.1f}%",
                         f"{mean(promised):.1f}" if promised else "", *(f"{mean(w[k] for w in waits):.1f}" if waits else "" for k in ("usual", "days_off"))])
        print(f"\n{way}")
        table(["", "columns right", "connections found", "false", "miss: simple", "brains", "days off: promise", "usual", "brains"], rows)

    if "one less" in results and "plain" in results:
        rows = []
        for name, seeds in results["one less"].items():
            runs = [(x, results["plain"][name][seed]) for seed, gone in seeds.items() for x in gone.values()]
            pairs = [(x["next"][k]["miss"], full["next"][k]["miss"]) for x, full in runs for k in x["next"] if k in full["next"]]
            rows.append([name, str(len(runs)), right([x for x, _ in runs], "connections"), str(sum(len(x["connections"]["false"]) for x, _ in runs)),
                         f"{100 * mean(b for _, b in pairs):.1f}%", f"{100 * mean(a for a, _ in pairs):.1f}%", f"{sum(abs(a - b) < 1e-9 for a, b in pairs)} of {len(pairs)}"])
        print("\none less")
        table(["", "runs", "connections found", "false", "miss: all files", "one less", "answers unchanged"], rows)


if __name__ == "__main__":
    main()
