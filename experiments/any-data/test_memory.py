"""Does the memory help, and does it look after itself?

    python test_memory.py --seeds 1 2

The brains run once every four weeks for a year, the way they would in real life. Each time they see only what
was in the files on that day, and they are marked on the 12 weeks that follow.

    without     they start from nothing every time
    with        they have a memory, and nobody touches it
    wrong       the same, but after the first run wrong beliefs are put in it on purpose
    changed     the same, but after the fourth run plans are no longer followed and outside influences stop working
    back        the same, but four runs later everything is as it was before
    person      the same, but after the first run a person deletes, corrects and switches off some lines
    short       after a year, all but the last six months of the files are thrown away
"""
import argparse
import json
import tempfile
import time
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from businesses import BUSINESSES, TODAY
from remembering import CONNECTIONS, FLOWS, FOLLOWS, IS, KNOWN, METHOD, MOVED, OTHER, PLAN, YEAR, Belief, Memory, named, say, think
from test_brains import after_today, last_months, visible

warnings.filterwarnings("ignore")
DAYS = [TODAY - pd.Timedelta(days=28 * k) for k in range(12, -1, -1)]
CHANGE, BACK = 4, 8                             # the runs after which the business changes, and changes back


def on(files, day, months=None):
    """The files as they were on that day, as text."""
    shown, key = {}, {}
    for name, (rows, kinds) in files.items():
        rows = visible(rows, kinds, day)
        if months:
            rows = last_months(rows, kinds, round(364 / 12 * months), day)
        text = pd.DataFrame({c: rows[c].dt.strftime("%Y-%m-%d") if pd.api.types.is_datetime64_any_dtype(rows[c]) else rows[c].map(lambda v: "" if pd.isna(v) else f"{v:.10g}" if isinstance(v, float) else str(v))
                             for c in rows}).fillna("")
        shown[name], key[name] = text.reset_index(drop=True), (name, {c: c for c in rows}, rows.index.to_numpy())
    return shown, key


def true(b, files, truth):
    """Is this belief right? None if the made-up business does not say."""
    plain = lambda name: name.split(" by ")[0]
    if b.belief == IS:
        if b.says == KNOWN:
            return None
        table, column = plain(b.about).split(".")
        return b.says == ("a level" if files[table][1][column] == "level" else "an amount")
    if b.belief == FLOWS:
        inside = sorted(plain(x.split(" x ")[-1]) for part in b.says.split("; ")[:2] for x in part.split(": ")[1].split(", ") if x)
        return ("in and out", b.about, *inside) in {(t[0], t[1], *sorted(t[2:])) for t in truth}
    if b.belief == PLAN:
        return ("plan for", b.says, plain(b.about)) in truth
    if b.belief == FOLLOWS:
        return ("goes into", b.says.split(", through ")[0], b.about) in truth or ("also", "goes into", b.says.split(", through ")[0], b.about.split(".")[0]) in {t[:4] for t in truth}
    if b.belief == MOVED:
        driver = b.says.split(": ")[0]
        return ("moves", driver, b.about) in truth or any(t[:3] == ("also", "moves", driver) and b.about.split(".")[0] in t[3:] for t in truth)
    return None


def put_wrong(memory, data, files, truth, rng):
    """Adds wrong beliefs of every kind, each with a good score. Returns them."""
    series, wrong = named(data), []
    known = {b.key for b in memory.beliefs}
    some = lambda options, n: [options[i] for i in rng.permutation(len(options))[:n]]

    def add(about, belief, details):
        b = Belief(about, belief, details, "yyyyy", "Jan 2025")
        if b.key not in known and true(b, files, truth) is not True:
            memory.beliefs.append(b)
            wrong.append((b, details))

    for b in some([b for b in memory.beliefs if b.belief == IS and b.details in OTHER], 2):
        b.details, b.tests = OTHER[b.details], "yyyyy"
        wrong.append((b, b.details))
    alike = [(x, y) for x, n in series.items() for y, m in series.items() if n.table != m.table and n.things and data.families(n.table, n.things) == data.families(m.table, m.things)]
    for real, plan in some(alike, 1):
        memory.beliefs = [b for b in memory.beliefs if (b.about, b.belief) != (real, PLAN)]
        add(real, PLAN, plan)
    overall = [x for x, n in series.items() if not n.things]
    for about, driver in some([(x, d) for x, n in series.items() for d in overall if n.things], 2):
        size = .2 / data.wide(series[driver]).std().iloc[0]
        add(about, MOVED, f"{driver}: 1 more is {100 * size * rng.choice([-1, 1]):+.3g}%")
    for b in some([b for b in memory.beliefs if b.belief == FLOWS], 1):
        n = series[b.about]
        others = [x for x in named(data, data.families(n.table, n.things)) if x not in b.details and x != b.about]
        if others:
            b.details, b.tests = f"in: {some(others, 1)[0]}; out: " + b.details.split("out: ")[1], "yyyyy"
            wrong.append((b, b.details))
    for about in some([x for x, n in series.items() if data.tables[n.table].kind[n.column] == "amount"], 2):
        first = pd.Timestamp("2024-01-01") + pd.Timedelta(days=int(rng.integers(340)))
        last = first + pd.Timedelta(days=13)
        add(about, YEAR, f"{first.day} {first:%b} to {last.day} {last:%b}: +{rng.integers(30, 80)}%")
    return wrong


