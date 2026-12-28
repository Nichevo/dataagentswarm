"""Which line is a stock filled up to, and when does something come? Every line that could be behind a plan, and how often it is right.

A line is a number of pieces, or so many weeks of demand, for everything or for each group. A planning system fills a stock up to a line, or to the higher of two, or lets it get down to one and then fills it up to another.
"""
from dataclasses import dataclass
from math import floor

import numpy as np
import pandas as pd

from .plans import Setting

EVEN = .01                                      # a simpler rule may get this much less right
RARE = 1 / 3                                    # something comes less often than this for each week without: count both kinds of weeks for half
MANY = 1500                                     # cells to look at for one number
UNITS = ("pieces", "ahead", "average")          # a number of pieces, weeks of coming demand, or weeks of average demand
ALONE = "each item and place"


def cover(value, demand, after):
    """How many weeks of the demand after a week does this last? `value` and `after` have one number for each row of `demand`."""
    longer = np.concatenate([demand, np.repeat(demand[:, -4:].mean(axis=1, keepdims=True), 24, axis=1)], axis=1)
    total = np.concatenate([np.zeros((len(demand), 1)), longer.cumsum(axis=1)], axis=1)
    rows = np.arange(len(demand))
    goal = np.maximum(value, 0) + total[rows, after + 1]
    at = np.minimum((total <= goal[:, None] + 1e-9).sum(axis=1) - 1, total.shape[1] - 2)
    return np.where(value < 0, -1e-3, at + np.clip((goal - total[rows, at]) / np.maximum(total[rows, at + 1] - total[rows, at], 1e-9), 0, 1) - after - 1)


def roundest(low, high):
    """The roundest number above `low` and not above `high`. People like to set round numbers."""
    low, high = float(low), float(high)
    for step in (100, 50, 10, 5, 1, .5, .25, .1, .05):
        x = floor(high / step + 1e-9) * step
        if x > low + 1e-9:
            middle = round((low + high) / 2 / step) * step
            return middle if low < middle <= high else x
    return (low + high) / 2


def best_point(low, high):
    """The number that is above `low` and not above `high` for as many cells as possible, and the share of cells it is right for."""
    if not len(high):
        return np.nan
    if len(high) > MANY:
        some = np.random.default_rng(0).permutation(len(high))[:MANY]
        low, high = low[some], high[some]
    at = np.unique(high[np.isfinite(high)])
    if not len(at):
        return np.nan
    count = ((low[:, None] < at) & (at <= high[:, None])).sum(axis=0)
    if not count.max():
        return np.nan
    best = at[np.flatnonzero(count == count.max())[-1]]
    inside = (low < best) & (best <= high)
    bottom = low[inside].max()
    return roundest(bottom if np.isfinite(bottom) else best - 1e-6, high[inside].min())


@dataclass
class Cells:
    """Every moment a truck could come: what would be left just before the next one without it, and what was sent."""
    row: np.ndarray
    week: np.ndarray                                    # the last week before the next truck
    without: np.ndarray
    sent: np.ndarray
    low: np.ndarray                                     # how full it was made: above this, and not above `high`
    high: np.ndarray
    learn: np.ndarray


def in_unit(unit, value, cells, demand):
    if unit == "pieces":
        return value
    if unit == "average":
        return value / np.maximum(demand[cells.row].mean(axis=1), 1e-9)
    return np.where(np.isfinite(value), cover(np.where(np.isfinite(value), value, 0), demand[cells.row], cells.week), value)


