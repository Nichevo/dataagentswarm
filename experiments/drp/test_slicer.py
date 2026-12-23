"""Does the Slicer find the group that something is really about?

    python test_slicer.py --seeds 12 13 14 15

First with one number that moved: the sales of four weeks, next to those of the four weeks before. In each try, one group sells
more or less: a family, a class, a region, a store, or a corner where two of them meet, such as snacks in the north. In
some tries everything moves together, and then no group should get the blame.

Then with a problem in a corner. The forecast of one family is wrong, but only in one region. The brains get all the files, and
have to say that it is that family in that region, and still find all other problems that the company has.
"""
import argparse
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "any-data"))
from connecting import Data, connect                                                    # noqa: E402
from explaining import labels_of, measures, who_and_when                                # noqa: E402
from planning import learn                                                              # noqa: E402
from reading import read                                                                # noqa: E402
from replaying import past_of                                                           # noqa: E402
from slicing import crossed, nests, paths, tells_most                                   # noqa: E402
from systems import FAMILIES, REGIONS, SYSTEMS, Company                                 # noqa: E402

warnings.filterwarnings("ignore")
TRIES = 40                                              # for each company


def understood(company):
    tables, today = read({k: t.astype(str).replace({"nan": None, "NaT": None}) for k, t in company.files(hide=False).items()})
    data, learned = Data(tables, today), learn(tables)
    past = past_of(data, connect(data), learned)
    return learned, past, labels_of(data, learned), past.things.iloc[:, 0].to_numpy()


def one(job):
    name, seed = job
    company = Company(name, seed)
    rng, stop = np.random.default_rng([seed, 9]), company.stop[0]
    learned, past, labels, item = understood(company)
    out = dict(paths=[" > ".join(n.split(".")[-1].replace("each ", "") for n in p) for p in paths(labels)], moved=[], corner=[])

    # One number that moved
    single, corners, y = {n: labels[n] for n in nests(labels) if n != "each item"}, crossed(labels, item), past.wanted
    kinds = ["everything", *single, *corners]
    for k in range(TRIES):
        kind, end = kinds[k % len(kinds)], rng.integers(12, y.shape[1])
        before, after = y[:, end - 8:end - 4].sum(axis=1), y[:, end - 4:end].sum(axis=1)
        after = after * before.sum() / after.sum()                                      # the season is not what this is about
        factor = rng.choice([.5, .65, 1.4, 1.7])
        group = np.full(len(item), "everything") if kind == "everything" else (single | corners)[kind]
        who = rng.choice(np.unique(group))
        after = np.where(group == who, rng.poisson(after * factor), after)
        s = tells_most(before, after, labels, item)
        same = set(s.rows) == set(np.flatnonzero(group == who))
        out["moved"].append(dict(kind="everything" if kind == "everything" else "a corner" if kind in corners else "one name", right=same, said=s.label, half_right=bool(set(s.rows) & set(np.flatnonzero(group == who)))))

    # A problem in a corner
    fine = [f for f in range(4) if f not in (company.high, company.low, stop)] or [f for f in range(4) if f not in (company.high, company.low)]
    family, region, factor = str(FAMILIES[rng.choice(fine)]), str(REGIONS[rng.integers(3)]), float(rng.choice([.7, 1.4]))
    worse = Company(name, seed, changes=((-999, "forecast", (family, region), factor),))
    learned, past, labels, item = understood(worse)
    found = who_and_when("forecast", *measures(learned, past)["forecast"], labels | crossed(labels, item), item)
    other = [str(FAMILIES[f]) for f in (company.high, company.low)]
    named = [str(d.who) for d in found]
    out["corner"] = dict(corner=f"{family} in {region}", factor=factor, right=f"{family} in {region}" in named, others=sum(o in named for o in other), false=[n for n in named if n not in (f"{family} in {region}", *other)], value=next((float(d.value / d.rest) for d in found if str(d.who) == f"{family} in {region}"), None))
    return job, out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[12, 13, 14, 15])
    parser.add_argument("--systems", nargs="+", default=list(SYSTEMS))
    parser.add_argument("--processes", type=int, default=4)
    args = parser.parse_args()
    with ProcessPoolExecutor(args.processes) as pool:
        results = list(pool.map(one, [(n, s) for s in args.seeds for n in args.systems]))
    print("From coarse to fine, as found in the files:", *sorted({p for _, o in results for p in o["paths"]}), sep="\n    ")
    moved = pd.DataFrame([m for _, o in results for m in o["moved"]])
    print("\nWhich group moved?\n")
    for kind, g in moved.groupby("kind"):
        print(f"{kind:14s}{g.right.sum():4d} of {len(g)} right" + (f", and {(~g.right & (g.said == 'everything')).sum()} times no answer" if kind != "everything" else ""))
    corner = [o["corner"] for _, o in results]
    print(f"\nA forecast that is wrong in one corner: found in {sum(c['right'] for c in corner)} of {len(corner)}")
    print(f"The other wrong forecasts of these companies: {sum(c['others'] for c in corner)} of {2 * len(corner)} still found")
    print("Said about someone else:", [(c["corner"], c["factor"], c["false"]) for c in corner if c["false"] or not c["right"]] or "nothing")


if __name__ == "__main__":
    main()
