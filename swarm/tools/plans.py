"""How a planning system works out its plan: the sums only. The rules themselves are found by tools/rules.py and tools/parts.py.

    what is left       what was left before, plus what comes in, minus what goes out
    the line           the stock may not fall under it. A number of pieces, so many weeks of coming demand, or the higher of the two
    how full           back up to the line, or further, up to a maximum
    the size           whole cases or pallets, a smallest shipment, or exactly what is needed
    the truck          how long it takes, how often it goes, and how many weeks can no longer change
    the limit          what does not fit on a line in one week is made earlier
"""
from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

from .dates import step_of

NEAR = .15                                      # a plan is written with one digit, and is a sum of a few of those


@dataclass
class Sheet:
    """A plan, as one table for each column. The rows are items and places, and the columns are weeks or months."""
    rows: pd.DataFrame                                  # which item and place each row is about
    dates: pd.DatetimeIndex
    x: dict                                             # column -> rows x dates

    @property
    def step(self):
        return step_of(self.dates)


def sheet(t):
    when, things = t.columns("when")[0], t.columns("thing")
    numbers = [c for c in t.rows if c not in (when, *things) and t.kind[c] != "ignore"]
    wide = t.rows.set_index([*things, when])[numbers].unstack().sort_index()
    return Sheet(wide.index.to_frame(index=False), pd.DatetimeIndex(wide[numbers[0]].columns), {c: wide[c].fillna(0).to_numpy(float) for c in numbers})


def later(x, weeks):
    """Each row moved back in time by its own number of weeks."""
    at = np.arange(x.shape[1]) - np.reshape(weeks, (-1, 1))
    return np.where(at >= 0, np.take_along_axis(x, np.maximum(at, 0), axis=1), 0)


def earlier(x, weeks):
    at = np.arange(x.shape[1]) + np.reshape(weeks, (-1, 1))
    return np.where(at < x.shape[1], np.take_along_axis(x, np.minimum(at, x.shape[1] - 1), axis=1), 0)


def place_of(rows):
    """Which column of names is the place? The one with fewer names, as there are more items than places."""
    return int(np.argmin([rows[c].nunique() for c in rows]))


def weeks_ahead(demand, keep):
    """The demand of the next `keep` weeks, after each week."""
    longer = np.concatenate([demand, np.repeat(demand[:, -4:].mean(axis=1, keepdims=True), 24, axis=1)], axis=1)
    total = np.concatenate([np.zeros((len(demand), 1)), longer.cumsum(axis=1)], axis=1)
    now, rows = np.arange(demand.shape[1]) + 1, np.arange(len(demand))[:, None]
    at = np.minimum(now + np.reshape(keep, (-1, 1)), total.shape[1] - 1.001)
    low = np.floor(at).astype(int)
    return total[rows, low] + (at - low) * (total[rows, low + 1] - total[rows, low]) - total[:, now]


@dataclass
class Setting:
    """A number the system uses: the same everywhere, or one for each group."""
    unit: str
    by: str                                             # "everything", or what it differs by
    value: np.ndarray                                   # for each row
    source: str = ""                                    # the column of another file that it comes from
    over: int = None                                    # an average is taken over this many weeks. None is all

    @property
    def many(self):
        return 0 if self.source else len(np.unique(self.value[~np.isnan(self.value)]))

    def level(self, demand):
        """In pieces, for each row and week."""
        value = np.nan_to_num(self.value)
        if self.unit == "ahead":
            return weeks_ahead(demand, value)
        return np.repeat((value * (demand[:, :self.over].mean(axis=1) if self.unit == "average" else 1))[:, None], demand.shape[1], axis=1)


