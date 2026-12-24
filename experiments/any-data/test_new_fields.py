"""If a new file or a new column comes in, do brains with a past come to the same conclusions as brains that start fresh?

    python test_new_fields.py --seeds 71 72

The brains run every four weeks. First something that matters is missing, such as the promotions or the plan. They draw their conclusions without it. Then it comes in, with
its past. Whatever they concluded before should be looked at again. They are held against brains that have seen everything from the start, and against brains without a memory.
"""
import argparse
import warnings
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from businesses import BUSINESSES, TODAY
from remembering import CONNECTIONS, Memory, think
from test_brains import after_today
from test_memory import on, true

warnings.filterwarnings("ignore")
BEFORE, AFTER = 3, 3                                        # runs without it, and runs with it
DAYS = [TODAY - pd.Timedelta(days=28 * k) for k in range(BEFORE + AFTER - 1, -1, -1)]


def what_matters(files, truth):
    """The files and columns that something else hangs on, and that can be missing without breaking the rest."""
    out = {}
    for t in truth:
        if t[0] in ("moves", "plan for"):
            table, column = t[1].split(".")
            kinds = files[table][1]
            others = [c for c, k in kinds.items() if k in ("amount", "level", "ahead") and c != column]
            out[t[1]] = (table, column if others else None)
    return out


def without(shown, key, table, column):
    if column is None:
        return {n: r for n, r in shown.items() if n != table}, {n: k for n, k in key.items() if n != table}
    return shown | {table: shown[table].drop(columns=column)}, key | {table: (table, {c: v for c, v in key[table][1].items() if c != column}, key[table][2])}


def marks(files, truth, key, data, found, ask, memory, new):
    miss = {}
    full = after_today({n: (r[[c for c in r if c in key[n][1]]], k) for n, (r, k) in files.items() if n in key}, key, data)
    for n in data.numbers("amount", "level"):
        if ask.pick(n):
            miss[str(n)] = ask.mark(full, n, ask.answer(data, n))[0]
    used = [b for b in memory.beliefs if b.used and b.belief in CONNECTIONS]
    right = [b for b in used if true(b, files, truth)]
    return dict(miss=miss, about_it=len({b.key for b in right if new in b.says or new == b.about}), right=len({b.key for b in right}), wrong=len(used) - len(right))


def one(job):
    name, seed, new = job
    files, truth = BUSINESSES[name](np.random.default_rng(seed))
    table, column = what_matters(files, truth)[new]
    out, past, always = [], Memory(), Memory()
    for k, day in enumerate(DAYS):
        shown, key = on(files, day)
        some, some_key = (shown, key) if k >= BEFORE else without(shown, key, table, column)
        row = dict(late=marks(files, truth, some_key, *(r := think(some, past)), past, new), always=marks(files, truth, key, *think(shown, always), always, new))
        if k >= BEFORE:
            fresh = Memory()
            row["fresh"] = marks(files, truth, key, *think(shown, fresh), fresh, new)
        out.append(row)
    leans = {t[2] for t in truth if t[0] in ("moves", "plan for") and t[1] == new}
    return job, len([t for t in truth if t[0] in ("moves", "plan for") and t[1] == new]), leans, out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[71])
    parser.add_argument("--businesses", nargs="+", default=list(BUSINESSES))
    parser.add_argument("--processes", type=int, default=4)
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    jobs = [(b, s, new) for b in args.businesses for s in args.seeds for new in what_matters(*BUSINESSES[b](np.random.default_rng(s)))]
    with ProcessPoolExecutor(args.processes) as pool:
        results = list(pool.map(one, jobs))
    print(f"{len(results)} times something that matters came in later. What it does to {sum(r[1] for r in results)} other numbers should be found")
    for k in range(BEFORE - 1, BEFORE + AFTER):
        print("just before it comes in" if k < BEFORE else f"run {k - BEFORE + 1} with it")
        for way, says in ("late", "with a past without it"), ("always", "had it from the start"), ("fresh", "no memory at all"):
            rows = [(r[3][k][way], r[2]) for r in results if way in r[3][k]]
            if not rows:
                continue
            miss = [np.mean([m for n, m in row["miss"].items() if n in leans]) for row, leans in rows if any(n in leans for n in row["miss"])]
            print(f"   {says:26} what it does was found {sum(row['about_it'] for row, _ in rows):3}, other right connections {sum(row['right'] - row['about_it'] for row, _ in rows):4}, wrong ones {sum(row['wrong'] for row, _ in rows):2}, "
                  f"miss of what hangs on it {np.mean(miss):5.1%}")
    for job, many, leans, out in results if args.show else []:
        print(job, many, [(r["late"]["about_it"], r["always"]["about_it"], r.get("fresh", {}).get("about_it")) for r in out[BEFORE:]], [(r["late"]["wrong"], r["always"]["wrong"]) for r in out[BEFORE:]])


if __name__ == "__main__":
    main()