def stop_working(files, truth, rng, day, until=TODAY + pd.Timedelta(days=364)):
    """Between these days, plans and outside influences have nothing to do with what happens."""
    files = {name: (rows.copy(), kinds) for name, (rows, kinds) in files.items()}
    for table, column in {tuple(t[1].split(".")) for t in truth if t[0] in ("plan for", "moves")}:
        rows, kinds = files[table]
        when = rows[next(c for c, k in kinds.items() if k == "when")]
        rows.loc[(when > day) & (when <= until), column] = rng.permutation(rows.loc[(when > day) & (when <= until), column].to_numpy())
    return files


def one(job):
    name, seed, way = job
    files, truth = BUSINESSES[name](np.random.default_rng(seed))
    rng, memory, out = np.random.default_rng([seed, 2]), Memory(), []
    if way in ("changed", "back"):
        files = stop_working(files, truth, rng, DAYS[CHANGE - 1], *[DAYS[BACK - 1]] * (way == "back"))
    planted, touched, first_right = [], None, None
    folder = tempfile.TemporaryDirectory()
    for run, day in enumerate(DAYS):
        shown, key = on(files, day)
        start = time.time()
        if way == "without":
            memory = Memory()
        data, found, ask = think(shown, memory)
        took, full = time.time() - start, after_today(files, key, data)
        marks = {say(data, n): ask.mark(full, n, ask.answer(data, n)) for n in data.numbers("amount", "level")}
        right = [(b.about, b.belief, b.key[2]) for b in memory.beliefs if b.used and true(b, files, truth)]
        first_right = first_right or right
        out.append(dict(day=str(day.date()), seconds=took, lines=len(memory.beliefs), right=len(right), wrong=sum(true(b, files, truth) is False for b in memory.beliefs if b.used),
                        lost=[" ".join(r) for r in first_right if r not in right], methods={say(data, n): ask.picks[n] for n in data.numbers("amount", "level")},
                        miss={k: m[0] for k, m in marks.items()}, lean={k: m[1] for k, m in marks.items()}, promised={b.about: memory.how_good(b)[0] for b in memory.beliefs if b.belief == METHOD and b.about in marks},
                        believed=[" ".join((b.about, b.belief, b.details)) for b, details in planted if any(b is x for x in memory.beliefs) and b.used and b.details == details],
                        used=[" ".join((b.about, b.belief, b.details)) for b in memory.beliefs if b.used and b.belief in (PLAN, MOVED)]))
        if run == 0 and way == "wrong":
            planted = put_wrong(memory, data, files, truth, rng)
            out[0]["planted"] = [" ".join((b.about, b.belief, b.details)) for b, _ in planted]
            first_right = [(b.about, b.belief, b.key[2]) for b in memory.beliefs if b.used and true(b, files, truth)]
        if way == "person":                                                     # everything goes through the files, as it would for a person
            memory.save(folder.name)
            if run == 0:
                table = pd.read_csv(Path(folder.name) / "memory.csv", dtype=str, keep_default_na=False)
                lines = rng.permutation(np.flatnonzero(table.belief.isin(CONNECTIONS)))
                gone, off, mine = table.loc[lines[:2]], lines[2:3], rng.permutation(np.flatnonzero(table.belief == YEAR))[:1]
                table.loc[off, "yours"] = "no"
                table.loc[mine, "yours"] = "5 Mar to 25 Mar: +40%"
                touched = [tuple(r) for r in gone[["about", "belief", "details"]].itertuples(index=False)], [tuple(r) for r in table.loc[[*off, *mine], ["about", "belief", "yours"]].itertuples(index=False)]
                table.drop(index=gone.index).to_csv(Path(folder.name) / "memory.csv", index=False)
            memory = Memory.load(folder.name)
    if touched:
        keys = {b.key for b in memory.beliefs}
        out[-1]["deleted"] = [len(touched[0]), sum(Belief(*t).key not in keys for t in touched[0])]
        out[-1]["corrected"] = [len(touched[1]), sum(any((b.about, b.belief, b.yours) == t and b.used == (t[2] != "no") for b in memory.beliefs) for t in touched[1])]
    if way == "with":
        for months in (6, 3):
            shown, key = on(files, TODAY, months)
            memory.last = TODAY
            for label, m in (("with", memory), ("without", Memory())):
                data, found, ask = think(shown, m, look=label == "without")
                full = after_today(files, key, data)
                known = [b for b in m.beliefs if b.used and true(b, files, truth) is not None]
                out[-1][f"{months} months left, {label}"] = dict(
                    miss={say(data, n): ask.mark(full, n, ask.answer(data, n))[0] for n in data.numbers("amount", "level")}, right=sum(true(b, files, truth) for b in known), wrong=sum(not true(b, files, truth) for b in known))
    return job, out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1])
    parser.add_argument("--businesses", nargs="+", default=list(BUSINESSES))
    parser.add_argument("--ways", nargs="+", default=["without", "with", "wrong", "changed", "back", "person"])
    parser.add_argument("--save", type=Path, help="file to write the results to")
    args = parser.parse_args()
    results = {}
    with ProcessPoolExecutor(4) as pool:
        for (name, seed, way), runs in pool.map(one, [(b, s, w) for w in args.ways for b in args.businesses for s in args.seeds]):
            results.setdefault(way, {}).setdefault(name, {})[f"seed-{seed}"] = runs
    text = json.dumps(json.loads(json.dumps(results, default=float), parse_float=lambda v: round(float(v), 4), parse_constant=lambda _: None), indent=1)
    if args.save:
        args.save.write_text(text + "\n")
    summarise(json.loads(text))


