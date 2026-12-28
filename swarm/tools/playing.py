"""Playing: the next weeks of a network, many times over, from the customers in every store back to the suppliers in every country.

    f = play(m, weeks=26, many=40)              m is a Map, see network.py
    ranges(f.sent.sum(axis=2))                  low, middle and high of what goes over each link

There is one rule for everybody, a store, a warehouse and a plant: have as many weeks of demand in stock and on order as you always had, and order when you always did. It is used step by step, from the
customers back. What a store orders is demand for its warehouse, what a warehouse orders is demand for the plants, and what a plant makes is demand for its materials.

What differs from future to future comes from the past: how far off a forecast was, and how long each way on each leg took.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import trips
from .network import BACK, add

LOW, HIGH = .1, .9                              # the range holds eight of ten futures
LEVEL = 13                                      # weeks of sales from which the level of the forecast comes
WIDER = 2.4                                     # the past of one company holds only a few half years, and what could not be delivered is in no file. So the range is made wider, by a factor that was right for twenty practice networks
REACHED = 4                                     # so many weeks at the very top, and the top is a limit
FAR = 40                                        # weeks after the last one that something can arrive in


@dataclass
class Futures:
    links: pd.DataFrame                         # those of today and those of another split
    sent: np.ndarray                            # futures x links x weeks: pieces that leave
    used: np.ndarray                            # the same: which way they go (a row of m.ways)
    made: np.ndarray                            # futures x cells x weeks
    sold: np.ndarray                            # the same: what customers got
    missed: np.ndarray                          # and what they did not
    stock: np.ndarray
    needs: np.ndarray                           # what customers, other places and production ask for


def ranges(x, wider=WIDER):
    """Low, middle and high over the futures (the first axis)."""
    low, middle, high = np.quantile(x, [LOW, .5, HIGH], axis=0)
    return np.stack([np.maximum(middle - (middle - low) * wider, 0), middle, middle + (high - middle) * wider])


def shape_of_year(m, ahead):
    """The time of year for each item, as one smooth wave: cells x (weeks of the past and to come). As far as the noise lets it be seen."""
    items, code = np.unique(m.items, return_inverse=True)
    total, first = np.zeros((len(items), BACK)), m.first
    np.add.at(total, code, m.sells)
    total, n = total[:, first:], BACK - first
    day = (m.begin + pd.to_timedelta(7 * (np.arange(n + ahead) - n), unit="D")).dayofyear.to_numpy() / 365.25 * 2 * np.pi
    w, use, out = np.stack([np.sin(day), np.cos(day)], axis=1), total.sum(axis=1) > 0, np.ones((len(items), BACK + ahead))
    if n >= 78 and use.any():                                                               # less than a year and a half cannot tell the time of year from a trend
        x = np.concatenate([np.ones((n, 1)), np.linspace(-1, 1, n)[:, None], w[:n]], axis=1)
        y = np.log(np.maximum(total[use], .5)).T
        c, *_ = np.linalg.lstsq(x, y, rcond=None)
        rest = (y - x @ c)[n % 4:].reshape(-1, 4, use.sum()).mean(axis=1)                   # noise that lasts for weeks counts more
        noise = (rest ** 2).mean(axis=0) * np.linalg.inv(x.T @ x)[2, 2] * 8
        wave = np.exp(w @ (c[2:] * np.maximum(1 - noise * 2 / np.maximum((c[2:] ** 2).sum(axis=0), 1e-9), 0))).T
        out[np.ix_(use, np.arange(first, BACK + ahead))] = wave
    return out[code].astype(np.float32)


def expected(m, weeks):
    """What customers should want: cells x weeks. The swarm's own forecast as far as it goes, and after that the same level with the time of year."""
    shape = shape_of_year(m, weeks)
    flat = m.sells / shape[:, :BACK]
    said = flat[:, -LEVEL:].mean(axis=1, keepdims=True) * shape[:, BACK:]
    known = m.forecast()
    if known is not None and (k := min(known.shape[1], weeks)) >= 4:
        level = known[:, :k].sum(axis=1) / np.maximum(said[:, :k].sum(axis=1), 1e-9)
        said = np.where(said[:, :k].sum(axis=1, keepdims=True) > 0, said * np.minimum(level, 5)[:, None], 0)
        said[:, :k] = known[:, :k]
    return said, flat


