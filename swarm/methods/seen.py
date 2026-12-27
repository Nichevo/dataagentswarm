"""What a method may look at: one number as it was at the end of one day, the steps to come, and what was known in advance."""
from dataclasses import replace

import numpy as np
import pandas as pd

from ..tools.dates import DAY, dates_after
from ..tools.tables import pivot
from ..tools.wanted import nothing_left, things_as, wanted
from .groups import alike
from .new_things import carried_over, getting_going

QUICK = 1000                                    # things to look at for a quick look, if there are at least twice as many
MANY = 200                                      # groups that a file may put things in
LEARN = 8                                       # dates until today that something has to be known for, before anybody can say what it does
CLOSED = .02                                    # a day on which so little goes on, next to other days, is a closed day


class Seen:
    def __init__(self, run, n, day=None, quick=False):
        self.now, self.n, self.quick = run, n, quick
        self.run = run.at(day) if day is not None and pd.Timestamp(day) < run.today else run
        self.level, self.step = run.is_level(n), run.step(n)
        y = self.run.history(n)
        self.y = carried_over(run, n, y if self.level else wanted(y, nothing_left(self.run, n, y)), self.run.today)
        if quick:
            self.y = self.y.loc[:, self.y.columns.isin(some_things(run, n))]
        self.dates = dates_after(self.y.index, self.step, self.run.today + DAY * run.ahead)
        self.both = self.y.index.append(self.dates)
        self.rising = None if self.level else getting_going(run, n, self.y, self.both)
        self.shut = self.closed()
        if self.shut is not None:                               # a closed day says nothing about the others
            self.y = self.y.mask(self.shut[:len(self.y)])

    @property
    def things(self):
        return self.y.columns

    def group(self, name):
        """The group of each thing, as a number from 0. `name` is "everything", "each one", or one of the groups that the files or the numbers themselves have in them."""
        if name == "everything":
            return np.zeros(len(self.things), int)
        if name == "each one":
            return np.arange(len(self.things))
        some = ways_to_group(self.now, self.n)
        every = some[name] if name in some else pd.Series(self.now.groups(self.n)[name], some.index)           # one with very many members is no way to group for a pattern, but others can use it
        return pd.factorize(every.reindex(self.things))[0]

    # What was known in advance

    def on_dates(self, driver):
        """An outside influence for each step until now and to come, and the name that each thing has there, or None if it is the same for all things."""
        t = self.run.table(driver.table)
        x = pivot(t, replace(driver, things=tuple(t.columns("thing"))), self.both, average=True)
        if (steps := round(t.step / max(self.step, 1))) > 1:
            x = x.ffill(limit=steps - 1)                        # a number for a whole week holds on each day of it
        return x, things_as(self.n, self.things, driver.things)

    def lined_up(self, driver):
        """The same, for each thing that this number is about."""
        x, names = self.on_dates(driver)
        x = x.reindex(columns=names) if names is not None else x.iloc[:, [0] * len(self.things)]
        return x.set_axis(self.things, axis=1)

    def names(self, column):
        """The names of days that a file has, such as holidays, for each step until now and to come."""
        return self.run.names_on(*column, self.both)

    def closed(self):
        """For each step until now and each one to come, and for each thing: is it known in advance that nothing can happen? None if nothing ever says so."""
        says = says_closed(self.now, self.n)
        return np.any([self.lined_up(driver).to_numpy(float) == value for driver, value in says], axis=0) if says else None


def seen(run, n, day=None, quick=False):
    """What a method may look at. Many methods look at the same thing, one after the other, so it is kept until the next number."""
    last, days = run.kept.get("seen", (None, None))
    if last != (n, quick):
        days = {}
        run.kept["seen"] = (n, quick), days
    if day not in days:
        days[day] = Seen(run, n, day, quick)
    return days[day]


def known(run, key, work):
    """What is worked out once, and then kept for as long as this agent works on these files."""
    if key not in run.kept:
        run.kept[key] = work()
    return run.kept[key]


def ways_to_group(run, n):
    """Every way to put the things together: as a file says, and as the numbers themselves say. A table with a row for each thing."""
    def work():
        y, out = run.history(n), {}
        for name, group in run.groups(n).items():
            if len(set(group)) <= max(MANY, len(group) // 5):
                out[name] = group
        twins = [pd.factorize(g)[0].tolist() for g in out.values()]
        for k, c in enumerate(n.things):
            total = y.T.groupby(level=k).sum().T
            if (found := alike(total)) is not None:
                group = y.columns.get_level_values(k).map(dict(zip(total.columns, found))).to_numpy()
                if pd.factorize(group)[0].tolist() not in twins:            # things that turn out to move alike can be the very families that a file already has
                    out[f"group found in {c}"] = group
        return pd.DataFrame(out, y.columns)
    return known(run, (n, "ways to group"), work)


def some_things(run, n):
    """A part that looks like the whole: every tenth item, say, from the biggest to the smallest, with all of its stores. None if there are too few things for that to save any work."""
    def work():
        y = run.history(n)
        if y.shape[1] < 2 * QUICK:
            return None
        names = max((y.columns.get_level_values(k) for k in range(y.columns.nlevels)), key=lambda names: names.nunique())
        size = y.abs().sum().groupby(names.to_numpy()).sum().sort_values(ascending=False, kind="stable")
        return y.columns[names.isin(size.index[::round(y.shape[1] / QUICK)])]
    return known(run, (n, "some"), work)


def told_ahead(run, n):
    """Every number that is known in advance for the things of this one, or for some kind of them, such as a price, or the days a store is closed. Whether it matters is for a method to find out.

    It needs some past for that. A plan that only begins today has none, and nobody could say what it does to a number."""
    plans, out = set(run.read("connections").query("kind == 'plan for'").other), []
    for driver in run.numbers("ahead"):
        fits = [next((mine for mine in n.things if run.family(n.table, mine) == run.family(driver.table, c)), None) for c in driver.things]
        rows = run.table(driver.table).rows
        if None not in fits and len(set(fits)) == len(fits) and str(driver) not in plans and rows[driver.when][rows[driver.column].notna() & (rows[driver.when] <= run.today)].nunique() >= LEARN:
            out.append(replace(driver, things=tuple(fits)))
    return out


def says_closed(run, n):
    """What says in advance that nothing can happen, such as a list of the days on which each shop is open, with the value that says so. That needs no test: nobody sells anything in a closed shop."""
    def work():
        out, y = [], run.history(n)
        started = y.where(((y != 0) & y.notna()).cumsum() > 0).to_numpy(float)
        past = object.__new__(Seen)
        past.now = past.run = run
        past.n, past.y, past.both, past.step = n, y, y.index, run.step(n)
        for driver in told_ahead(run, n) if not run.is_level(n) else []:
            all_ = run.table(driver.table).rows[driver.column]
            if all_.nunique() != 2:
                continue
            x = past.lined_up(driver).to_numpy(float)
            for value in (all_.min(), all_.max()):
                on, off = started[x == value], started[(x != value) & ~np.isnan(x)]
                if np.sum(~np.isnan(on)) >= 10 and np.nansum(off) > 0 and np.nanmean(on) < CLOSED * np.nanmean(off):
                    out.append((driver, value))
                    break
        return out
    return known(run, (n, "closed"), work)
