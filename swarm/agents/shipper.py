"""Shipper: when does everything arrive that is on its way?

Reads   reading, recipes, and the file with what moved
Writes  arrivals: for each open shipment an early, a likely and a late date. Eight of ten should come between the early and the late one
Cares   about how it is sent, because a ship and a plane have nothing in common

A range comes from real shipments: those on the same leg by the same way that took longer than this one already has. See tools/trips.py.
"""
import numpy as np
import pandas as pd

from ..tools.network import Map
from ..tools.playing import HIGH, LOW, arrivals

FUTURES = 200


def work(run):
    if not len(run.read("reading")):
        return
    m = Map(run)
    open_, _, days = arrivals(m, FUTURES)
    if not len(open_):
        return
    low, middle, high = np.quantile(days, [LOW, .5, HIGH], axis=1)
    on = lambda d: run.today + pd.to_timedelta(np.ceil(d), unit="D")
    out = pd.DataFrame({"item": open_["item"], "from": open_["from"], "to": open_["to"], "by": open_["by"], "pieces": open_.pieces, "ordered": open_.ordered, "low": on(low), "middle": on(middle), "high": on(high)})
    run.write("arrivals", out.sort_values("middle"))