def wishes(m, weeks, many, rng, surprises=True):
    """What customers will want: futures x cells x weeks. The forecast, times how far off one was at some moment in the past, the same moment for every item and store."""
    said, flat = expected(m, weeks)
    if not surprises:
        return np.repeat(said[None], many, axis=0).astype(np.float32)
    moments = np.arange(m.first + LEVEL, BACK - weeks + 1, 3)
    if len(moments) < 3:                                                                    # a short past: shorter stretches of it, one after the other
        moments = np.arange(max(BACK - 60, LEVEL), BACK - 4, 2)
    out = np.zeros((many, *said.shape), np.float32)
    which = rng.integers(0, len(moments), many)
    for k in np.unique(which):
        o = moments[k]
        real = flat[:, o:o + weeks]
        ratio = real / np.maximum(flat[:, max(o - LEVEL, 0):o].mean(axis=1, keepdims=True), 1e-9)
        if ratio.shape[1] < weeks:
            ratio = np.concatenate([ratio, np.repeat(ratio.mean(axis=1, keepdims=True), weeks - ratio.shape[1], axis=1)], axis=1)
        out[which == k] = said * np.where(flat[:, max(o - LEVEL, 0):o].any(axis=1, keepdims=True), np.minimum(ratio, 20), 1)
    return out


def depth(m):
    """How many steps each cell is away from the customers. Those further away have to wait for the orders of the others."""
    d, made = np.where(m.sells.any(axis=1), 0, -1), m.made.any(axis=1)
    a, b, i, j = (x.to_numpy() for x in (m.links.source, m.links.to, m.parts.part, m.parts["into"]))
    for _ in range(12):
        new = d.copy()
        np.maximum.at(new, a, np.where(d[b] >= 0, d[b] + 1, -1))
        np.maximum.at(new, i, np.where(made[j] & (d[j] >= 0), d[j] + 1, -1))
        if (new == d).all():
            break
        d = new
    return d


def limits(m):
    """What each place can make in a week, if it ever got there, and the most that it ever made."""
    week = np.zeros((len(m.names), BACK))
    np.add.at(week, m.place, m.made)
    top = week.max(axis=1)
    return np.where((week >= top[:, None] * .995).sum(axis=1) >= REACHED, top, np.inf), top


