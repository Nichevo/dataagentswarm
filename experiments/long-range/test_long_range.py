"""How far off is every level of a five-year forecast, once it is taken down to stores, items, months and raw materials?

    python test_long_range.py --seeds 1 2 3 4 5 6 7 8

Next to it is what people often do in a spreadsheet: everything is shared out like last year. And each part of the method is left out once, to see what it is worth.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from company import AHEAD, FIRST, GROUPS, MONTH, PAST, W, make
from looking_ahead import Directions, Known, LookingAhead, by_year, production


def as_known(c):
    """What is there today. The rest of the made-up company stays out of sight."""
    who, shops, y = c.known_items(), c.known_stores(), PAST + AHEAD
    wide, new = np.full((PAST + 1, y, len(c.groups)), np.nan), np.full((AHEAD, len(c.groups)), np.nan)
    for r in c.forecasts.itertuples():
        wide[r.made - FIRST + 1, r.year - FIRST, c.groups.index(r.group)] = r.units
    new[:] = wide[PAST, PAST:]
    earlier = wide[:PAST].copy()
    earlier[:, PAST:] = np.nan
    group = c.items.group.map(c.groups.index).to_numpy()
    return Known(c.sales[who][:, shops][:, :, :PAST * W], group[who], c.groups, c.stores.opens.to_numpy()[shops], new, earlier, c.recipes[who], c.used[:PAST], FIRST), who, shops


def directions(c, who, shops, only=None):
    """What a person in this company could know: what the new groups are like, and in which stores there will be more items."""
    here = c.sales[:, shops]
    there = np.stack([(here[:, :, y * W:(y + 1) * W].any(axis=2)).sum(axis=0) / max(here[:, :, y * W:(y + 1) * W].any(axis=(1, 2)).sum(), 1) for y in range(PAST - 1, PAST + AHEAD)])
    more = {s: np.round(there[1:, s] / max(there[0, s], .01), 1) for s in range(len(shops)) if there[0, s] > 0 and there[3, s] / there[0, s] > 1.08}
    new = {g: like for g, like in c.like.items()}
    list_ = {}                                                                      # the four main materials, each quantity a fifth wrong
    for g in new:
        mine, rng = c.recipes[(c.items.group == g).to_numpy()].mean(axis=0), np.random.default_rng(len(who))
        list_[g] = {int(m): float(mine[m] * np.exp(rng.normal(0, .2))) for m in np.argsort(-mine)[:4]}
    return Directions(sells_like=new if only in (None, "sells like") else {}, made_like=new if only in (None, "made like") else {}, needs=list_ if only in (None, "a short list of materials") else {},
                      more_items=more if only in (None, "more items") else {})


def simple(k):
    """Like last year, only larger or smaller. What has no last year gets nothing."""
    year = by_year(k.sales)[:, :, -1].astype(float)
    n = len(k.groups)
    size = np.stack([year[k.group == g].sum() for g in range(n)])
    items = np.stack([year * (np.nan_to_num(k.forecast[y]) / np.maximum(size, 1))[k.group][:, None] for y in range(AHEAD)])
    items[:, size[k.group] == 0] = 0
    weekly = np.stack([k.sales[k.group == g].sum(axis=(0, 1))[-W:] for g in range(n)]).astype(float)
    shape = weekly / np.maximum(weekly.sum(axis=1, keepdims=True), 1)
    weeks = np.concatenate([shape * np.nan_to_num(k.forecast[y])[:, None] for y in range(AHEAD)], axis=1)
    says = by_year(k.sales).sum(axis=1).T @ k.recipes
    need = np.stack([x.sum(axis=1) @ k.recipes for x in items]) * (k.used[-1].sum() / says[-1].sum())
    stores = np.stack([[x[k.group == g].sum(axis=0) for g in range(n)] for x in items])
    return items, stores, weeks, need


def one(seed):
    c = make(seed)
    k, who, shops = as_known(c)
    group = c.items.group.map(c.groups.index).to_numpy()
    came = c.sales[:, :, PAST * W:].astype(float)                                  # only to mark
    by_group = lambda x: np.stack([x[group == g].sum(axis=0) for g in range(len(c.groups))])
    real = dict(groups=by_year(by_group(came.sum(axis=1))).T, stores=np.moveaxis(by_year(by_group(came[:, shops])), 2, 0), items=np.moveaxis(by_year(came[who][:, shops]), 2, 0),
                weeks=by_group(came.sum(axis=1)))
    months = lambda x: np.stack([np.stack([x[:, y * W:(y + 1) * W][:, MONTH == m].sum(axis=1) for m in range(12)]) for y in range(AHEAD)])                 # years x months x groups
    loss = 1 - c.loss[group]
    real["materials"] = np.stack([(by_year(came.sum(axis=1))[:, y] / loss) @ c.recipes for y in range(AHEAD)])
    off = lambda said, came: [np.abs(said[y] - came[y]).sum() / came[y].sum() for y in range(AHEAD)]
    rows, new = {}, np.arange(len(c.groups)) >= GROUPS

    def mark(name, totals, items, stores, weeks, need, futures=None):
        rows[name, "a group in a year"] = off(totals, real["groups"])
        rows[name, "a group in a store"] = off(stores, real["stores"])
        rows[name, "an item of today"] = off(items.sum(axis=2), real["items"].sum(axis=2))
        rows[name, "an item of today in a store"] = off(items, real["items"])
        rows[name, "a group in a month"] = off(months(weeks), months(real["weeks"]))
        rows[name, "a group of today in a month"] = off(months(weeks[:GROUPS]), months(real["weeks"][:GROUPS]))
        rows[name, "a raw material"] = off(need, real["materials"])
        rows[name, "a group of today in a store"] = off(stores[:, :GROUPS], real["stores"][:, :GROUPS])
        made = [production(x.sum(axis=0))[0].reshape(AHEAD, 4, 13).sum(axis=2) for x in (weeks, real["weeks"])]
        rows[name, "what to make in a quarter"] = off(*made)
        rows[name, "everything"] = [abs(totals[y].sum() / real["groups"][y].sum() - 1) for y in range(AHEAD)]
        if futures is not None:
            low, high = np.quantile(futures, [.1, .9], axis=0)
            bought = k.used[-1] > 0                                                 # nobody can say how much is needed of a material that was never bought
            rows[name, "raw materials between low and high"] = [((low[y] <= real["materials"][y]) & (real["materials"][y] <= high[y]))[bought].mean() for y in range(AHEAD)]
            rows[name, "how wide that is"] = [(high[y] - low[y]).sum() / need[y].sum() for y in range(AHEAD)]

    def run(name, say=None, known=None, **leave_out):
        a = LookingAhead(known or k, say, **leave_out)
        items, new_items = a.share_out()
        stores = np.stack([[items[y][k.group == g].sum(axis=0) for g in range(len(c.groups))] for y in range(AHEAD)]) + new_items
        futures = a.materials()
        mark(name, np.nan_to_num(a.totals), items, stores, a.into_weeks(a.totals), np.median(futures, axis=0), futures)
        return a

    range_ = np.stack([by_year(came[:, shops])[:, :, y].astype(bool).sum(axis=0) for y in range(AHEAD)]) / np.stack([by_year(came.sum(axis=1))[:, y].astype(bool).sum() for y in range(AHEAD)])[:, None]
    items, stores, weeks, need = simple(k)
    mark("like last year", np.nan_to_num(k.forecast), items, stores, weeks, need)
    a = run("the brains", None)
    rows["the brains", "the way"] = a.way, round(a.pull, 2), round(a.spread, 3)
    old = k.opens < 0
    rows["the brains", "part of the range that a store has"] = off(a.parts.T[:, old], range_[:, old])
    rows["like last year", "part of the range that a store has"] = off(np.repeat((k.sales[:, :, -W:].any(axis=2).sum(axis=0) / k.sales[:, :, -W:].any(axis=(1, 2)).sum())[None], AHEAD, axis=0)[:, old], range_[:, old])
    run("with directions", directions(c, who, shops))
    for only in ("sells like", "made like", "a short list of materials", "more items"):
        run(f"only: {only}", directions(c, who, shops, only))
    run("without the record", None, record=False)
    run("without newcomers", None, newcomers=False)
    run("without the range", None, ranges=False)
    run("without joining up the years", None, joined=False)
    right = Known(**{**k.__dict__, "forecast": np.where(real["groups"] > 0, real["groups"], np.nan)})
    run("if the yearly numbers were right", Directions(keep_totals=True), right)
    items, stores, weeks, need = simple(right)
    mark("like last year, if the yearly numbers were right", np.nan_to_num(right.forecast), items, stores, weeks, need)
    return seed, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1, 2])
    parser.add_argument("--processes", type=int, default=2)
    args = parser.parse_args()
    with ProcessPoolExecutor(args.processes) as pool:
        found = dict(pool.map(one, args.seeds))
    print("The record was used like this:", {s: r["the brains", "the way"] for s, r in found.items()})
    keys = [k for k in next(iter(found.values())) if k[1] != "the way"]
    table = pd.DataFrame({k: np.mean([found[s][k] for s in found], axis=0) for k in keys}, index=[f"year {y + 1}" for y in range(AHEAD)]).T
    table["average"] = table.mean(axis=1)
    for level in dict.fromkeys(k[1] for k in keys):
        print(f"\n{level}\n" + (100 * table.xs(level, level=1)).round(1).to_string())


if __name__ == "__main__":
    main()
