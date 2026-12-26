"""Splitter: which plant should make what, who should buy where, and who should get it from which plant?

Reads   reading, recipes, plan, and the files that the Mapper chose, with what things cost
Writes  splits: today's split and cheaper ones, what each saves, and what customers would miss
        split_links: who gets what from whom in each of them
        stops: what customers would miss if a plant stood still for six weeks
Cares   about what a cheaper split does to customers. Everybody has to get used to it, and if one plant makes more, more is lost when it stops

Each split is played before anybody changes anything: in a day, or slowly. It needs a file that says what sending, buying or making costs. Without scipy it only looks at today's split.
"""
import numpy as np
import pandas as pd

from ..tools.costs import cheapest, freight, steady
from ..tools.network import Map
from ..tools.playing import limits, play

WEEKS, SLOWLY, STOP, AFTER = 26, 13, (32, 37), 9        # weeks that are planned, weeks in which a new split takes over, the weeks in which a plant stands still, and the weeks after it that count too
FULL, FUTURES = .9, 12                                  # the share of its machines that a plant should not go over
WORTH = .005                                            # a split that saves less is not worth a line
LARGE = 4000                                            # links. With more it would take too long
TODAY, CHEAPEST, EVEN = "as it is today", "cheapest", "cheapest, and no plant makes more than today"


def work(run):
    if not len(run.read("reading")):
        return
    m = Map(run)
    costs = [m.costs("price"), m.costs("cost"), m.shipments.freight.to_numpy()]
    plants = np.unique(m.place[m.made.any(axis=1)])
    if all(np.isnan(x).all() for x in costs) or len(m.links) > LARGE:
        return
    f = play(m, WEEKS, FUTURES)
    demand, piece = (f.sold + f.missed).sum(axis=2).mean(axis=0), freight(m)
    before, load, _ = steady(m, demand, m.links, piece)
    limit, top = limits(m)
    room = np.where(np.isfinite(limit), limit, top) * WEEKS * FULL
    each = np.bincount(m.place, load, len(m.names))
    splits = {TODAY: m.links, CHEAPEST: cheapest(m, demand, np.maximum(room, each)), EVEN: cheapest(m, demand, np.minimum(room, each * 1.05)) if len(plants) > 1 else None}
    rows, links, stops = [], [], []
    for how, new in splits.items():
        if new is None or before <= 0:
            continue
        cost, made, sent = steady(m, demand, new, piece)
        if how != TODAY and cost > (1 - WORTH) * before:
            continue
        missed = lambda x, a=0, b=WEEKS: float(x.missed[:, :, a:b].sum() / max((x.sold + x.missed)[:, :, a:b].sum(), 1e-9))
        calm = play(m, STOP[1] + AFTER + 1, FUTURES, links=new, slowly=SLOWLY)
        rows.append((how, cost / WEEKS, 1 - cost / before, missed(play(m, WEEKS, FUTURES, links=new)), missed(calm)))
        links += [(how, m.items[r.to], m.places[r.source], m.places[r.to], r.share, m.ways.by[r.way], x / WEEKS) for r, x in zip(new.itertuples(), sent) if x > 0]
        links += [(how, m.items[c], "", m.places[c], 1., "", made[c] / WEEKS) for c in np.flatnonzero(made > 0)]
        for p in plants:
            if m.names[p].startswith("("):
                continue
            x = play(m, STOP[1] + AFTER + 1, FUTURES, links=new, slowly=SLOWLY, closed=[(p, *STOP)])
            stops += lost(m, how, m.names[p], x, calm)
    run.write("splits", rows)
    run.write("split_links", links)
    run.write("stops", stops)


def lost(m, how, plant, x, calm):
    """What customers miss in all, and in each store, because a plant stood still, and after how many weeks that begins."""
    more = np.maximum((x.missed - calm.missed).mean(axis=0)[:, STOP[0]:], 0)
    want = (calm.sold + calm.missed).mean(axis=0)[:, STOP[0]:]
    out = [(how, plant, "", more.sum() / max(want.sum(), 1e-9), np.nan, more.sum())]
    for p in np.unique(m.place[m.sells.any(axis=1)]):
        a, b = more[m.place == p].sum(axis=0), want[m.place == p].sum(axis=0)
        if a.sum() > .005 * b.sum():
            out.append((how, plant, m.names[p], a.sum() / b.sum(), int((a > .02 * b).argmax()), a.sum()))
    return out