@dataclass
class Rule:
    """How the places of one kind are supplied."""
    line: list                                          # settings. The highest one counts
    full: list                                          # what it is filled up to. The same as the line, unless there is a maximum
    size: np.ndarray                                    # for each row. 0 is exactly what is needed
    least: np.ndarray
    first: np.ndarray                                   # the first week that something new can arrive
    every: np.ndarray                                   # weeks between trucks
    day: np.ndarray                                     # a week in which a truck comes, counted from the start of the plan
    source: dict = field(default_factory=dict)          # which numbers come from another file
    other: list = field(default_factory=list)           # rows for which that file says something else than the plan does: (file.column, row, what it says, what the plan does)

    def run(self, demand, stock, due, now=0, only=None):
        """What must arrive in each week, and what is left. `now` is how many weeks have passed since the plan was made. With `only`, just that many weeks are worked out."""
        level = lambda settings: np.max([x.level(demand) for x in settings], axis=0)
        line, full = level(self.line), level(self.full)
        rows, weeks = np.arange(len(demand)), demand.shape[1]
        change, have = np.concatenate([due - demand, np.zeros((len(demand), 1))], axis=1).cumsum(axis=1), stock.astype(float)
        arrive, sent = np.zeros(demand.shape), np.zeros(len(demand))
        for w in range(only or weeks):
            truck = (w >= self.first) & ((now + w - self.day) % self.every == 0)
            last = np.minimum(w + self.every - 1, weeks - 1)
            without = have + change[rows, last] + sent
            need = np.where(truck & (without < line[rows, last] - 1e-6), full[rows, last] - without, 0)
            whole = np.where(self.size > 0, np.ceil(need / np.maximum(self.size, 1e-9) - 1e-6) * self.size, need)
            arrive[:, w] = np.where(need > 1e-6, np.maximum(whole, self.least), 0)
            sent = sent + arrive[:, w]
        return arrive, have[:, None] + change[:, :-1] + arrive.cumsum(axis=1)


def within(arrive, size, limits, first):
    """What does not fit in a week is made earlier, one batch after the other, and what does not fit there either is made later. The first ones of a line are moved first."""
    arrive, size = arrive.copy(), np.where(size > 0, size, 1)
    for mine, most in limits:
        total = arrive[mine].sum(axis=0)
        for step, weeks in ((-1, range(arrive.shape[1] - 1, 0, -1)), (1, range(arrive.shape[1] - 1))):
            for w in weeks:
                for i in mine if total[w] > most + NEAR else ():
                    if total[w] <= most + NEAR:
                        break
                    if arrive[i, w] > 0 and (step == 1 or w > first[i]):
                        moved = min(np.ceil((total[w] - most - NEAR) / size[i]) * size[i], arrive[i, w])
                        arrive[i, w], arrive[i, w + step] = arrive[i, w] - moved, arrive[i, w + step] + moved
                        total[w], total[w + step] = total[w] - moved, total[w + step] + moved
    return arrive


def longer(x, weeks, value=None):
    """More weeks at the end: the average of the last eight, or `value`."""
    more = max(weeks - x.shape[1], 0)
    return np.concatenate([x[:, :weeks], np.repeat(x[:, -8:].mean(axis=1, keepdims=True), more, axis=1) if value is None else np.full((len(x), more), float(value))], axis=1)


def averaged(rule, weeks):
    """The same rule, for a plan that is longer. Where it uses an average, that is still the one over the weeks that the company looks at."""
    line = [replace(x, over=weeks) for x in rule.line]
    return replace(rule, line=line, full=line if rule.full is rule.line else [replace(x, over=weeks) for x in rule.full])


def some(rule, rows):
    """The same rule, for only some of the rows, or for a row more than once."""
    line, at = [replace(x, value=x.value[rows]) for x in rule.line], {int(r): k for k, r in enumerate(np.arange(len(rule.size))[rows])}
    return replace(rule, line=line, other=[(source, at[row], *rest) for source, row, *rest in rule.other if row in at], full=line if rule.full is rule.line else [replace(x, value=x.value[rows]) for x in rule.full],
                   **{k: getattr(rule, k)[rows] for k in ("size", "least", "first", "every", "day")})
