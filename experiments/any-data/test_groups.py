"""Do the brains notice which things belong together when no file says so? The file with the families is taken away first.

python test_groups.py --seeds 41 42 43 44 45 46 47 48 49 50

Two families that rise and fall together may be put in one group. That is right, not wrong, so the test also shows how far apart the real patterns of those families are.
"""
import argparse, warnings
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from answering import alike
from businesses import BUSINESSES, TODAY, yearly


def one(seed):
    warnings.filterwarnings("ignore")
    files, _ = BUSINESSES["shops"](np.random.default_rng(seed))
    rng = np.random.default_rng(seed)
    season = [yearly(rng, .3)[::7] for _ in range(3)]                       # the first thing that shops() draws, so this is the real pattern of each family
    sales, items = files["sales"][0], files["items"][0]
    sales = sales[sales.when <= TODAY].pivot_table("units", "when", "item", "sum")
    family, found = items.set_index("item").family[sales.columns].str[-1].astype(int).to_numpy(), alike(sales)
    found = np.zeros(len(family), int) if found is None else found
    same_family, same_group = family[:, None] == family, found[:, None] == found
    if (same_family == same_group).all():
        return seed, "found the 3 families exactly"
    pairs = [(a, b) for a in range(3) for b in range(a + 1, 3)]
    joined = [p for p in pairs if len(set(found[np.isin(family, p)])) == 1]
    rest = [p for p in pairs if p not in joined]
    if joined and len(set(found)) == 3 - len(joined):
        apart = lambda p: np.abs(season[p[0]] - season[p[1]]).mean()
        return seed, f"put two families together. Their real patterns are {apart(joined[0]):.0%} apart, and the next closest two {min(map(apart, rest)):.0%}"
    wrong = np.triu(same_family != same_group, 1).sum() / (len(family) * (len(family) - 1) / 2)
    return seed, f"found {len(set(found))} groups, with {1 - wrong:.0%} of all pairs right"


if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("--seeds", nargs="+", type=int, default=list(range(1, 11))); a = p.parse_args()
    with ProcessPoolExecutor() as pool:
        for seed, said in pool.map(one, a.seeds):
            print(f"{seed}: {said}")