class Lines:
    """What each line would do in every moment that a truck could come, next to what the plan does then."""

    def __init__(self, cells, demand, numbers, groups, everything):
        self.cells, self.demand, self.numbers, self.groups, self.on = cells, demand, numbers, groups, cells.sent > 0
        self.check, self.reach = ~cells.learn | everything, cells.week + 1 < demand.shape[1]                    # nothing can be said about the weeks after the plan ends
        self.low, self.high, self.without = ({u: in_unit(u, v, cells, demand) for u in UNITS} for v in (cells.low, cells.high, cells.without))

    def within(self, weeks):
        """Does so many weeks later still belong to the plan?"""
        return self.cells.week + np.where(np.isfinite(weeks), weeks, 0) + 1 < self.demand.shape[1]

    def known(self, unit):
        return self.check & self.reach & ((unit != "ahead") | self.within(self.high["ahead"]))

    def height(self, line):
        """How high this line is, or the highest of several, in each cell."""
        return np.max([x.level(self.demand)[self.cells.row, self.cells.week] for x in line], axis=0)

    def settings(self, low, high, use):
        """Everything it could be, in any unit and for any group. `low` and `high` are given in each unit."""
        for u in UNITS:
            for name, value in self.numbers.items():
                yield Setting(u, "", value, name)
            for by, g in self.groups.items():
                pick = self.cells.learn & use & ((u != "ahead") | self.within(high[u]))
                if len(np.unique(g)) > .5 * max(pick.sum(), 1):
                    continue
                order = np.argsort(g[self.cells.row[pick]], kind="stable")
                row, a, b = g[self.cells.row[pick]][order], low[u][pick][order], high[u][pick][order]
                edges = np.flatnonzero(np.r_[True, row[1:] != row[:-1], True])
                points = {row[i]: best_point(a[i:j], b[i:j]) for i, j in zip(edges[:-1], edges[1:])}
                yield Setting(u, by, np.array([points.get(k, np.nan) for k in g], float))

    def right(self, line, full=None):
        """In which cells does this say the same as the plan: whether something comes, and how much?"""
        now = self.height(line)
        want = now if full is None else self.height(full)
        return np.where(self.on, (self.cells.without < now + .3) & self.as_full(want), now <= self.cells.high + .15)

    def as_full(self, height):
        return (self.cells.low < height + .15) & (height <= self.cells.high + .15)

    def score(self, good, use):
        """The share of cells it is right for. If something only arrives now and then, those few cells count as much as all the others."""
        parts = [good[use & self.on], good[use & ~self.on]]
        rare = 0 < len(parts[0]) < RARE * len(parts[1])
        return np.mean([x.mean() for x in parts]) if rare else good[use].mean() if use.any() else np.nan

    def one(self):
        """One line that says both when something comes and how much."""
        for x in self.settings(self.low, self.high, np.ones(len(self.on), bool)):
            yield [x], [x], self.score(self.right([x]), self.known(x.unit))

    def higher_of_two(self, fixed):
        """So many weeks of demand, but never less than a number of pieces. Each of the two can be no higher than the stock ever gets down to."""
        cells, every = self.cells, range(len(self.demand))
        for by, g in self.groups.items():
            if by == ALONE:
                continue
            use = cells.learn & self.reach & (cells.week + self.high["ahead"] + 1 < self.demand.shape[1])
            lowest = pd.Series(self.high["ahead"][use]).groupby(g[cells.row[use]]).quantile(.002).reindex(range(g.max() + 1))
            ahead = Setting("ahead", by, np.array([roundest(v - .12, v + .02) if np.isfinite(v) else np.nan for v in lowest])[g])
            there = cells.week + np.ceil(np.nan_to_num(ahead.value))[cells.row] + 1 < self.demand.shape[1]
            left_over = cells.learn & self.on & there & (cells.low >= self.height([ahead]) + .1)
            under = pd.Series(cells.high[cells.learn]).groupby(cells.row[cells.learn]).min().reindex(every).to_numpy()
            over = pd.Series(cells.low[left_over]).groupby(cells.row[left_over]).max().reindex(every).to_numpy()
            value = np.array([roundest(a, b) if np.isfinite(a) and a < b else np.nan if not np.isfinite(a) else b for a, b in zip(over, under)])
            for x in [*fixed, Setting("pieces", ALONE, value)]:
                both = [x, ahead]                                        # the same line says when something comes and how much
                yield both, both, self.score(self.right(both), self.known("ahead"))

    def low_and_full(self):
        """A minimum and a maximum: it waits until there is little left, and then fills up to another line."""
        starts, fills, nothing = [], [], [Setting("pieces", "", np.zeros(len(self.demand)))]
        low, high = {u: np.where(self.on, self.without[u], -np.inf) for u in UNITS}, {u: np.where(self.on, np.inf, self.high[u]) for u in UNITS}
        for x in self.settings(low, high, np.ones(len(self.on), bool)):
            use = self.known(x.unit)
            starts.append((x, np.mean(self.right([x], nothing)[use & ~self.on]) + np.mean((self.cells.without < self.height([x]) + .3)[use & self.on])))
        for x in self.settings(self.low, self.high, self.on):
            fills.append((x, np.mean(self.as_full(self.height([x]))[self.known(x.unit) & self.on])))
        starts, fills = ([o for o in options if o[1] == o[1]] for options in (starts, fills))
        if starts and fills:
            line, full = ([min((o for o in options if o[1] >= max(p[1] for p in options) - 2 * EVEN), key=lambda o: o[0].many)[0]] for options in (starts, fills))
            yield line, full, self.score(self.right(line, full), self.known("ahead"))


def lines(cells, demand, numbers, groups, everything=False):
    """Every line that could be behind the plan, and the share of later cells it is right for. Simplest first."""
    look = Lines(cells, demand, numbers, groups, everything)
    found = list(look.one())
    yield from found
    if everything or not max(share for *_, share in found) >= .985:
        yield from look.higher_of_two([x for (x,), *_ in found if x.unit == "pieces" and (x.source or x.by == ALONE)])
        yield from look.low_and_full()
