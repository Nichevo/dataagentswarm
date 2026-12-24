"""Do the brains get better if they learn over the years which settings work, or do they only chase luck? On real sales.

    python ../competitions/download.py vn1 m5 stores
    python evolving.py                       all six files, well under a minute

Every four weeks a forecast is made for the next four, for each item in each shop, as if it was that day. The method has three settings: how fast it forgets, how much it goes
by last year, and how much it follows where things are heading. That makes 150 versions. The score is the miss plus the lean, as everywhere. Every time the version that did
best on the last four forecasts gets the job, and the one that has it stays unless another is clearly better. What differs is which versions may try:

    one setting         a sensible one that never changes
    a fixed few         six that a person wrote down. This is what the brains do now
    a few that evolve   starts with the same six. Each time the worst two make room for a small change of the best two
    for each kind       the same, but on its own for items that sell nearly always, often, and now and then
    wiser, fixed        six that never change, but the six that did best in the other five files
    wiser, evolve       starts with those six and evolves
    wiser, each kind    the same, but on its own for each of the three kinds of items
    all 150             tries everything every time, which is about 19 times the work of evolving

Nothing ever looks ahead: a version is chosen on forecasts whose outcome is known, and marked on the next one. The last column is the best single version, which nobody could
have known.
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "competitions"))
from from_above import FROM  # noqa: E402

FORGETS, LAST_YEAR, HEADING = (2, 3, 4, 6, 8, 12, 16, 26, 39, 52), (0, .25, .5, .75, 1), (0, .25, .5)       # weeks after which something counts for half, and two shares
VERSIONS = list(product(range(len(FORGETS)), range(len(LAST_YEAR)), range(len(HEADING))))
SENSIBLE = VERSIONS.index((4, 2, 0))
AHEAD, YEAR = 4, 52
FEW = [VERSIONS.index((h, s, 0)) for h in (2, 5, 8) for s in (0, 4)]       # half in 4, 12 or 39 weeks, without last year or with all of it
LOOK, CLEARLY, NEW = 4, .98, 2                              # forecasts to look back at, what counts as better, small changes at a time
MOST = 3000                                                 # series of each file


def misses(name):
    """For each run and version: how many units it was off and too high, for three kinds of items, and how many units there were."""
    y, facts = FROM[name]()
    x = y.to_numpy(float)
    if x.shape[1] > MOST:
        keep = np.sort(np.random.default_rng(1).choice(x.shape[1], MOST, replace=False))
        x, facts = x[:, keep], facts.iloc[keep]
    group = facts.iloc[:, -1].astype("category").cat.codes.to_numpy()
    totals = np.stack([np.bincount(group, week) for week in x])
    begun = lambda x: np.cumsum(x > 0, axis=0) > 0

    def level(x, half):
        """What a week usually brings, at the end of each week."""
        out, there, seen, weight = np.zeros_like(x), begun(x), np.zeros(x.shape[1]), np.zeros(x.shape[1])
        for t in range(len(x)):
            seen, weight = seen * .5 ** (1 / half) + x[t], weight * .5 ** (1 / half) + there[t]
            out[t] = seen / np.maximum(weight, 1e-9)
        return out

    levels, sums = {h: level(x, h) for h in FORGETS}, {h: level(totals, h) for h in {*FORGETS, 4, 13}}
    off, big = [], []
    for t in range(YEAR + 13, len(x) - AHEAD + 1, AHEAD):           # t is the first week that is not known
        real = x[t:t + AHEAD].sum(axis=0)
        sells = (x[t - 26:t] > 0).mean(axis=0)
        kind = np.where(sells > .9, 0, np.where(sells > .4, 1, 2))
        heading = np.clip(sums[4][t - 1] / np.maximum(sums[13][t - 1], 1e-9), .5, 2) - 1
        row = []
        for h, s, d in VERSIONS:
            half = FORGETS[h]
            year = np.clip(totals[t - YEAR:t - YEAR + AHEAD].mean(axis=0) / np.maximum(sums[half][t - YEAR - 1], 1e-9), .3, 3) - 1
            said = AHEAD * levels[half][t - 1] * ((1 + LAST_YEAR[s] * year) * (1 + HEADING[d] * heading))[group]
            row.append([np.bincount(kind, np.abs(said - real), 3), np.bincount(kind, said - real, 3)])
        off.append(row)
        big.append(np.bincount(kind, real, 3))
    return name, np.array(off), np.array(big)


def near(version, rng, there):
    """A small change of a version that is not there yet: one setting one step up or down. If all of those are there, two steps, and so on."""
    v, sizes = list(VERSIONS[version]), (len(FORGETS), len(LAST_YEAR), len(HEADING))
    while VERSIONS.index(tuple(v)) in there:
        k, step = rng.integers(3), rng.choice([-1, 1])
        if 0 <= v[k] + step < sizes[k]:
            v[k] += step
    return VERSIONS.index(tuple(v))


def score(off):
    """Miss plus lean, from units off and units too high."""
    return off[..., 0] + np.abs(off[..., 1])


def choose(marks, may, evolve=False, seed=0):
    """Which version has the job in each run. `marks` is runs x versions, and row r is only known after run r. `may` are the versions that may try."""
    rng, may, out, changes = np.random.default_rng(seed), list(may), [], 0
    job = SENSIBLE
    for r in range(len(marks)):
        if r >= LOOK:
            mean = marks[r - LOOK:r].mean(axis=0)
            if evolve:
                order = sorted(may, key=lambda v: mean[v])
                may = order[:-NEW]
                for parent in order[:NEW]:
                    may.append(near(parent, rng, may))
            best = min(may, key=lambda v: mean[v])
            if r == LOOK or mean[best] < CLEARLY * mean[job]:
                changes, job = changes + (best != job), best
        out.append(job)
    return np.array(out), changes


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--processes", type=int, default=3)
    parser.add_argument("--luck", type=int, default=20, help="how often the evolving is repeated with other small changes")
    args = parser.parse_args()
    with ProcessPoolExecutor(args.processes) as pool:
        found = {name: (off, big) for name, off, big in pool.map(misses, FROM)}
    marks = {name: score(off.sum(axis=-1)) / big.sum(axis=1)[:, None] for name, (off, big) in found.items()}
    kinds = {name: [score(off[..., k]) / np.maximum(big[:, k, None], 1) for k in range(3)] for name, (off, big) in found.items()}
    print("Miss plus lean, each item in each shop, over the next four weeks. The average of all runs after the first four")
    print(f"{'':50}{'runs':>5}" + "".join(f"{w:>14}" for w in ("one setting", "fixed few", "evolve", "each kind", "wiser, fixed", "wiser, evolve", "each kind", "all 150", "hindsight")) + f"{'changes':>9}")
    rows = []
    for name, (off, big) in found.items():
        m, runs = marks[name], len(big)
        at = lambda chosen, m=m: m[np.arange(len(m)), chosen][LOOK:].mean()
        best_of = lambda of: np.argsort(np.mean([v.mean(axis=0) / v.mean() for v in of], axis=0))[:len(FEW)]
        wise = best_of([o for other, o in marks.items() if other != name])
        wise_of = [best_of([kinds[other][k] for other in marks if other != name]) for k in range(3)]

        def by_kind(start):
            out = []
            for s in range(args.luck):
                units = np.zeros((runs, 2))
                for k in range(3):
                    units += off[np.arange(runs), choose(kinds[name][k], start[k], True, s)[0], :, k]
                out.append((score(units) / big.sum(axis=1))[LOOK:].mean())
            return np.mean(out)

        evolved = [choose(m, FEW, True, s) for s in range(args.luck)]
        evolve = lambda start: np.mean([at(choose(m, start, True, s)[0]) for s in range(args.luck)])
        rows.append([at(np.full(runs, SENSIBLE)), at(choose(m, FEW)[0]), evolve(FEW), by_kind([FEW] * 3), at(choose(m, wise)[0]), evolve(wise), by_kind(wise_of),
                     at(choose(m, range(len(VERSIONS)))[0]), m[LOOK:].mean(axis=0).min()])
        print(f"{name:50}{runs:5}" + "".join(f"{100 * v:13.1f}%" for v in rows[-1]) + f"{np.mean([c for _, c in evolved]):9.1f}")
        h, s, d = VERSIONS[m[LOOK:].mean(axis=0).argmin()]
        spread = [at(e) for e, _ in evolved]
        print(f"    evolving {100 * min(spread):.1f} to {100 * max(spread):.1f}% with other small changes. Best in hindsight: forgets half in {FORGETS[h]} weeks, {LAST_YEAR[s]:.0%} of last year, "
              f"{HEADING[d]:.0%} of where it is heading")
    rel = np.array(rows) / np.array(rows)[:, 1:2] - 1
    print(f"{'compared with a fixed few, on average':55}" + "".join(f"{100 * v:+13.1f}%" for v in rel.mean(axis=0)))


if __name__ == "__main__":
    main()
