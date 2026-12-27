"""Does the range around a forecast hold as often as it says? With made-up businesses, where what came later is known.

    python tests/test_ranges.py SEED ...

The swarm gets the files as they were 12 weeks earlier. The shaded area on a chart is for single weeks, and the numbers in a table are for all weeks ahead together.
"""
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from itertools import product

import numpy as np
import pandas as pd
from made_up import ALL, READING, as_known, business, put, start, whole, work

LATER = dict(name="2026-09-21", clock="2026-09-21 08:00")


def one(given):
    """For every group on the page: did what came end up in the range?"""
    name, seed = given
    with tempfile.TemporaryDirectory() as folder:
        files, out = business(name, seed)[0], []
        run = whole(put(as_known(files), f"{folder}/files"), f"{folder}/keep")
        late = work(start(put(as_known(files, -12), f"{folder}/late"), f"{folder}/later", **LATER), *READING)
        slices = run.read("slices")
        for number in run.read("chosen").number:
            n, ahead = run.number(number), run.forecast(number)
            came = late.history(late.number(number)).reindex(index=ahead.index, columns=ahead.columns)
            if came.isna().all(axis=1).any():           # the later files do not go this far
                continue
            came, weeks = came.fillna(0), np.arange(len(ahead)) // max(round(7 / run.step(n)), 1)
            for r in slices[(slices.number == number) & slices.below.notna()].itertuples():
                mine = run.belongs(n, r.by, r.group, ahead.columns)
                said, real = (x.loc[:, mine].sum(axis=1).groupby(weeks).sum() for x in (ahead, came))
                size, total = said.abs().mean(), real.sum() if not run.is_level(n) else came.loc[:, mine].sum(axis=1).mean()
                if size > 0 and real.abs().sum() > 0:
                    kind = "everything" if not r.by else "one by one" if r.by == "|".join(n.things) else "group"
                    out.append((name, seed, number, kind, ((real >= said - r.below * size - 1e-9) & (real <= said + r.above * size + 1e-9)).mean(), r.low - 1e-6 <= total <= r.high + 1e-6,
                                (abs(real - said) <= r.miss * said.abs() + 1e-9).mean(), (r.below + r.above) * size / real.abs().mean()))
        return out


if __name__ == "__main__":
    with ProcessPoolExecutor(2) as pool:
        rows = [r for some in pool.map(one, product(ALL, map(int, sys.argv[1:] or ["504"]))) for r in some]
    t = pd.DataFrame(rows, columns=["business", "seed", "number", "kind", "single weeks", "all weeks together", "how far off it usually is", "width"])
    each = t.drop(columns=["seed"]).groupby(["business", "number", "kind"]).mean()                 # so that a business with many items does not count for more
    print(each.groupby("kind").mean().round(2).to_string())
    print(each.groupby("business").mean().round(2).to_string())
    print(f"On average: {each['single weeks'].mean():.0%} of single weeks, and {each['all weeks together'].mean():.0%} of all weeks together")