def durations(m):
    """For each way on each leg: after how many weeks something could be used that was ordered, oldest first."""
    s = m.shipments.dropna(subset=["arrived"]).sort_values("arrived")
    after = (s.ordered.dt.dayofweek - m.begin.dayofweek) % 7 + (s.arrived - s.ordered).dt.days
    found, usual = {k: x.to_numpy() for k, x in (after // 7 + m.lag).groupby(s.way)}, int(max(after.median() // 7 + m.lag, m.lag)) if len(s) else m.lag
    return [found.get(k, np.array([usual]))[-300:] for k in range(len(m.ways))]


def hurries(m):
    """Under how many weeks of stock something goes by the fast way, where there is one. Found in what flew and what did not."""
    s = m.shipments.assign(usual=m.ways.days.to_numpy()[m.shipments.way])
    legs = s.groupby(["from", "to"]).usual
    s["fast"], s["week"] = s.usual <= legs.transform("min"), (s.ordered - m.begin).dt.days // 7 + BACK
    s = s[(legs.transform("nunique") > 1) & (s.week >= max(m.window, m.first)) & (s.week < BACK)]
    if not s.fast.any():
        return 0.
    total, fast, week = np.concatenate([np.zeros((len(m.cells), 1)), m.asked.cumsum(axis=1, dtype=float)], axis=1), s.fast.to_numpy(), s.week.to_numpy()
    rate = (total[s.to_cell, week + 1] - total[s.to_cell, week + 1 - m.window]) / m.window
    left = m.stock[s.to_cell, week] / np.maximum(rate, 1e-9)
    tries = np.unique(np.quantile(left, np.linspace(0, .5, 60)))
    return float(tries[np.argmax([((left < x) == fast).mean() for x in tries])])


def arrivals(m, many, seed=0):
    """What is on its way, and in how many weeks it can be used: shipments x futures."""
    recent = m.shipments[m.shipments.ordered >= m.begin - pd.Timedelta(weeks=60)]
    rows, days = trips.arrivals(recent, m.begin, m.stages, ["from", "to", "by"], many, seed)
    return recent.iloc[rows], np.floor(days / 7).astype(int) + m.lag, days


def waits(m, links):
    """The longest of the ways by which each cell gets its things, in weeks. That is what it has to have in stock and on order on top of what it keeps."""
    out = np.zeros(len(m.cells))
    np.maximum.at(out, links.to, m.ways.days.to_numpy()[links.way] / 7)
    return out


def both(old, new):
    """The links of two splits together, with the share in each."""
    x = old.merge(new, on=["to", "source"], how="outer", suffixes=(" old", ""))
    x["way"] = x.way.fillna(x["way old"]).astype(int)
    return x[["to", "source", "way"]], x["share old"].fillna(0).to_numpy(), x["share"].fillna(0).to_numpy()


def gather(x, to, size):
    """Adds up the columns of x (futures x some) that have the same number in `to`: futures x size."""
    n = len(x)
    return np.bincount((to + size * np.arange(n)[:, None]).ravel(), x.ravel(), n * size).reshape(n, size).astype(np.float32)


def kept_with(m, links):
    """How many weeks each cell keeps with another split, because that takes another time."""
    old, now, there = waits(m, m.links), waits(m, links), m.keeps > 0
    usual = np.array([np.median((m.keeps - old)[there & (m.place == p)]) if (there & (m.place == p)).any() else 0 for p in range(len(m.names))])
    return np.where(now > 0, np.where(there, m.keeps - old, usual[m.place]) + now, m.keeps)


class Shipping:
    """Which way each shipment goes, and in how many weeks it could be used. That is as long as one of the last shipments on that way took, and in one future everything is quicker than in another."""

    def __init__(self, m, links, many, rng, surprises):
        ways = m.ways.reset_index()
        quick = ways.sort_values("days").groupby(["from", "to"])["index"].agg(["first", "size"])
        quick = quick["first"].where(quick["size"] > 1, -1)                                 # only if the leg has more than one way
        leg = pd.MultiIndex.from_arrays([m.places[links.source], m.places[links.to]])
        self.usual, self.fast, self.urgent = links.way.to_numpy(), quick.reindex(leg).fillna(-1).to_numpy(int), hurries(m)
        self.luck, self.lately, self.rng, self.surprises = rng.random((many, len(ways))), rng.random((many, len(ways))) < .5, rng, surprises
        took = durations(m)
        self.many, longest = np.array([len(x) for x in took]), max(len(x) for x in took)
        self.took = np.stack([np.concatenate([x, np.full(longest - len(x), x[-1])]) for x in took])
        self.middle = np.array([int(np.median(x)) for x in took])

    def way(self, links, stock, rate):
        """The usual way of each link, or the fast one if there is one and stock is low."""
        return np.where((self.fast[links] >= 0) & (stock < self.urgent * rate), self.fast[links], self.usual[links])

    def weeks(self, way):
        f, many = np.arange(len(way))[:, None], self.many[way]
        p = np.abs(self.luck[f, way] + self.rng.uniform(-.06, .06, way.shape))
        p = np.where(self.lately[f, way], 1 - np.minimum(20 / many, 1) * (1 - p), p)        # in half of the futures it goes on as in the last twenty shipments
        took = self.took[way, np.clip((np.where(p > 1, 2 - p, p) * many).astype(int), 0, many - 1)] if self.surprises else self.middle[way]
        return np.maximum(took, 1)                                                          # a delivery within the week is there from the next one on


class Play:
    """Where everything is, in every future: futures x cells, and for each week if it says so, with the weeks first."""

    def __init__(self, m, links, weeks, many, seed, want, keeps, top, surprises):
        self.m, self.keeps, self.top, self.want, self.window = m, keeps, top, want, m.window
        self.to, self.source, self.size, self.places = links.to.to_numpy(), links.source.to_numpy(), len(m.cells), len(m.names)
        self.coming, self.end, self.row = np.zeros((weeks + FAR + 1, many, self.size), np.float32), weeks + FAR, np.arange(many)[:, None] * self.size
        on_way, when, _ = arrivals(m, many, seed)
        if not surprises:
            when = np.repeat(np.median(when, axis=1, keepdims=True), many, axis=1).astype(int)
        self.arrives(np.minimum(when, self.end).T, on_way.to_cell.to_numpy(), on_way.pieces.to_numpy(np.float32))
        if m.lag:                                                                           # what came last week is not in the stock of that week
            just = m.shipments[m.shipments.arrived >= m.begin - pd.Timedelta(weeks=1)]
            self.arrives(np.zeros((many, len(just)), int), just.to_cell.to_numpy(), just.pieces.to_numpy(np.float32))
        self.coming[0] += m.made[:, -1] * m.has_stock
        self.on_way, self.stock = self.coming.sum(axis=0), np.repeat(m.stock[None, :, -1], many, axis=0)
        self.asked = np.concatenate([np.repeat(m.asked.T[BACK - m.window:, None], many, axis=1), np.zeros((weeks, many, self.size), np.float32)])
        self.before = self.asked[:m.window].sum(axis=0, dtype=float)                        # what was asked for in the last weeks, without this one
        self.pi, self.pj, self.much, self.again = m.parts["into"].to_numpy(), m.parts.part.to_numpy(), m.parts.much.to_numpy(np.float32), m.trigger[m.place]

    def arrives(self, week, cell, pieces):
        add(self.coming.reshape(len(self.coming), -1), week, self.row + cell, pieces)

    def begins(self, t):
        """What comes in is there, and customers buy. Returns what they got."""
        self.before -= self.asked[t]
        self.now = self.asked[self.window + t]                                              # what is asked for this week. Orders are added to it below
        self.stock += self.coming[t]
        self.on_way -= self.coming[t]
        sold = np.minimum(self.stock, self.want[t])
        self.stock -= sold
        self.now += self.want[t]
        return sold

    def ends(self):
        self.before += self.now
        self.stock = np.maximum(self.stock, 0)

    def rate(self, cells):
        """What is asked for in a week, lately."""
        return ((self.before[:, cells] + self.now[:, cells]) / self.window).astype(np.float32)

    def order(self, rate, cells):
        """What it takes to have as much as always, for those that have so little left that they order again."""
        level, have = rate * self.keeps[cells], self.stock[:, cells] + self.on_way[:, cells]
        return np.where(have < level * self.again[cells], np.maximum(level - have, 0), 0)

    def make(self, t, i, recipe, room, shut):
        """Plants make things, as far as there are materials and room on the machines. Returns how much, and the room that is left."""
        m, into, part, much = self.m, self.pi[recipe], self.pj[recipe], self.much[recipe]
        need = np.where(m.has_stock[i], self.order(self.rate(i), i), self.now[:, i]) * ~np.isin(m.place[i], shut)          # without a stock in the files: what is asked for
        amount = np.zeros_like(self.stock)
        amount[:, i] = need * np.minimum(1, room / np.maximum(gather(need, m.place[i], self.places), 1e-9))[:, m.place[i]]
        parts = gather(amount[:, into] * much, part, self.size)
        self.now += parts
        enough = np.where((parts > 0) & m.has_stock, np.minimum(self.stock / np.maximum(parts, 1e-9), 1), 1)
        runs = np.ones_like(self.stock)
        np.minimum.at(runs, (slice(None), into), enough[:, part])
        amount = np.floor(amount * runs + 1e-3)
        self.stock = np.maximum(self.stock - gather(amount[:, into] * much, part, self.size) * m.has_stock, 0)
        self.coming[t + 1][:, i] += amount[:, i] * m.has_stock[i]
        self.on_way[:, i] += amount[:, i] * m.has_stock[i]
        return amount, np.maximum(room - gather(amount[:, i], m.place[i], self.places), 0)

    def send(self, t, links, share, shut, shipping):
        """Places order from those before them, who share what they have. Returns what goes over each link, and which way."""
        a, b, m = self.source[links], self.to[links], self.m
        rate = self.rate(b)
        ask = np.round(self.order(rate, b) * share[links])
        total = gather(ask, a, self.size)
        self.now += total
        there = np.where(m.has_stock, self.stock, np.inf)
        there[:, np.isin(m.place, shut)] = 0
        go = np.floor(ask * np.minimum(1, there / np.maximum(total, 1e-9))[:, a] + 1e-3).astype(np.float32)
        self.stock -= gather(go, a, self.size) * m.has_stock
        way = shipping.way(links, self.stock[:, b], rate)
        self.arrives(np.minimum(t + shipping.weeks(way), self.end), b, go)
        self.on_way += gather(go, b, self.size)
        return go, way


def play(m, weeks=26, many=40, seed=0, wanted=None, links=None, slowly=0, closed=(), surprises=True, limit=None):
    """`links` is another split, that takes over in `slowly` weeks. `closed` has (place, first week, last week) in which nothing leaves it and nothing is made there. `wanted` is what customers want, if that is known."""
    rng, new = np.random.default_rng(seed), m.links if links is None else links
    links, from_share, to_share = both(m.links, new)
    want = np.round(wishes(m, weeks, many, rng, surprises) if wanted is None else np.repeat(wanted[None].astype(np.float32), many, axis=0)).transpose(2, 0, 1)
    now, shipping = Play(m, links, weeks, many, seed, want, m.keeps if new is m.links else kept_with(m, new), limits(m)[0] if limit is None else limit, surprises), Shipping(m, links, many, rng, surprises)
    empty = lambda many_, kind=np.float32: np.zeros((weeks, many, many_), kind)
    sent, used, made, sold, missed, stock = empty(len(links)), empty(len(links), np.int16), *(empty(len(m.cells)) for _ in range(4))
    steps, makes = depth(m), m.made.any(axis=1)
    groups = [(np.flatnonzero(steps[now.to] == d), np.flatnonzero(makes & (steps == d)), np.flatnonzero(makes[now.pi] & (steps[now.pi] == d))) for d in range(steps.max() + 1)]
    for t in range(weeks):
        sold[t] = now.begins(t)
        missed[t] = want[t] - sold[t]
        share = from_share + (to_share - from_share) * min(t / slowly, 1) if slowly else to_share
        shut = [p for p, a, b in closed if a <= t <= b]
        room = np.repeat(now.top[None].astype(np.float32), many, axis=0)
        for sends, i, recipe in groups:
            if len(i):
                amount, room = now.make(t, i, recipe, room, shut)
                made[t] += amount
            if len(sends):
                sent[t][:, sends], used[t][:, sends] = now.send(t, sends, share, shut, shipping)
        now.ends()
        stock[t] = now.stock
    return Futures(links, *(x.transpose(1, 2, 0) for x in (sent, used, made, sold, missed, stock, now.asked[m.window:])))
