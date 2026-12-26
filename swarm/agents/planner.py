"""Planner: from what customers should want back to what has to be made, sent and bought.

Reads   reading, recipes, the forecast of the sales, and the files that the Mapper chose
Writes  plan: for each item and leg, and for each thing that is made, how much in the next half year and in the next four weeks, each as a range
        plan_weeks: the same for what is bought and made, added up from week to week
        short: what should run out where, how likely that is, and from which week
Cares   about how sure it is. It plays the next weeks many times, each time with other sales and other arrivals, see tools/playing.py
"""
import numpy as np
import pandas as pd

from ..tools.network import OUTSIDE, Map
from ..tools.playing import play, ranges

WEEKS, SOON, FUTURES = 26, 4, 60
LARGE = 4000                                    # things that move. With more of them fewer futures have to do
LIKELY, MISSED = .2, .05                        # a line in `short` needs this chance that this share of what is wanted in a week is not there
ROWS = 400


def work(run):
    if not len(run.read("reading")):
        return
    m = Map(run)
    f = play(m, WEEKS, FUTURES if len(m.links) < LARGE else FUTURES // 2)
    s, half = m.shipments, m.begin - pd.Timedelta(weeks=WEEKS)
    before = s[s.ordered >= half].groupby(["to_cell", "from_cell"]).pieces.sum()
    source, to = f.links.source.to_numpy(), f.links.to.to_numpy()
    bought = np.array([m.role[p] == "supplier" for p in m.places[source]])
    quick = (f.used != f.links.way.to_numpy()[None, :, None]) & (f.sent > 0)
    share = (f.sent * quick).sum(axis=(0, 2)) / np.maximum(f.sent.sum(axis=(0, 2)), 1e-9)
    total, soon = ranges(f.sent.sum(axis=2)), ranges(f.sent[:, :, :SOON].sum(axis=2))
    out = [("buy" if bought[k] else "send", m.items[to[k]], m.places[source[k]], m.places[to[k]], m.ways.by[f.links.way[k]], *total[:, k], before.get((to[k], source[k]), 0), *soon[:, k], share[k])
           for k in range(len(f.links)) if total[2, k] > 0]
    weekly = [("buy", m.items[to[k]], m.places[source[k]], m.places[to[k]], f.sent[:, k]) for k in np.flatnonzero(bought)]
    made, had = m.made.any(axis=1), m.made[:, -WEEKS:].sum(axis=1)
    fed = np.isin(np.arange(len(m.cells)), m.parts.part) & ~np.isin(np.arange(len(m.cells)), to) & ~made                 # used, but no file says where it comes from
    for what, cells, x, last in (("make", np.flatnonzero(made), f.made, had), ("buy", np.flatnonzero(fed), f.needs, m.asked[:, -WEEKS:].sum(axis=1))):
        for c in cells:
            all_, now = ranges(x[:, c].sum(axis=1)), ranges(x[:, c, :SOON].sum(axis=1))
            if all_[2] > 0:
                out.append((what, m.items[c], OUTSIDE if what == "buy" else "", m.places[c], "", *all_, last[c], *now, 0))
                weekly.append((what, m.items[c], OUTSIDE if what == "buy" else "", m.places[c], x[:, c]))
    run.write("plan", out)
    weeks = m.begin + pd.to_timedelta(7 * np.arange(WEEKS), unit="D")
    run.write("plan_weeks", [(what, item, a, b, day, *x) for what, item, a, b, y in weekly for day, x in zip(weeks, ranges(y.cumsum(axis=1)).T)])
    run.write("short", runs_out(m, f, weeks))


def runs_out(m, f, weeks):
    """Where customers should not get what they want: how likely, from which week, and how many pieces in the futures in which it happens."""
    want = f.sold + f.missed
    usual = want.mean(axis=(0, 2))
    bad = f.missed > MISSED * np.maximum(want, usual[None, :, None])
    ever, first = bad.any(axis=2), bad.argmax(axis=2)
    chance = ever.mean(axis=0)
    way = m.shipments[m.shipments.arrived.isna()].groupby("to_cell").pieces.sum()
    rows = []
    for c in np.flatnonzero((chance >= LIKELY) & m.sells.any(axis=1)):
        rows.append((m.items[c], m.places[c], chance[c], weeks[int(np.median(first[ever[:, c], c]))], f.missed[ever[:, c], c].sum(axis=1).mean(), m.stock[c, -1], way.get(c, 0)))
    return sorted(rows, key=lambda r: -r[2] * r[4])[:ROWS]
