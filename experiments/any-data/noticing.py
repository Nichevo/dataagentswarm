"""Notices what nobody has explained yet.

What the brains understand about a number says what it should have been. Where it was too far from that to be
luck, there is something left to learn. Either another file explains it, or it comes back every year, or a
person may know what it was.
"""
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from answering import Forecaster, expected, moved_by
from connecting import LUCK, learn_mix


@dataclass(frozen=True)
class Surprise:
    first: pd.Timestamp
    last: pd.Timestamp
    thing: object                               # what it happened to, or "all"
    size: float                                 # .5 is half as much again as expected
    score: float

    def about_the_same_as(self, other):
        return self.first <= other.last and other.first <= self.last and (self.thing == other.thing or "all" in (self.thing, other.thing))


def stretches(z):
    """Runs of dates that lean the same way, with at most one exception at a time."""
    i = 0
    while i < len(z):
        k, z_ = i, z * np.sign(z[i])
        if z_[i] > 1.5:
            while (z_[k + 1:k + 2] > .75).any() or (z_[k + 1:k + 2] > -.5).any() and (z_[k + 2:k + 3] > .75).any():
                k += 1
            yield i, k
        i = k + 1


def surprises(y, around=(84, 364), unseen=0):
    """The stretches of dates that need explaining, clearest first. `y` holds dates x things. `unseen` is for the last dates, if what is usual may not depend on them."""
    found = []
    for days in around:                         # compared with the weeks around it, and with the year around it
        want = expected(y, days, unseen)
        off = 2 * (np.sqrt(y.clip(lower=0) + 3 / 8) - np.sqrt(want.clip(lower=0) + 3 / 8))      # fair to small counts too
        off = (off / (1.4826 * (off - off.median()).abs().median()).replace(0, np.nan)).fillna(0)
        for j, thing in enumerate(y.columns):
            for i, k in stretches(off.iloc[:, j].to_numpy()):
                score = abs(off.iloc[i:k + 1, j].sum()) / (k + 1 - i) ** .5
                size = y.iloc[i:k + 1, j].sum() / max(want.iloc[i:k + 1, j].sum(), 1e-9) - 1
                found.append(Surprise(y.index[i], y.index[k], thing, size, score))
    return found


def causes_taken_out(data, found, n, y):
    """A number as it would have been without the outside influences that are already known."""
    for number, drivers in found["driver"].items():
        if (number.table, number.column, number.when) == (n.table, n.column, n.when) and set(number.things) <= set(n.things):
            for _, slope, driver in drivers:
                y = y / moved_by(data, n, replace(driver, things=number.things), slope, y)
    return y


def unexplained(data, found, n):
    """What is still surprising about a number: as a whole first, and then for each thing."""
    step = data.tables[n.table].step or 7
    grid = data.grid(n) if data.tables[n.table].shape == "series" else pd.date_range(data.grid(n)[0], data.today, freq=f"{step}D")
    grid = grid[grid <= data.today - pd.Timedelta(days=step - 1)]
    y = causes_taken_out(data, found, n, data.wide(n, grid).fillna(0))
    views = [y.sum(axis=1).to_frame("all")]
    if n.things:
        views += [y.T.groupby(level=i).sum().T for i in range(len(n.things))]
    kept = []
    for s in sorted((s for view in views for s in surprises(view)), key=lambda s: -s.score):
        if s.score > LUCK and not any(s.about_the_same_as(k) for k in kept):
            kept.append(s)
    return kept


def reason(data, found, n, surprise):
    """Why was this number so unusual then? Returns what kind of reason it is, and the other number it lies with, if there is one.

        ran out     nothing can go out of what is empty
        planned     the plan was just as unusual
        follows     so was the number that this one follows from
        every year  the same happened a year earlier
    """
    mine = lambda x: x[[c for c in x if surprise.thing == "all" or surprise.thing in (c if isinstance(c, tuple) else (c,))]]
    within = lambda x, back=0: x[(x.index >= surprise.first - pd.Timedelta(days=back)) & (x.index <= surprise.last - pd.Timedelta(days=back))]
    as_unusual = lambda size: np.sign(size) == np.sign(surprise.size) and abs(size) > abs(surprise.size) / 2

    def size(x, back=0):
        """How far this was from its own surroundings at the same time."""
        x = mine(x).sum(axis=1).to_frame()
        return within(x, back).to_numpy().sum() / max(within(expected(x), back).to_numpy().sum(), 1e-9) - 1

    for level, (flows, _) in found["balance"].items() if surprise.size < 0 else ():
        if any(sign < 0 and (flow.table, flow.column) == (n.table, n.column) for flow, sign in flows):
            have = mine(data.wide(level).fillna(0))
            empty = have <= .02 * have.mean()
            before = pd.Timedelta(days=data.tables[level.table].step)               # what was left just before counts too
            then = empty[(empty.index >= surprise.first - before) & (empty.index <= surprise.last)]
            if len(then) and then.to_numpy().mean() > max(.1, min(3 * empty.to_numpy().mean(), .5)):
                return "ran out", level
    y = data.wide(n).dropna(how="all").fillna(0)
    if n in found["plan"]:
        plan = data.wide(found["plan"][n]).reindex(columns=y.columns).fillna(0)
        if data.tables[found["plan"][n].table].step <= data.tables[n.table].step and as_unusual(size(plan[plan.index <= data.today])):
            return "planned", found["plan"][n]
    if n in found["mix"]:
        source, (link, a, b) = found["mix"][n]
        x, t = data.wide(source, y.index).fillna(0), data.tables[link]
        pairs = set(zip(t.rows[a], t.rows[b]))
        mix = learn_mix(x.to_numpy(), y.to_numpy(), np.array([[(i, j) in pairs for j in y.columns] for i in x.columns]))
        if as_unusual(size(pd.DataFrame(x.to_numpy() @ mix, y.index, y.columns))):
            return "follows", source
    if surprise.first - pd.Timedelta(days=364) >= y.index[0] and as_unusual(size(y, 364)):
        return "every year", None
    return None, None


def worth_asking(data, found, n):
    """A number in doubt is an amount or a level. Would it change the forecast if it was the other one?"""
    kinds, answers = data.tables[n.table].kind, []
    now = kinds[n.column]
    for kinds[n.column] in ("amount", "level"):
        answers.append(Forecaster(data, found).answer(data, n))
    kinds[n.column] = now
    return (answers[0] - answers[1]).abs().sum().sum() > .05 * answers[0].abs().sum().sum()
