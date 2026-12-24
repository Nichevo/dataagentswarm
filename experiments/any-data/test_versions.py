"""Tests the versions of plans: is every number always what it should be, whoever changed it and in whatever order?

    python test_versions.py                 all of it, about a minute
    python test_versions.py --rounds 40 --large

A plan is kept twice: in the versions, and in an ordinary dictionary that says for each number what it is and who changed it last. Brains
propose changes at random, clash, go back and take changes out again. After every step both have to say the same.
"""
import argparse
import hashlib
import multiprocessing
import shutil
import tempfile
import time
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from answering import Forecaster
from businesses import TODAY, shops
from connecting import Data, connect
from reading import read
from test_brains import visible
from versions import Clash, Versions

warnings.filterwarnings("ignore")
WEEKS = pd.date_range(TODAY, periods=12, freq="7D")


def a_plan(rng, items=12, stores=4, weeks=6):
    index = pd.MultiIndex.from_product([[f"S{k + 1}" for k in range(stores)], [str(1001 + k) for k in range(items)], WEEKS[:weeks]], names=["store", "item", "week"])
    forecast = pd.DataFrame(dict(forecast=np.round(np.exp(rng.normal(3, 1, len(index))), 1), ship=rng.integers(0, 50, len(index)).astype(float)), index)
    lists = pd.DataFrame(dict(family=rng.choice(["Snacks", "Paper", "Soap"], items), case=rng.integers(1, 5, items) * 6.), pd.Index([str(1001 + k) for k in range(items)], name="item"))
    return dict(forecast=forecast, items=lists)


def cells_of(tables):
    """Every number as {(table, key, column): value}."""
    out = {}
    for name, t in tables.items():
        for c in t:
            for k, v in t[c].items():
                k = k if isinstance(k, tuple) else (k,)
                if not pd.isna(v):
                    out[name, tuple(f"{x:%Y-%m-%d}" if isinstance(x, pd.Timestamp) else str(x) for x in k), c] = float(f"{v:.6g}") if isinstance(v, (float, int, np.number)) else v
    return out


def at_random(rng, truth, about=None):
    """A change of some of the numbers, sometimes of a whole group at once."""
    cells = [k for k in truth if about is None or k[0] == about]
    some = [cells[i] for i in rng.choice(len(cells), min(int(rng.integers(1, 30)), len(cells)), replace=False)]
    if rng.random() < .5:
        store = rng.choice(["S1", "S2", "S3", "S4"])
        some = [k for k in cells if k[0] == "forecast" and k[1][0] == store and k[2] == "forecast"]
    return {k: (rng.choice(["Snacks", "Paper", "Soap", "Tea"]) if isinstance(truth[k], str) else float(rng.integers(0, 90))) for k in some}


def as_rows(change):
    return pd.DataFrame([dict(table=t, key="|".join(k), column=c, after=v) for (t, k, c), v in change.items()])


def damage(folder):
    """Is everything that is kept still what its name says, and does every branch point to something that is there?"""
    store = Versions(folder).store
    names = [n for n, in store.file.execute("SELECT name FROM things")]
    out = [f"{n[:8]} is not what it was" for n in names if hashlib.sha1(store.read(n)).hexdigest() != n]
    return out + [f"{b} points to nothing" for b, at in store.branches().items() if at not in names] + ([] if store.one("PRAGMA integrity_check") == "ok" else ["the file is damaged"])


