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
    todo, last = np.flatnonzero(np.abs(z) > 1.5).tolist(), -1
    z = z.tolist() + [0., 0.]
    for i in todo:
        if i <= last:
            continue
        k, way = i, 1 if z[i] > 0 else -1
        while z[k + 1] * way > .75 or z[k + 1] * way > -.5 and z[k + 2] * way > .75:
            k += 1
        yield i, k
        last = k


def surprises(y, around=(84, 364), unseen=0):
    """The stretches of dates that need explaining, clearest first. `y` holds dates x things. `unseen` is for the last dates, if what is usual may not depend on them."""
    found = []
    for days in around:                         # compared with the weeks around it, and with the year around it
        want = expected(y, days, unseen)
        off = 2 * (np.sqrt(y.clip(lower=0) + 3 / 8) - np.sqrt(want.clip(lower=0) + 3 / 8))      # fair to small counts too
        off = (off / (1.4826 * (off - off.median()).abs().median()).replace(0, np.nan)).fillna(0)
        off, real, want = off.to_numpy(), y.to_numpy(), want.to_numpy()
        for j, thing in enumerate(y.columns):
            for i, k in stretches(off[:, j]):
                there = slice(i, k + 1), j
                found.append(Surprise(y.index[i], y.index[k], thing, np.nansum(real[there]) / max(np.nansum(want[there]), 1e-9) - 1, abs(off[there].sum()) / (k + 1 - i) ** .5))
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


class Reasons:
    """Why was a number so unusual then? There can be hundreds of surprises, so everything that does not depend on them is worked out only once."""

    def __init__(self, data, found, n):
        self.data, self.found, self.n, self.ready = data, found, n, {}

    def once(self, name, make):
        if name not in self.ready:
            self.ready[name] = make()
        return self.ready[name]

    def table(self, name, make):
        """Dates x things, with for each column all that it is about."""
        def take_apart():
            x = make()
            return x.index, [x.columns.get_level_values(i) for i in range(x.columns.nlevels)], x.to_numpy()
        return self.once(name, take_apart)

    @staticmethod
    def about(thing, names):
        return slice(None) if thing == "all" else np.logical_or.reduce([level == thing for level in names])

    def why(self, surprise):
        """What kind of reason it is, and the other number it lies with, if there is one.

            ran out     nothing can go out of what is empty
            planned     the plan was just as unusual
            follows     so was the number that this one follows from
            every year  the same happened a year earlier
        """
        data, found, n, once, day = self.data, self.found, self.n, self.once, pd.Timedelta(days=1)
        as_unusual = lambda size: np.sign(size) == np.sign(surprise.size) and abs(size) > abs(surprise.size) / 2

        def size(name, make, back=0):
            """How far this was from its own surroundings at the same time."""
            dates, names, x = self.table(name, make)
            line = once((name, surprise.thing), lambda: pd.DataFrame(x[:, self.about(surprise.thing, names)].sum(axis=1), dates))
            want = once((name, surprise.thing, "expected"), lambda: expected(line))
            then = (dates >= surprise.first - back * day) & (dates <= surprise.last - back * day)
            return line.to_numpy()[then].sum() / max(np.nansum(want.to_numpy()[then]), 1e-9) - 1

        for level, (flows, _) in found["balance"].items() if surprise.size < 0 else ():
            if any(sign < 0 and (flow.table, flow.column) == (n.table, n.column) for flow, sign in flows):
                dates, names, have = self.table(level, lambda: data.wide(level).fillna(0))
                empty = once((level, "empty"), lambda: have <= .02 * have.mean(axis=0))[:, self.about(surprise.thing, names)]
                then = empty[(dates >= surprise.first - data.tables[level.table].step * day) & (dates <= surprise.last)]         # what was left just before counts too
                if then.size and then.mean() > max(.1, min(3 * empty.mean(), .5)):
                    return "ran out", level
        y = once("y", lambda: data.wide(n).dropna(how="all").fillna(0))
        if n in found["plan"]:
            of = found["plan"][n]
            if data.tables[of.table].step <= data.tables[n.table].step and as_unusual(size("plan", lambda: data.wide(of).reindex(columns=y.columns).fillna(0).loc[:data.today])):
                return "planned", of
        if n in found["mix"]:
            source, (link, a, b) = found["mix"][n]

            def follows():
                x, t = data.wide(source, y.index).fillna(0), data.tables[link]
                pairs = set(zip(t.rows[a], t.rows[b]))
                mix = learn_mix(x.to_numpy(), y.to_numpy(), np.array([[(i, j) in pairs for j in y.columns] for i in x.columns]))
                return pd.DataFrame(x.to_numpy() @ mix, y.index, y.columns)
            if as_unusual(size("mix", follows)):
                return "follows", source
        if surprise.first - 364 * day >= y.index[0] and as_unusual(size("itself", lambda: y, 364)):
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
