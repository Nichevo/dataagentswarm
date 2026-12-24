"""The Counter. Counts and adds up, and does nothing clever.

What can be counted follows from the kind of a column, so nobody has to say what a file is about:

    amount      is added up over the last four weeks, for all things together or for each group
    level       is added up over things, but never over time. The stock of Monday plus the stock of Tuesday is no stock
    thing       how many different ones are there with something going on? Not how many are in the list
    events      how many have started and not ended, on any day you like. That is the order book, or the backlog

Each number is there for now, a year ago and five years ago. If a file does not go back that far there is no number, and it says so.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

SPAN = 28                                                       # days that an amount is added up over
YEARS = (0, 1, 5)


@dataclass
class Fact:
    what: str                                                   # "sum", "different", "open" or "late"
    file: str
    column: str                                                 # what is added up or counted
    by: str = ""                                                # the kind of group, such as "store", and which one
    group: str = ""
    years: int = 0                                              # how long ago
    value: float = np.nan                                       # nothing if the file does not go back that far
    until: pd.Timestamp = None


class Counter:
    def __init__(self, data):
        """`data` is what the Reader made of the files: connecting.Data."""
        self.data, self.tables = data, data.tables

    # When

    def moment(self, dates, years, need=0):
        """Where in these dates is "so many years ago"? It is the same weekday, so weeks are held against weeks. None if the file starts later, or if fewer than `need` days come before it."""
        last = np.searchsorted(dates, np.datetime64(self.data.today), "right") - 1
        step = np.median(np.diff(dates[max(last - 50, 0):last + 1])) / np.timedelta64(1, "D")
        at = last - round(years * 365.25 / step) if step <= 7 else last - years * round(365.25 / step)
        return None if at < 0 or (dates[at] - dates[0]) / np.timedelta64(1, "D") + step < need else at

    # By what

    def groups(self, t, by):
        """The group of each thing in a series, or nothing. `by` is a column of the file, or a fact from another file, such as the family."""
        if not by:
            return None
        if by in t.columns("thing"):
            return np.asarray(t.names(by) if not isinstance(t.things, pd.MultiIndex) else t.things.get_level_values(t.columns("thing").index(by)))
        thing, fact = next(k for k in self.data.context(t.name) if k[1] == by)
        return pd.Series(self.groups(t, thing)).map(self.data.context(t.name)[thing, fact]).to_numpy()

    def ways(self, name):
        """Everything that this file can be cut by."""
        t = self.tables[name]
        return ["", *t.columns("thing"), *dict.fromkeys(fact for _, fact in self.data.context(name))]

    # Counting

    def rows(self, t, column, years):
        """One number for each thing: the sum over four weeks for an amount, and the last reading for a level."""
        kind = t.kind[column]
        if (at := self.moment(t.dates, years, 0 if kind == "level" else SPAN)) is None:
            return None, None
        x = t.numbers[column]
        if kind != "level":
            first = np.searchsorted(t.dates, t.dates[at] - pd.Timedelta(days=SPAN), "right")
            return np.nansum(x[first:at + 1], axis=0), t.dates[at]
        return np.nan_to_num(x[at]), t.dates[at]

    def series(self, name, column, by="", years=YEARS, thing=None):
        """Adds up a column, or with `thing` counts how many different ones have something in it."""
        t, out = self.tables[name], []
        group = self.groups(t, by)
        for back in years:
            x, until = self.rows(t, column, back)
            what = dict(what="different" if thing else "sum", file=name, column=thing or column, by=by, years=back, until=until)
            if x is None:
                out.append(Fact(**what))
                continue
            if thing:
                here = pd.DataFrame(dict(thing=self.groups(t, thing), group=group if by else ""))[x > 0]
                found = here.groupby("group").thing.nunique()
            else:
                found = pd.Series(x).groupby(group if by else np.full(len(x), "")).sum()
            out += [Fact(**what, group=g, value=float(v)) for g, v in found.items()]
        return out

    def events(self, name, until=None, by="", years=YEARS):
        """What has started, and did not get to the date in `until` yet: how many rows, and what they add up to. Also how much of it is past its promise."""
        t, out = self.tables[name], []
        real, due = t.columns("when"), t.columns("ahead")
        first = min(real, key=lambda c: t.rows[c].min())
        until = until or real[-1]
        about = lambda c: min([r for r in real if r != first], key=lambda r: (t.rows[r] - t.rows[c]).abs().median())      # the step that a promise is about: the one that comes closest to it
        group = t.rows[by] if by in t.rows else t.rows[t.columns("thing")[0]].map(self.data.context(name)[t.columns("thing")[0], by]) if by else pd.Series("", t.rows.index)
        for back in years:
            day = self.data.today - pd.Timedelta(days=round(back * 365.25 / 7) * 7)
            start = t.rows[first]
            if day < start.min() + pd.Timedelta(days=SPAN):
                out.append(Fact("open", name, "rows", by, years=back))
                continue
            is_open = (start <= day) & ~(t.rows[until] <= day)
            for what, mine in (("open", is_open), *[("late", is_open & (t.rows[c] < day)) for c in due if about(c) == until]):
                for column in ["rows", *t.columns("fixed")]:
                    found = mine.groupby(group).sum() if column == "rows" else t.rows[column].where(mine, 0).groupby(group).sum()
                    out += [Fact(what, name, column, by, g, back, float(v), day) for g, v in found.items()]
        return out

    def everything(self):
        """Every count that makes sense, as one table. A person picks what to see, so nothing has to be asked for in words."""
        out = []
        for name, t in self.tables.items():
            if t.shape == "series":
                for column in t.columns("amount", "level"):
                    ways = self.ways(name)
                    for by in ways:
                        out += self.series(name, column, by)
                        for thing in t.columns("thing"):
                            if thing != by and (by in t.columns("thing") or (thing, by) in self.data.context(name) or not by):
                                out += self.series(name, column, by, thing=thing)
            elif t.shape == "events":
                for until in [c for c in t.columns("when") if t.rows[c].isna().any()]:
                    for by in self.ways(name):
                        out += [Fact(**{**f.__dict__, "what": f"{f.what}: not {until}"}) for f in self.events(name, until, by)]
        return pd.DataFrame(out)