def one_round(seed, steps=40):
    """Random steps, each checked. Returns how many steps of each kind were taken, and everything that was not as it should be."""
    rng, folder, wrong, done = np.random.default_rng(seed), tempfile.mkdtemp(), [], dict.fromkeys(["proposed", "accepted", "clashed", "went back", "taken back", "new run", "asked who"], 0)
    try:
        v, plan = Versions(folder), a_plan(rng)
        first = v.put(plan, "Maker", "the first plan")
        now, who = cells_of(plan), {}
        history, waiting = [(first, dict(now), dict(who))], {}
        who = {k: first[:8] for k in now}
        for step in range(steps):
            way = rng.choice(["propose", "accept", "back", "undo", "run"], p=[.45, .35, .06, .07, .07])
            if way == "propose":
                name = f"idea {step}"
                change = {k: x for k, x in at_random(rng, now).items() if x != now[k]}
                if change:
                    v.propose(name, as_rows(change), "Recommender", f"idea {step}", why="to see what happens")
                    waiting[name] = (change, {k: now[k] for k in change})
                    done["proposed"] += 1
            elif way == "accept" and waiting:
                name = rng.choice(list(waiting))
                change, was = waiting.pop(name)
                clash = {k for k in change if now.get(k) != was[k] and now.get(k) != change[k]}
                try:
                    new = v.accept(name, "you")
                    if clash:
                        wrong.append(f"{seed}/{step}: {len(clash)} numbers clash, and nobody said so")
                    for k, x in change.items():
                        if now.get(k) != x:
                            now[k], who[k] = x, new[:8]
                    history.append((new, dict(now), dict(who)))
                    done["accepted"] += 1
                except Clash as e:
                    if {(r.table, tuple(r.key.split("|")), r.column) for r in e.cells.itertuples()} != clash:
                        wrong.append(f"{seed}/{step}: the wrong numbers clash")
                    done["clashed"] += 1
            elif way == "back" and len(history) > 2:
                old, then, _ = history[rng.integers(len(history) - 1)]
                new = v.back(old, "you", "it was better before")
                who |= {k: new[:8] for k in {*now, *then} if now.get(k) != then.get(k)}
                now = dict(then)
                history.append((new, dict(now), dict(who)))
                done["went back"] += 1
            elif way == "undo" and len(history) > 2:
                i = int(rng.integers(1, len(history)))
                (_, before, _), (version, after, _) = history[i - 1], history[i]
                change = {k: before.get(k) for k in {*before, *after} if before.get(k) != after.get(k)}
                clash = {k for k in change if now.get(k) != after.get(k) and now.get(k) != before.get(k)}
                try:
                    new = v.undo(version, "you", "it did not help")
                    if clash:
                        wrong.append(f"{seed}/{step}: {len(clash)} numbers were changed again since, and nobody said so")
                    for k, x in change.items():
                        if now.get(k) != x:
                            now[k], who[k] = x, new[:8]
                    history.append((new, dict(now), dict(who)))
                    done["taken back"] += 1
                except Clash:
                    if not clash:
                        wrong.append(f"{seed}/{step}: said that numbers were changed again, and they were not")
                    done["clashed"] += 1
            elif way == "run":
                change = {k: x for k, x in at_random(rng, now, "forecast").items() if x != now[k]}
                tables = v.get()
                for (t, k, c), x in change.items():
                    tables[t].loc[tuple(pd.Timestamp(p) if i == 2 else p for i, p in enumerate(k)), c] = x
                new = v.put(tables, "Maker", f"run {step}")
                if new:
                    now |= change
                    who |= {k: new[:8] for k in change}
                    history.append((new, dict(now), dict(who)))
                    done["new run"] += 1
            if cells_of(v.get()) != now:
                wrong.append(f"{seed}/{step}: after “{way}” the plan is not what it should be")
            for k in [list(now)[i] for i in rng.choice(len(now), 2, replace=False)]:
                done["asked who"] += 1
                if (said := v.who(k[0], k[1], k[2])) != who[k]:
                    wrong.append(f"{seed}/{step}: {k} was changed by {who[k]}, and it says {said}")
        old, then, _ = history[rng.integers(len(history))]
        if cells_of(v.get(old)) != then:
            wrong.append(f"{seed}: an earlier version is not what it was")
        wrong += [f"{seed}: {said}" for said in damage(folder)]
        return done, wrong
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def a_brain(job):
    """One of several brains that work on the same plan at the same time. Each changes its own numbers."""
    folder, me, many = job
    v = Versions(folder)
    for i in range(many):
        v.propose(f"brain {me} idea {i}", pd.DataFrame([dict(table="forecast", key=f"S{me % 4 + 1}|{1001 + i % 12}|{WEEKS[i // 12 + 3 * (me // 4)]:%Y-%m-%d}", column="forecast", after=1000. * me + i)]), f"Brain {me}", f"idea {i}")
        v.accept(f"brain {me} idea {i}", "Reviewer")


