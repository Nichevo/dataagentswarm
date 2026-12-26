"""Plays the next weeks of a network many times, from the customers in every store back to the suppliers in every country.

There is only one rule, and it is the same for a store, a warehouse and a plant: have as many weeks of demand in stock and on order as
you always had. It is used step by step, from the customers back. What a store orders is demand for its warehouse, what a warehouse
orders is demand for the plants, and what a plant makes is demand for its materials, by the recipe.

What differs from future to future comes from the past: how far off the forecast was, and how long each way on each leg took.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from mapping import arrivals

LOW, HIGH = .1, .9                                      # the range holds eight of ten futures
LEVEL = 13                                              # weeks of sales from which the level of the forecast comes
WIDER = 2.                                              # the past of one company holds only a few half years, and what could not be delivered is in no file. So the range is made wider, by a factor that was right for eight practice networks
REACHED = 4                                             # so many weeks at the very top, and the top is a limit


@dataclass
class Futures:
    links: pd.DataFrame                                 # those of today and those of the new split
    bought: np.ndarray                                  # futures x links x weeks: pieces that are sent
    made: np.ndarray                                    # futures x items x places x weeks
    sold: np.ndarray                                    # the same: what customers got
    missed: np.ndarray                                  # and what they did not
    stock: np.ndarray
    used: np.ndarray                                    # futures x links x weeks: which way (a row of m.ways)


def wave(dates):
    day = pd.DatetimeIndex(dates).dayofyear.to_numpy() / 365.25 * 2 * np.pi
    return np.stack([np.sin(day), np.cos(day)], axis=1)


def shape_of_year(m, ahead):
    """The time of year for each item, as one smooth wave: items x (weeks of the past and to come). As far as the noise lets it be seen."""
    total, n = m.sells.sum(axis=1), m.sells.shape[2]
    dates = m.today + pd.to_timedelta(7 * (np.arange(n + ahead) - n), unit="D")
    w, on = wave(dates), total.sum(axis=1) > 0
    x = np.concatenate([np.ones((n, 1)), np.linspace(-1, 1, n)[:, None], w[:n]], axis=1)
    y = np.log(np.maximum(total[on], .5))
    c, *_ = np.linalg.lstsq(x, y.T, rcond=None)
    rest = y.T - x @ c
    steady = (rest.reshape(-1, 4 if n % 4 == 0 else 1, on.sum()).mean(axis=1) ** 2).mean(axis=0) * np.linalg.inv(x.T @ x)[2, 2] * (4 if n % 4 == 0 else 1) * 2                        # noise that lasts for weeks counts more
    size = (c[2:] ** 2).sum(axis=0)
    out = np.ones((len(m.items), n + ahead))
    out[on] = np.exp(w @ (c[2:] * np.maximum(1 - steady * 2 / np.maximum(size, 1e-9), 0))).T
    return out


def wishes(m, weeks, many, rng, on=True):
    """What customers will want: futures x items x places x weeks. The forecast, times how far off it was at a moment in the past."""
    n, shape = m.sells.shape[2], shape_of_year(m, weeks)[:, None]
    flat = m.sells / shape[:, :, :n]
    said = flat[:, :, -LEVEL:].mean(axis=2, keepdims=True) * shape[:, :, n:]
    if not on:
        return np.repeat(said[None], many, axis=0)
    moments = np.arange(LEVEL, n - weeks + 1, 3)
    level = np.stack([flat[:, :, o - LEVEL:o].mean(axis=2) for o in moments])
    alone = np.stack([flat[:, :, o:o + weeks] for o in moments]) / np.maximum(level[:, :, :, None], 1e-9)
    mixed = alone[rng.integers(0, len(moments), many)]                                      # every item and store at the same moment in the past
    return np.where(level.mean(axis=0)[None, :, :, None] > 0, said[None] * np.where(np.isfinite(mixed), mixed, 1), 0)


def depth(m):
    """How many steps each item in each place is away from the customers. Those further away have to wait for the orders of the others."""
    d, made = np.where(m.sells.any(axis=2), 0, -1), m.made.any(axis=2)
    for _ in range(12):
        new = d.copy()
        np.maximum.at(new, (m.links["item"], m.links["from"]), np.where(d[m.links["item"], m.links["to"]] >= 0, d[m.links["item"], m.links["to"]] + 1, -1))
        for i, j in zip(*np.nonzero(m.recipe)):
            new[j] = np.maximum(new[j], np.where(made[i] & (d[i] >= 0), d[i] + 1, -1))
        if (new == d).all():
            break
        d = new
    return d


def limits(m):
    """What each plant can make in a week, if it ever got there. And the most that it ever made."""
    week = m.made.sum(axis=0)
    top = week.max(axis=1)
    return np.where((week >= top[:, None] * .995).sum(axis=1) >= REACHED, top, np.inf), top


def durations(m):
    """For each way on each leg: after how many weeks something could be used that was ordered, oldest first."""
    s = m.shipments.dropna(subset=["arrived"]).sort_values("arrived")
    after = (s.ordered.dt.dayofweek + (s.arrived - s.ordered).dt.days) // 7 + 1
    found = {k: x.to_numpy() for k, x in after.groupby([s["from"], s["to"], s["by"]])}
    return [found[tuple(k)][-300:] for k in m.ways[["from", "to", "by"]].itertuples(index=False)]


def hurries(m):
    """Under how many weeks of stock something goes by the fast way, where there is one. Found in what flew and what did not."""
    s = m.shipments.merge(m.ways[["from", "to", "by", "days"]])
    legs = s.groupby(["from", "to"]).days
    s["fast"], s["week"] = s.days <= legs.transform("min"), (s.ordered - m.today).dt.days // 7 + m.stock.shape[2]
    s = s[(legs.transform("nunique") > 1) & (s.week >= m.window)]
    if not s.fast.any():
        return 0.
    total, fast, week = np.concatenate([np.zeros((*m.asked.shape[:2], 1)), m.asked.cumsum(axis=2)], axis=2), s.fast.to_numpy(), s.week.to_numpy()
    rate = (total[s["item"], s["to"], week + 1] - total[s["item"], s["to"], week + 1 - m.window]) / m.window
    left = m.stock[s["item"], s["to"], week] / np.maximum(rate, 1e-9)
    tries = np.unique(np.quantile(left, np.linspace(0, .5, 60)))
    return float(tries[np.argmax([((left < x) == fast).mean() for x in tries])])


def waits(m, links):
    """The longest of the ways by which each item comes to each place, in weeks. That is what it has to have in stock and on order on top of what it keeps."""
    days, out = m.ways.set_index(["from", "to", "by"]).days, np.zeros((len(m.items), len(m.places)))
    np.maximum.at(out, (links["item"], links["to"]), days.reindex(pd.MultiIndex.from_frame(links[["from", "to", "by"]])).fillna(0).to_numpy() / 7)
    return out


def both(old, new):
    """The links of two splits together, with the share in each."""
    x = old.merge(new, on=["item", "from", "to"], how="outer", suffixes=(" old", ""))
    x["by"] = x.by.fillna(x["by old"])
    return x[["item", "from", "to", "by"]], x["share old"].fillna(0).to_numpy(), x["share"].fillna(0).to_numpy()


def play(m, weeks=26, many=60, seed=0, wanted=None, links=None, slowly=0, closed=(), surprises=True, limit=None):
    """`links` is another split, that takes over in `slowly` weeks. `closed` has (place, first week, last week) in which nothing leaves it and nothing is made there. `wanted` is what customers want, if that is known."""
    rng, new = np.random.default_rng(seed), m.links if links is None else links
    links, from_share, to_share = both(m.links, new)
    n, places = len(m.items), len(m.places)
    want = wishes(m, weeks, many, rng, surprises) if wanted is None else np.repeat(wanted[None], many, axis=0)
    want = np.round(want)
    coming = np.zeros((many, n, places, weeks + 60))
    open_, when = arrivals(m, many, seed)
    if not surprises:
        when = np.repeat(np.median(when, axis=1, keepdims=True), many, axis=1).astype(int)
    f = np.arange(many)[:, None]
    np.add.at(coming, (f, open_["item"].to_numpy()[None], open_["to"].to_numpy()[None], np.minimum(when, weeks + 59).T), open_.pieces.to_numpy()[None])
    just = m.shipments[m.shipments.arrived >= m.today - pd.Timedelta(weeks=1)]                       # came last week, and is not in the stock of that week
    np.add.at(coming, (slice(None), just["item"].to_numpy(), just["to"].to_numpy(), 0), just.pieces.to_numpy())
    coming[:, :, :, 0] += m.made[:, :, -1]
    stock, steps = np.repeat(m.stock[None, :, :, -1], many, axis=0), depth(m)
    asked = np.concatenate([np.repeat(m.asked[None, :, :, -m.window:], many, axis=0), np.zeros((many, n, places, weeks))], axis=3)
    item, source, to = (links[c].to_numpy() for c in ("item", "from", "to"))
    keeps = m.keeps
    if new is not m.links:                                                                  # another split takes another time
        old, now, there = waits(m, m.links), waits(m, new), m.keeps > 0
        usual = np.array([np.median((m.keeps - old)[there[:, p], p]) if there[:, p].any() else 0 for p in range(places)])
        keeps = np.where(now > 0, np.where(there, m.keeps - old, usual) + now, m.keeps)
    has_stock, makes = ~np.isin(np.arange(places), [p for p in range(places) if m.role(p) == "supplier"]), m.made.any(axis=2)
    top, urgent, took = limits(m)[0] if limit is None else limit, hurries(m), durations(m)
    # The usual way of each link, and the fast one if the leg has it
    leg = {k: g for k, g in m.ways.reset_index().groupby(["from", "to"])}
    usual = np.array([leg[a, b].set_index("by")["index"].get(by, leg[a, b].sort_values("share")["index"].iloc[-1]) for a, b, by in zip(source, to, links["by"])])
    fast = np.array([g.sort_values("days")["index"].iloc[0] if len(g := leg[a, b]) > 1 else -1 for a, b in zip(source, to)])
    luck, lately = rng.random((many, len(m.ways))), rng.random((many, len(m.ways))) < .5
    many_took, longest = np.array([len(x) for x in took]), max(len(x) for x in took)
    table = np.stack([np.concatenate([x, np.full(longest - len(x), x[-1])]) for x in took])
    middle = np.array([int(np.median(x)) for x in took])
    log = Futures(links, np.zeros((many, len(links), weeks)), *(np.zeros((many, n, places, weeks)) for _ in range(4)), np.zeros((many, len(links), weeks), int))
    groups = [(np.flatnonzero(steps[item, to] == d), np.argwhere(makes & (steps == d))) for d in range(steps.max() + 1)]
    for t in range(weeks):
        stock = stock + coming[:, :, :, t]
        coming[:, :, :, t] = 0
        sold = np.minimum(stock, want[:, :, :, t])
        stock = stock - sold
        log.sold[:, :, :, t], log.missed[:, :, :, t] = sold, want[:, :, :, t] - sold
        asked[:, :, :, m.window + t] += want[:, :, :, t]
        share = from_share + (to_share - from_share) * min(t / slowly, 1) if slowly else to_share
        shut = [p for p, a, b in closed if a <= t <= b]
        room = np.repeat(top[None].astype(float), many, axis=0)
        way_in = coming.sum(axis=3)
        for sends, mades in groups:
            rate = asked[:, :, :, t + 1:m.window + t + 1].mean(axis=3)
            need = np.maximum(rate * keeps - stock - way_in, 0)
            if len(mades):
                i, p = mades.T
                amount = need[:, i, p] * ~np.isin(p, shut)
                total = np.stack([np.bincount(p, x, places) for x in amount])
                amount = amount * np.minimum(1, room / np.maximum(total, 1e-9))[:, p]
                parts = np.zeros((many, n, places))
                for q in np.unique(p):
                    parts[:, :, q] = amount[:, p == q] @ m.recipe[i[p == q]]
                asked[:, :, :, m.window + t] += parts
                enough = np.minimum(1, np.where(parts > 0, stock / np.maximum(parts, 1e-9), 1))
                runs = np.stack([enough[:, m.recipe[a] > 0, b].min(axis=1) if m.recipe[a].any() else np.ones(many) for a, b in zip(i, p)], axis=1)
                amount = np.floor(amount * runs)
                for q in np.unique(p):
                    stock[:, :, q] = np.maximum(stock[:, :, q] - amount[:, p == q] @ m.recipe[i[p == q]], 0)
                room = np.maximum(room - np.stack([np.bincount(p, x, places) for x in amount]), 0)
                log.made[:, i, p, t] = amount
                coming[:, i, p, t + 1] += amount
                way_in[:, i, p] += amount
            if len(sends):
                i, a, b = item[sends], source[sends], to[sends]
                ask = np.round(need[:, i, b] * share[sends])
                total = np.zeros((many, n, places))
                np.add.at(total, (f, i[None], a[None]), ask)
                asked[:, :, :, m.window + t] += total * has_stock
                there = np.where(has_stock, stock, np.inf)
                there[:, :, shut] = 0
                go = np.floor(ask * np.minimum(1, there / np.maximum(total, 1e-9))[:, i, a])
                out = np.zeros((many, n, places))
                np.add.at(out, (f, i[None], a[None]), go)
                stock = stock - out * has_stock
                way = np.where((fast[sends] >= 0) & (stock[:, i, b] < urgent * rate[:, i, b]), fast[sends], usual[sends])
                p = np.abs(luck[f, way] + rng.uniform(-.06, .06, way.shape))
                p = np.where(lately[f, way], 1 - np.minimum(20 / many_took[way], 1) * (1 - p), p)
                last = table[way, np.clip((np.where(p > 1, 2 - p, p) * many_took[way]).astype(int), 0, many_took[way] - 1)] if surprises else middle[way]
                np.add.at(coming, (f, i[None], b[None], np.minimum(t + last, weeks + 59)), go)
                np.add.at(way_in, (f, i[None], b[None]), go)
                log.bought[:, sends, t], log.used[:, sends, t] = go, way
        log.stock[:, :, :, t] = stock
    return log


def ranges(x):
    """Low, middle and high over the futures (the first axis)."""
    low, middle, high = np.quantile(x, [LOW, .5, HIGH], axis=0)
    return np.stack([np.maximum(middle - (middle - low) * WIDER, 0), middle, middle + (high - middle) * WIDER])
