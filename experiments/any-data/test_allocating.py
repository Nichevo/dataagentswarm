"""Does a number from above end up where it belongs?

    python test_allocating.py --seeds 129 130

A made-up company with shops hands over its usual files, and one more with targets. That one is written in ten different ways: for each region,
family or everything, by month, quarter or year, one below the other or with the years as headings, with or without the past in it. Nobody says what
the file is about. Three things have to be right:

    understood      the brains find out what each number is about, and for which months or years
    adds up         what is shared out is in whole pieces, and adds up to exactly what is left of the target
    lands well      the last test gives the brains the real total of each region over the next 12 weeks, that nobody can know. If the total is right,
                    how far off is the number for each item in each store? Next to sharing it out evenly
"""
import argparse
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from allocating import Allocator                                                        # noqa: E402
from businesses import TODAY, shops                                                     # noqa: E402
from remembering import Memory, think                                                   # noqa: E402
from test_memory import on                                                              # noqa: E402

warnings.filterwarnings("ignore")
YEAR, WEEKS = pd.Timedelta(days=364), 12


def company(seed, stores=6, items=30):
    """The files of a chain of shops as they are today, and what is sold in every week, also after today."""
    made = shops(np.random.default_rng(seed), stores, items)
    files, _ = on(made[0], TODAY)
    files["stores"] = pd.DataFrame(dict(store=[f"S{k}" for k in range(1, stores + 1)], region=[("North", "South", "West")[k % 3] for k in range(stores)]))
    return files, made[0]["sales"][0].merge(files["stores"]).merge(made[0]["items"][0][["item", "family"]])


def targets(sales):
    """Ten ways to write down a target: (what it is about, the file, how much there is in it from today on, or None if a part of its first period is over)."""
    past = sales[sales.when <= TODAY]
    last = past[past.when > TODAY - YEAR]
    region, family, now = last.groupby("region").units.sum(), last.groupby("family").units.sum(), TODAY.year
    months, quarters = pd.date_range(TODAY + pd.Timedelta(days=1), periods=13, freq="MS"), pd.date_range(f"{now}-07-01", periods=4, freq="QS")
    table = lambda rows, *names: pd.DataFrame(rows, columns=names)
    monthly = table([(r, f"{m:%Y-%m-%d}", round(v / 12 * 1.05)) for r, v in region.items() for m in months], "region", "month", "target")
    known = past.assign(year=past.when.dt.year).groupby(["family", "year"]).units.sum().mul(1.05).round().reset_index(name="budget")
    return {
        "each region, by month": ({"region"}, monthly),
        "each region, this year and the next": ({"region"}, table([(r, y, round(v * k)) for r, v in region.items() for y, k in ((now, 1.), (now + 1, 1.1))], "region", "year", "target")),
        "each region, next year": ({"region"}, table([(r, now + 1, round(v * 1.1)) for r, v in region.items()], "region", "year", "target")),
        "each region, with next year as a heading": ({"region"}, pd.DataFrame({"region": region.index, str(now + 1): (region.to_numpy() * 1.08).round()})),
        "each family, with earlier years in it": ({"family"}, pd.concat([known[known.year.isin([now - 2, now - 1])], table([(f, y, round(v * 1.1)) for f, v in family.items() for y in (now, now + 1)], "family", "year", "budget")])),
        "each family, with headings like 2027 plan": ({"family"}, pd.DataFrame({"family": family.index} | {f"{y} plan": (family.to_numpy() * k).round() for y, k in ((now, 1), (now + 1, 1.1))})),
        "each family in each region, by quarter": ({"region", "family"}, table([(r, f, f"{q:%Y-%m-%d}", round(v * family[f] / family.sum() / 4)) for r, v in region.items() for f in family.index for q in quarters], "region", "family", "quarter", "units")),
        "everything, by month": (set(), monthly.groupby("month").target.sum().reset_index()),
        "everything, with months like Jul 2026": (set(), table([(f"{m:%b %Y}", round(region.sum() / 12)) for m in months], "period", "total")),
        "one number for next year": (set(), table([(now + 1, round(region.sum() * 1.1))], "year", "total")),
    }


