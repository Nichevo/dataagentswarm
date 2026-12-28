"""Rehearser: would the plan have been right half a year ago?

Reads   reading, recipes, and the files that the Mapper chose
Writes  rehearsed: how far off the plan was, how far off it is to order the same again, and how often the range was right
Cares   about not being fooled. Everything after that day is hidden, also from the map

It does what the Planner does, but on an earlier day, and then looks at what was really ordered.
"""
import numpy as np
import pandas as pd

from ..tools.network import BACK, Map
from ..tools.playing import play, ranges

WEEKS, LEAST, FEWEST = 26, 78, 8                # weeks that are played, weeks that should be left before that day because a plan has to know the time of year, and weeks below which it says nothing


def work(run):
    if not len(run.read("reading")):
        return
    now = Map(run)
    longest = min(WEEKS, max(BACK - now.first - LEAST, FEWEST))

    def rehearse(weeks):
        past = Map(run.at(run.today - pd.Timedelta(weeks=weeks)))
        f = play(past, weeks)
        legs = pd.MultiIndex.from_arrays([past.items[f.links.to], past.places[f.links.source], past.places[f.links.to]])
        s, day = now.shipments, past.begin
        total = lambda a, b: s[(s.ordered >= a) & (s.ordered < b)].groupby(["item", "from", "to"]).pieces.sum().reindex(legs, fill_value=0).to_numpy(float)
        first = np.array([past.role[p] for p in past.places[f.links.source]])
        far = np.isin(first, ["supplier"]) if (first == "supplier").any() else np.ones(len(first), bool)                 # what is bought is hardest, and matters most
        real, before = total(day, day + pd.Timedelta(weeks=weeks))[far], total(day - pd.Timedelta(weeks=weeks), day)[far]
        low, middle, high = ranges(f.sent.sum(axis=2))[:, far]
        worth = np.nan_to_num(now.costs("price")[now.at(legs.get_level_values(0), legs.get_level_values(1))], nan=0)[far]
        worth = worth if worth.any() else np.ones(len(real))
        off = lambda x: float((np.abs(x - real) * worth).sum() / max((real * worth).sum(), 1e-9))
        return past.run.today, weeks, off(middle), off(before), float(((real >= low) & (real <= high)).mean()), len(real)
    run.write("rehearsed", run.share("weeks", [w for w in sorted({longest, max(longest // 2, FEWEST)}, reverse=True) if BACK - now.first - w >= LEAST // 3], rehearse, heavy=True))