def summarise(results):
    every = lambda way: [runs for seeds in results[way].values() for runs in seeds.values()]
    mean = lambda values: float(np.mean([v for v in values if v is not None]))
    for way in results:
        jobs = every(way)
        later = [run for runs in jobs for run in runs[1:]]
        changes = [a["methods"].get(k) != b["methods"][k] for runs in jobs for a, b in zip(runs, runs[1:]) for k in b["methods"] if k in a["methods"]]
        print(f"\n{way}: {len(jobs)} businesses, {sum(map(len, jobs))} runs")
        print(f"  a run takes {mean(r['seconds'] for r in later):.1f} s, and the memory has {mean(r['lines'] for r in later):.0f} lines")
        print(f"  the method changes {13 * mean(changes):.2f} times a year for each number")
        print(f"  promised miss {100 * mean(v for r in later for v in r['promised'].values()):.1f}%, real miss {100 * mean(v for r in later for v in r['miss'].values()):.1f}%, leaning {100 * mean(abs(v) for r in later for v in r['lean'].values()):.1f}%")
        print(f"  right beliefs in use {sum(r[-1]['right'] for r in jobs)}, wrong ones {sum(r[-1]['wrong'] for r in jobs)}, right ones lost {sum(len(r[-1]['lost']) for r in jobs)}")
        if way == "wrong":
            planted = sum(len(r[0]["planted"]) for r in jobs)
            print(f"  {planted} wrong beliefs put in. Still believed after each run: " + ", ".join(str(sum(len(r[k]["believed"]) for r in jobs)) for k in range(1, 13)))
        if way in ("changed", "back"):
            before = [set(r[CHANGE - 1]["used"]) for r in jobs]
            name = lambda text: text.split(": ")[0]
            print(f"  {sum(map(len, before))} beliefs stopped being true. Still used after each run: " + ", ".join(
                str(sum(len({name(x) for x in b} & {name(x) for x in r[k]["used"]}) for b, r in zip(before, jobs))) for k in range(CHANGE, 13)))
        if way == "person":
            for what in ("deleted", "corrected"):
                print(f"  {what}: {sum(r[-1][what][0] for r in jobs)}, still so after a year: {sum(r[-1][what][1] for r in jobs)}")
        if way == "with":
            for months in (6, 3):
                parts = [(r[-1][f"{months} months left, {label}"], r[-1]) for label in ("with", "without") for r in jobs]
                for label, some in (("with", parts[:len(jobs)]), ("without", parts[len(jobs):])):
                    print(f"  only the last {months} months of files, {label} the memory: miss {100 * mean(v for p, _ in some for v in p['miss'].values()):.1f}%, right beliefs {sum(p['right'] for p, _ in some)}, wrong {sum(p['wrong'] for p, _ in some)}"
                          + (f" (with all files: miss {100 * mean(v for _, r in some for v in r['miss'].values()):.1f}%)" if label == "with" else ""))


if __name__ == "__main__":
    main()
