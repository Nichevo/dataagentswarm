"""Is it right what the swarm says about other plans, such as no promotions? In a made-up business it is known how much one does.

    python tests/test_other_plans.py SEED ...
"""
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from itertools import product

import numpy as np
import pandas as pd
from made_up import as_known, business, put, whole

from swarm.methods.pattern import extras
from swarm.methods.seen import Seen

DOES = {("sales.units", "promotions.discount"): .04, ("visits.visits", "offers.half_price"): .4, ("visits.people", "holidays.school_out"): .5}        # how much is added for 1 more, see experiments/any-data/businesses.py
SPAN = pd.Timedelta(days=28)


def one(given):
    """Every line of `could` next to the truth: how much less without, and how much more with the most, as a share of what is planned."""
    name, seed = given
    with tempfile.TemporaryDirectory() as folder:
        run, out = whole(put(as_known(business(name, seed)[0]), f"{folder}/files"), f"{folder}/keep"), []
        for r in run.read("could").itertuples():
            if (r.number, r.other) not in DOES:
                continue
            n, ahead, does = run.number(r.number), run.forecast(r.number), DOES[r.number, r.other]
            ahead, plan = ahead[ahead.index <= run.today + SPAN], Seen(run, n).lined_up(extras(run, n)[r.other]).fillna(0)
            start = plan.index.get_loc(r.since)
            bare, most = ahead / (1 + does * plan.loc[ahead.index]), 1 + does * plan.iloc[start:start + len(ahead)].to_numpy()
            out.append((name, seed, r.number, r.none / r.planned - 1, bare.to_numpy().sum() / r.planned - 1, r.most / r.planned - 1, (bare * most).to_numpy().sum() / r.planned - 1))
        return out


if __name__ == "__main__":
    with ProcessPoolExecutor(2) as pool:
        t = pd.DataFrame([r for some in pool.map(one, product(["shops", "gym", "library"], map(int, sys.argv[1:] or ["514"]))) for r in some],
                         columns=["business", "seed", "number", "says without", "true without", "says with most", "true with most"])
    print(t.to_string(index=False, formatters={c: "{:+.1%}".format for c in t.columns[3:]}))
    off = np.abs(np.r_[t["says without"] - t["true without"], t["says with most"] - t["true with most"]])
    print(f"{len(off)} answers, {100 * off.mean():.1f} points off on average and {100 * off.max():.1f} at most")
    sys.exit(int(off.max() > .06))