def at_once(brains=8, many=20):
    """Many brains, one plan. Is every change in it, and every version there?"""
    folder = tempfile.mkdtemp()
    try:
        v = Versions(folder)
        v.put(a_plan(np.random.default_rng(1)), "Maker", "the first plan")
        began = time.time()
        with ProcessPoolExecutor(brains) as pool:
            list(pool.map(a_brain, [(folder, me, many) for me in range(brains)]))
        took, now = time.time() - began, cells_of(Versions(folder).get())
        there = sum(now["forecast", (f"S{me % 4 + 1}", str(1001 + i % 12), f"{WEEKS[i // 12 + 3 * (me // 4)]:%Y-%m-%d}"), "forecast"] == 1000. * me + i for me in range(brains) for i in range(many))
        return there, brains * many, len(Versions(folder).log()) - 1, took
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def outcomes(seed, changes=30):
    """People change the forecast of some made-up shops. Some of the time they know something that no file says, and it really happens. Some of the time they only think so.
    And some changes are so small that they make no difference.

    Does the swarm find out which changes helped, and how many weeks does that take?
    """
    rng, folder, out = np.random.default_rng([seed, 5]), tempfile.mkdtemp(), []
    try:
        files, _ = shops(np.random.default_rng(seed), 4, 40)
        day = TODAY - pd.Timedelta(days=84)
        known = {k: visible(rows, kinds, day).astype(str).replace({"nan": None, "NaT": None}) for k, (rows, kinds) in files.items()}
        tables, today = read(known)
        data = Data(tables, today)
        n = next(n for n in data.numbers("amount", "level") if str(n) == "sales.units")
        got = Forecaster(data, connect(data)).answer(data, n).iloc[:12]
        plan = got.stack(list(range(got.columns.nlevels)), future_stack=True).rename("forecast").to_frame()
        plan.index.names = ["week", *n.things]
        plan = plan.reorder_levels(["store", "item", "week"]).sort_index()
        real = files["sales"][0].assign(item=lambda t: t.item.astype(str)).rename(columns={files["sales"][0].columns[0]: "week"}).set_index(["store", "item", "week"]).units.astype(float)
        real, family = real.reindex(plan.index).fillna(0), files["items"][0].assign(item=lambda t: t.item.astype(str)).set_index("item").family
        v = Versions(folder)
        v.put(dict(forecast=plan), "Maker", "the first plan")
        for i in range(changes):
            what = rng.choice(["family", "store", "some items"])
            mine = dict(family=lambda: plan.index.get_level_values("item").map(family) == rng.choice(family.unique()), store=lambda: plan.index.get_level_values("store") == rng.choice(["S1", "S2", "S3", "S4"]),
                        **{"some items": lambda: np.isin(plan.index.get_level_values("item"), rng.choice(family.index, 4, replace=False))})[what]()
            kind = ("knew something", "only thought so", "a tiny change")[i % 3]
            size, knows = float(rng.choice([.7, .8, 1.25, 1.4])) if i % 3 < 2 else float(rng.choice([.99, 1.01])), i % 3 == 0
            came = real.where(~mine, rng.poisson(real * size)) if knows else real                       # only in this one try
            says = size * (float(rng.uniform(.9, 1.1)) if i % 3 < 2 else 1)
            name = f"{kind} {i}"
            v.propose(name, lambda t: dict(forecast=t["forecast"].assign(forecast=lambda x: x.forecast.where(~mine, x.forecast * says))), "Somebody", f"{what} times {says:.2f}")
            for weeks in (2, 4, 8, 12):
                r = v.outcome(name, came[came.index.get_level_values("week") < plan.index.get_level_values("week")[0] + pd.Timedelta(days=7 * weeks)], "forecast", "forecast")
                out.append(dict(change=kind, weeks=weeks, says=r["says"], better=r["off_without"] - r["off_with"], size=size, what=what))
        return out
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def cut_off(times=20):
    """A brain that is stopped in the middle of its work, as if the power went. Returns how often the plan was damaged, or had less in it than was already said to be in."""
    folder, wrong, seen = tempfile.mkdtemp(), 0, 0
    try:
        Versions(folder).put(a_plan(np.random.default_rng(1)), "Maker", "the first plan")
        for k in range(times):
            brain = multiprocessing.get_context("fork" if "fork" in multiprocessing.get_all_start_methods() else None).Process(target=a_brain, args=((folder, k % 8, 36),))
            brain.start()
            time.sleep(.05 + .4 * np.random.default_rng(k).random())
            brain.kill()
            brain.join()
            now = len(Versions(folder).log())
            Versions(folder).get()
            wrong, seen = wrong + bool(damage(folder)) + (now < seen), now
        return wrong, times, seen
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def large(weeks=52, stores=20, items=1000, ahead=26):
    """A year of weekly plans at full size, with four proposals each week. How long does it take, and how large does it get?"""
    folder, rng = tempfile.mkdtemp(), np.random.default_rng(3)
    try:
        v, took = Versions(folder), dict(put=[], propose=[], accept=[], compare=[], who=[])
        level = np.exp(rng.normal(3, 1, (stores, items)))
        names = [[f"S{k + 1}" for k in range(stores)], [str(1001 + k) for k in range(items)]]
        clock = lambda what, f: (t := time.time(), f(), took[what].append(time.time() - t))[1]
        for w in range(weeks):
            level *= np.exp(rng.normal(0, .02, level.shape))
            index = pd.MultiIndex.from_product([*names, pd.date_range(TODAY + pd.Timedelta(days=7 * w), periods=ahead, freq="7D")], names=["store", "item", "week"])
            t = pd.DataFrame(dict(forecast=np.round(np.repeat(level.ravel(), ahead) * (1 + .1 * np.sin(np.tile(np.arange(ahead) + w, stores * items) / 8)), 1)), index)
            clock("put", lambda: v.put(dict(forecast=t), "Maker", f"week {w}"))
            if w < 4:
                for i in range(4):
                    some = set(map(str, 1001 + rng.choice(items, 50, replace=False)))
                    lower = lambda tables: dict(forecast=tables["forecast"].assign(forecast=lambda x: x.forecast.where(~x.index.get_level_values(1).isin(some), (x.forecast * .7).round(1))))
                    clock("propose", lambda: v.propose(f"{w}-{i}", lower, "Recommender", "30% less"))
                clock("accept", lambda: v.accept(f"{w}-0", "you"))
                clock("compare", lambda: v.changes(f"{w}-1", "plan"))
                clock("who", lambda: v.who("forecast", ("S3", "1200", f"{t.index[5][2]:%Y-%m-%d}"), "forecast"))
        size = sum(f.stat().st_size for f in Path(folder).rglob("*") if f.is_file())
        return {k: float(np.median(x)) for k, x in took.items()}, size / 1e6, len(t)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rounds", type=int, default=24)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--shops", type=int, default=8, help="made-up companies in which people change the forecast")
    parser.add_argument("--processes", type=int, default=4)
    parser.add_argument("--large", action="store_true", help="also a year of plans for 20 stores by 1,000 items")
    args = parser.parse_args()
    with ProcessPoolExecutor(args.processes) as pool:
        results = list(pool.map(one_round, range(args.seed, args.seed + args.rounds)))
    print("Steps:", ", ".join(f"{sum(d[k] for d, _ in results)} {k}" for k in results[0][0]))
    wrong = [w for _, some in results for w in some]
    print(f"Not as it should be: {len(wrong)}", *wrong[:12], sep="\n   ")
    with ProcessPoolExecutor(args.processes) as pool:
        tried = pd.DataFrame([r for some in pool.map(outcomes, range(args.seed + 101, args.seed + 101 + args.shops)) for r in some])
    print("\nWhat came of changes by people, after so many weeks:")
    print(tried.groupby(["change", "weeks"]).says.value_counts().unstack(fill_value=0).reindex(columns=["helped", "made it worse", "no clear difference"], fill_value=0).to_string(), "\n")
    there, all_, versions, took = at_once()
    print(f"8 brains at the same time: {there} of {all_} changes are in the plan, in {versions} versions, {took:.0f} s")
    wrong, times, versions = cut_off()
    print(f"A brain was stopped in the middle of its work {times} times. The plan was damaged {wrong} times, and has {versions} versions")
    if args.large:
        took, size, lines = large()
        print(f"{lines:,} numbers a week, for a year: {size:.0f} MB. Seconds:", {k: round(x, 2) for k, x in took.items()})


if __name__ == "__main__":
    main()
