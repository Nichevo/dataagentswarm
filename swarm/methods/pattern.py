"""The pattern method: the level, times the shape of the week and the year, times everything else that is known to matter.

The shape comes from a group of things, as one item alone has too little history to see it well. The level is of each thing by itself.
"""
import numpy as np
import pandas as pd

from ..tools.dates import MONTH
from ..tools.season import pattern as shape_of
from . import effects
from .carry import carry_on
from .seen import known, told_ahead

EVERY_YEAR = "what comes back every year"
YEAR_AGO = "what came a year ago"               # for when there is too little to see a year twice
VOTE = "a vote on where it is heading"
AS_GOOD_AS_CLOSED = .2                          # a day on which everything together does less than this, next to usual, says nothing about other days
STEPS = 240                                     # how far back the vote looks


def extras(run, n):
    return known(run, (n, "extras"), lambda: find_extras(run, n))


def find_extras(run, n):
    """What a pattern could also take into account, as {name: what it is}: what comes back every year, where the level is heading, and what is known in advance and moves this number."""
    y = run.history(n)
    days = (y.index[-1] - y.index[0]).days
    out = {EVERY_YEAR: None, VOTE: None}
    if not run.is_level(n) and run.step(n) < 300 and 364 + MONTH <= days < 2 * 364 + 3 * run.ahead:         # for so long, last year is all that some of the earlier days have to go by
        out[YEAR_AGO] = None
    for name in run.names():
        out |= {f"{name}.{c}": (name, c) for c in run.table(name).columns("named")}
    moves = run.read("connections").query("kind == 'moves'")
    moves = set(moves.other[moves.number == str(n)])
    return out | {str(driver): driver for driver in told_ahead(run, n) if str(driver) in moves}


def recent(y, step):
    return y.tail(max(round(56 / step), 3)).mean()


def begun(y):
    """Nothing counts before the first number that is not zero."""
    return y.where(((y != 0) & y.notna()).cumsum() > 0)


def added_up(y, group):
    """The total of each group of columns, or nothing where none of them has a number. A group is a number from 0."""
    x, out = y.to_numpy(float), np.full((len(y), group.max() + 1), np.nan)
    if len(group) == out.shape[1] and (group == np.arange(len(group))).all():
        return pd.DataFrame(x, y.index)
    order = np.argsort(group, kind="stable")
    starts = np.flatnonzero(np.diff(group[order], prepend=-1))
    total, some = (np.add.reduceat(z[:, order], starts, axis=1) for z in (np.nan_to_num(x), ~np.isnan(x)))
    out[:, group[order][starts]] = np.where(some > 0, total, np.nan)
    return pd.DataFrame(out, y.index)


class Pattern:
    def __init__(self, y, dates, step, group, rising=None):
        self.y, self.dates, self.step, self.group = begun(y), dates, step, np.asarray(group)
        self.effect = pd.DataFrame(1., y.index.append(dates), y.columns) if rising is None else rising
        self.new = np.zeros(y.shape[1], bool) if rising is None else rising.iloc[len(y) - 1].to_numpy() < 1
        self.size = np.nan_to_num(np.nanmean(self.y.to_numpy(float), axis=0))
        self.there = np.maximum.accumulate(self.y.notna().to_numpy(), axis=0)

    def together(self, z):
        """The total of each group. If some of its things are closed, it is what the total would have been if they were as large as usual next to the others."""
        total = added_up(z, self.group)
        if (z.notna().to_numpy() == self.there).all():
            return total
        open_, everything = (added_up(pd.DataFrame(np.where(on, self.size, 0.), z.index), self.group).to_numpy() for on in (z.notna().to_numpy(), self.there))
        share = open_ / np.maximum(everything, 1e-9)
        return (total / np.where(share > .1, share, 1)).where(share > .1)

    def usual(self):
        """The numbers without the effects so far."""
        so_far = self.effect.to_numpy()[:len(self.y)]
        return pd.DataFrame(np.where(so_far > AS_GOOD_AS_CLOSED, self.y.to_numpy(float) / np.maximum(so_far, AS_GOOD_AS_CLOSED), np.nan), self.y.index, self.y.columns)

    def named(self, names):
        """Days with a name, such as holidays."""
        self.effect = self.effect * effects.on_named_days(names, self.together(self.usual()), self.effect.index)[:, self.group]

    def moved(self, x, alone):
        """Something that is known in advance. `alone` says that each thing has a number of its own for it, such as its price."""
        if not alone:
            self.effect = self.effect * effects.same_for_all(x.iloc[:, 0], self.together(self.usual()))[:, self.group]
            return
        now = self.usual()
        self.effect = self.effect * effects.adds(x, now / np.clip(shape_of(self.together(now), self.dates)[0][:, self.group], .05, None))

    def ahead(self, takes=()):
        total = self.together(self.usual())
        past, future = (x[:, self.group] for x in (effects.a_year_ago if YEAR_AGO in takes else shape_of)(total, self.dates))
        if EVERY_YEAR in takes:
            clean = self.usual()
            back = effects.every_year(clean.fillna(clean.rolling(29, center=True, min_periods=1).mean()), self.dates, 84)
            past, future = (x * size[:, None] for x, size in zip((past, future), back))
        effect, k = self.effect.to_numpy(), len(self.y)
        level = level_ahead(self.y, past * effect[:k], self.dates, self.step, VOTE in takes)
        if VOTE in takes and self.new.any():    # a few weeks are too little for a vote
            level[:, self.new] = level_ahead(self.y, past * effect[:k], self.dates, self.step, False)[:, self.new]
        return pd.DataFrame(level * future * effect[k:], self.dates, self.y.columns)


def level_ahead(y, seen, dates, step, vote):
    """The level in each step to come: the recent average, or a vote between simple ways to go on. `seen` is the pattern that y had."""
    seen = pd.DataFrame(np.where(np.isnan(y.to_numpy()), np.nan, np.clip(seen, .05, None)), y.index, y.columns)
    if not vote:
        return (recent(y, step) / recent(seen, step)).fillna(0).to_numpy()[None]
    weeks = 7 if step < 2 else 1                                    # weekly numbers, if there is one for every day
    ago = (y.index[-1] - y.index).days.to_numpy() // 7 if weeks == 7 else np.arange(len(y))[::-1]
    ahead = ((dates - y.index[-1]).days.to_numpy() - 1) // 7 if weeks == 7 else np.arange(len(dates))
    old = len(ago) - (ago < STEPS).sum()
    each = old + np.flatnonzero(np.diff(ago[old:], prepend=-1))     # where each week starts
    came, usual = (np.add.reduceat(np.nan_to_num(x.to_numpy(float)), each, axis=0) for x in (y, seen))
    return carry_on(np.where(usual > 0, came / np.where(usual > 0, usual, 1), np.nan), ahead.max() + 1, max(round(56 / step / weeks), 3))[ahead]


def answer(seen, name, takes=(), plans={}):
    """What comes next, with the pattern of one of the ways to group. `takes` is what else is taken into account, in the order in which it was found to help. `plans` are for when something is not as planned."""
    p, could = Pattern(seen.y, seen.dates, seen.step, seen.group(name), seen.rising), extras(seen.now, seen.n) if takes else {}
    for what in takes:
        if isinstance(about := could[what], tuple):
            p.named(seen.names(about))
        elif about is not None:
            p.moved(plans[what] if what in plans else seen.lined_up(about), bool(about.things))
    return p.ahead(takes)


def simple(y, dates, step):
    """For when nothing more is needed: everything together has one pattern."""
    return Pattern(y, dates, step, np.zeros(y.shape[1], int)).ahead()