def shared(files, given):
    data, _, ask = think({**files, "targets": given}, Memory())
    return data, next((s for s in Allocator(data, ask).everything() if s.given.number.table == "targets"), None)


def right_groups(data, given, about, files):
    """Does each item in each store go to the target that it belongs to?"""
    things, (group, names) = data.wide(given.about).columns, given.group(data)
    where = files["stores"].set_index("store").region.to_dict() | files["items"].set_index("item").family.to_dict()
    mine = [{where[str(x)] for x in thing if where.get(str(x)) in names.to_frame().to_numpy()} if about else set() for thing in things]
    return min(group) >= 0 and all(set(np.atleast_1d(names[g] if not isinstance(names, pd.MultiIndex) else list(names[g]))) == m if about else g == 0 for g, m in zip(group, mine))


def one(job):
    seed, kind = job
    files, sales = company(seed)
    if kind == "real":
        ahead = sales[(sales.when > TODAY) & (sales.when <= TODAY + pd.Timedelta(weeks=WEEKS))]
        given = ahead.groupby(["region", "when"]).units.sum().reset_index().rename(columns=dict(when="week", units="target")).assign(week=lambda t: t["week"].dt.strftime("%Y-%m-%d"))
        _, s = shared(files, given)
        blocks = lambda x: x.groupby(np.arange(len(x)) // 4).sum().to_numpy()
        real = ahead.pivot_table(index="when", columns=["store", "item"], values="units", aggfunc="sum").fillna(0)
        real.columns = pd.MultiIndex.from_frame(real.columns.to_frame().astype(str))
        said = s.answer.set_axis(pd.MultiIndex.from_frame(s.answer.columns.to_frame().astype(str)), axis=1).reindex(columns=real.columns).fillna(0)
        region = files["stores"].set_index("store").region.reindex(real.columns.get_level_values(0)).to_numpy()
        evenly = real.T.groupby(region).transform("mean").T
        off = lambda x: np.abs(blocks(x) - blocks(real)).sum() / real.to_numpy().sum()
        return seed, kind, dict(off=off(said), evenly=off(evenly), promise=s.off, way=s.way)
    about, given = targets(sales)[kind]
    data, s = shared(files, given)
    if s is None:
        return seed, kind, dict(understood=False, adds=False, whole=False)
    x = s.answer.to_numpy()
    return seed, kind, dict(understood=right_groups(data, s.given, about, files), adds=abs(x.sum() - s.totals["left"].sum()) < .5, whole=bool(np.allclose(x, np.round(x)) and x.min() >= 0), way=s.way, promise=s.off, evenly=s.evenly)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[129, 130])
    parser.add_argument("--processes", type=int, default=4)
    args = parser.parse_args()
    kinds = list(targets(company(args.seeds[0])[1]))
    with ProcessPoolExecutor(args.processes) as pool:
        out = list(pool.map(one, [(s, k) for s in args.seeds for k in [*kinds, "real"]]))
    yes = lambda rows, key: f"{sum(bool(r[key]) for r in rows)} of {len(rows)}"
    print(f"{'The target is about':44s}{'understood':>12s}{'adds up':>10s}{'in whole pieces':>17s}   the way that was used")
    for kind in kinds:
        rows = [r for _, k, r in out if k == kind]
        print(f"{kind:44s}{yes(rows, 'understood'):>12s}{yes(rows, 'adds'):>10s}{yes(rows, 'whole'):>17s}   {', '.join(dict.fromkeys(str(r.get('way')) for r in rows))}")
    print(f"\nWith the real total of each region over the next {WEEKS} weeks, how far off is each item in each store, per 4 weeks?")
    for seed, k, r in out:
        if k == "real":
            print(f"  company {seed}: {r['off']:.1%} (the brains said {r['promise']:.1%}), and {r['evenly']:.1%} if it is shared out evenly. Way: {r['way']}")


if __name__ == "__main__":
    main()
