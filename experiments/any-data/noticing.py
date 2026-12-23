"""Notices what nobody has explained yet.

What the brains understand about a number says what it should have been. Where it was too far from that to be
luck, there is something left to learn. Either another file explains it, or it comes back every year, or a
person may know what it was.
"""
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from answering import Forecaster, expected, moved_by

LUCK = 5                                        # how far from expected, in usual wobbles, a stretch of dates must be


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


def surprises(y):
    """The stretches of dates that need explaining, clearest first. `y` holds dates x things."""
    found = []
    for days in (84, 364):                      # compared with the weeks around it, and with the year around it
        want = expected(y, days)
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


def worth_asking(data, found, n):
    """A number in doubt is an amount or a level. Would it change the forecast if it was the other one?"""
    kinds, answers = data.tables[n.table].kind, []
    now = kinds[n.column]
    for kinds[n.column] in ("amount", "level"):
        answers.append(Forecaster(data, found).answer(data, n))
    kinds[n.column] = now
    return (answers[0] - answers[1]).abs().sum().sum() > .05 * answers[0].abs().sum().sum()
