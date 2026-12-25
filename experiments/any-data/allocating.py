"""Shares a number from above out over what is below it: a region over its stores and items, a year over its months.

A target or a forecast is often made for a whole region, a whole family or a whole year. To be of use it has to be there for each
store, each item and each week. Nobody tells the brains how to break it down. They have several ways, all from what happened before, and
the test is the same for each: go back to an earlier day, take the real total of what came after it, share it out, and see how far
that is from what each store really sold of each item. The simplest one keeps the job unless another one clearly does better.

Every way is a weight for each thing in each step. A number from above is shared out in proportion to it, so it always adds up again.
    how large     what each thing did lately. How far back that looks is what the ways differ in
    when          the shape of the year, only as far as it came back in the years that are known. First what everything has in common,
                  then what a family or a store adds to that, and then each thing by itself
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from answering import CLEARLY, MODELS as ALL_AT_ONCE, MONTH, TOTALS, Forecaster, as_at, begun, pick, picks_apart, shape_of_week, taken_into_account
from connecting import Number, name_of
from reading import Grid, ends, next_date

MEMORY = {"the newest weeks count most": 28, "the last months count most": 91, "the whole year counts": 364}      # days after which something counts for half
EVENLY, YEAR_AGO, OWN = "evenly", "the same time last year", "their own forecasts"
A_YEAR_BEFORE, LAST_YEAR = "the same time a year before", "the last 12 months"          # what a number from above is held against
MODELS = *ALL_AT_ONCE, TOTALS                    # what only looks a few months ahead
SHAPE = ", with the shape of the year"
FEW = 8                                         # steps of history that are needed before anything can be tried
ONE_YEAR = .5                                   # how much of the shape of a year is believed when only one year is known, so that nobody can tell if it comes back
YEARS = 3                                       # to look back for it
YEAR, QUARTER = 364, 91                         # days, in whole weeks
ABOUT = 2.                                      # a number from above may be this many times as large, or as small, as what is known of it
AGREE = .01                                     # two numbers from above that differ by less than this are the same


# Weights

def days_in(first, last, start, stop):
    """How many days each step, from `first` to `last`, has in each period, from `start` to `stop`. All of them are dates, and both ends count."""
    first, last, start, stop = (np.asarray(x, "datetime64[D]").astype(int) for x in (first, last, start, stop))
    return np.maximum(np.minimum(last[:, None], stop) - np.maximum(first[:, None], start) + 1, 0)


def last_days(dates, step):
    return pd.DatetimeIndex(ends(pd.Series(dates), step))


def in_months(dates, step):
    """How many days each step has in each month of the calendar, and those months."""
    last = last_days(dates, step)
    months = pd.date_range(dates[0].replace(day=1), last[-1], freq="MS")
    return days_in(dates, last, months, months + pd.offsets.MonthEnd(0)).astype(float), months


def came_back(rest, size):
    """How far what a year showed was there in the next year too, from 0 to 1. `rest` is years x months x groups, the newest year first."""
    if len(rest) < 2:
        return ONE_YEAR
    before = np.stack([rest[k + 1:].mean(axis=0) for k in range(len(rest) - 1)])
    return float(np.clip((size * before * rest[:-1]).sum() / max((size * before ** 2).sum(), 1e-12), 0, 1))


def shape_of_the_year(y, step, groupings):
    """A factor for each month of the year and each column of y, and how far each of the groupings was believed. All 1 if less than a year is known.

    `groupings` go from everything together to each one alone. Each of them only has to explain what the ones before it left over.
    """
    days, months = in_months(y.index, step)
    share, full = days / days.sum(axis=1, keepdims=True), days.sum(axis=0) >= .9 * months.days_in_month       # months of which everything is known
    use = np.flatnonzero(full)[-12 * YEARS:]
    use, things = use[len(use) % 12:], y.shape[1]
    if len(use) < 12:
        return np.ones((12, things)), {}
    known = y.to_numpy(float)
    each = np.nan_to_num(share.T[use] @ np.nan_to_num(known)) / months.days_in_month.to_numpy()[use, None]
    each = each.reshape(-1, 12, things)[::-1]                                   # years x months x things, the newest year first
    alive = (each.sum(axis=1) > 0).all(axis=0)                                  # what was not there all the time says nothing about the time of year
    size, so_far, out, believed = each[0].sum(axis=0) * alive, np.zeros_like(each), np.ones((12, things)), {}
    for name, group in groupings.items():
        many = group.max() + 1
        add_up = lambda x: np.stack([np.bincount(group, row * alive, many) for row in x.reshape(-1, things)]).reshape(*x.shape[:-1], many)
        total, weight = add_up(each), np.maximum(np.bincount(group, size, many), 1e-12)
        rest = total / np.maximum(total.mean(axis=1, keepdims=True), 1e-12) - 1 - add_up(so_far * size) / weight
        rest[:, :, total.sum(axis=(0, 1)) <= 0] = 0
        believed[name] = came_back(rest, np.bincount(group, size, many))
        out += believed[name] * rest.mean(axis=0)[:, group]
        so_far += rest[:, :, group]
    order = (months.month.to_numpy()[use[:12]] - 1).argsort()
    return np.maximum(out[order], .05), believed


class Ways:
    """All the ways to share something out over the columns of y, from what was known at one moment. They are only worked out when somebody asks for them."""

    def __init__(self, y, step, dates, groupings, own=None):
        """`dates` are the steps to come. `own` is what the brains expect of each thing in those steps, if they have looked that far."""
        self.y, self.step, self.dates, self.groupings, self.own, self.shape = begun(y), step, dates, groupings, own, None

    def names(self):
        """Simplest first."""
        year = (self.y.index[-1] - self.y.index[0]).days + self.step >= 364
        out = [EVENLY] + [m for m in reversed(MEMORY)]
        out += [m + SHAPE for m in reversed(MEMORY)] + [YEAR_AGO] if year else []
        return out + ([OWN] if self.own is not None else [])

    def ask(self, name):
        """A weight for each step to come and each thing."""
        if name == EVENLY:
            return np.ones((len(self.dates), self.y.shape[1])) * self.long()[:, None]
        if name == OWN:
            return np.maximum(self.own.reindex(index=self.dates, columns=self.y.columns).fillna(0).to_numpy(), 0)
        if name == YEAR_AGO:
            return self.a_year_ago()
        past, future = self.of_the_year() if name.endswith(SHAPE) else (np.ones(self.y.shape), np.ones((len(self.dates), self.y.shape[1])))
        if self.step < 2:
            week = shape_of_week(self.y.sum(axis=1).to_frame())[:, 0]
            past, future = past * week[self.y.index.dayofweek, None], future * week[self.dates.dayofweek, None]
        ago = (self.y.index[-1] - self.y.index).days.to_numpy()
        count = .5 ** (ago / MEMORY[name.removesuffix(SHAPE)])[:, None] * self.y.notna().to_numpy()
        size = (count * np.nan_to_num(self.y.to_numpy())).sum(axis=0) / np.maximum((count * past).sum(axis=0), 1e-12)
        return np.maximum(size, 0) * future * self.long()[:, None]

    def long(self):
        """How long each step is, next to an ordinary one. Not every month has as many days."""
        days = (last_days(self.dates, self.step) - self.dates).days.to_numpy() + 1
        return days / np.median(days)

    def of_the_year(self):
        if self.shape is None:
            months, self.believed = shape_of_the_year(self.y, self.step, self.groupings)
            self.shape = []
            for dates in (self.y.index, self.dates):
                days, which = in_months(dates, self.step)
                self.shape.append(days / days.sum(axis=1, keepdims=True) @ months[which.month.to_numpy() - 1])
        return self.shape

    def a_year_ago(self):
        """What each thing did around the same time. Two weeks before and after count too, as one week says little."""
        years = -(-((self.dates[-1] - self.y.index[-1]).days) // 364)
        around = max(round(MONTH / self.step), 1)
        flat = self.y.fillna(0).rolling(around + 1 - around % 2, center=True, min_periods=1).mean()
        ago = self.dates - (pd.DateOffset(years=years) if self.step >= 28 else pd.Timedelta(days=364 * years))
        return np.nan_to_num(flat.reindex(ago, method="nearest", tolerance=pd.Timedelta(days=max(self.step, 3))).to_numpy())


# Sharing out

def share_out(weight, limits):
    """The numbers from above over the cells of `weight`, which is pieces of time x things.

    `limits` holds the numbers from above, as (period of each piece, group of each thing, periods x groups). -1 is in none of them. With more
    than one, such as a target for each region and one for each family, the cells are put right for one after the other until both hold.
    """
    x = weight.astype(float).copy()
    for period, group, total in limits:                         # nothing is known of what is below it, so it is shared evenly
        have = added_up(x, period, group, total.shape)
        for p, g in zip(*np.nonzero((have <= 0) & (np.nan_to_num(total) > 0))):
            x[np.ix_(period == p, group == g)] = 1.
    for _ in range(1 if len(limits) == 1 else 200):
        most = 0.
        for period, group, total in limits:
            have, there = added_up(x, period, group, total.shape), (period >= 0)[:, None] & (group >= 0)
            by = np.where((have > 0) & ~np.isnan(total), total / np.where(have > 0, have, 1), 1.)
            x = np.where(there, x * by[period][:, group], x)
            most = max(most, np.abs(by - 1).max(initial=0))
        if most < 1e-6:
            break
    return x


def added_up(x, period, group, shape):
    """The total of the cells in each period and group."""
    out = np.zeros((shape[0] + 1, shape[1] + 1))
    rows = np.zeros((shape[0] + 1, x.shape[1]))
    np.add.at(rows, period, x)
    np.add.at(out.T, group, rows.T)
    return out[:-1, :-1]


def in_whole_pieces(x, period, group):
    """The same in whole pieces, and the totals stay what they are, as far as those are whole.

    First each thing gets a whole number for the period. The pieces that are left go to whoever lost the most by rounding down. Then each thing
    spreads its pieces over the steps, and what is left over in one step is taken along to the next.
    """
    out = np.zeros_like(x)
    for p in np.unique(period):
        rows = np.flatnonzero(period == p)
        total = x[rows].sum(axis=0)
        whole = np.floor(total + 1e-9)
        rest, left = total - whole, np.round(np.bincount(group, total - whole)).astype(int)
        order = np.lexsort((-rest, group))
        place = np.arange(len(order)) - np.searchsorted(group[order], group[order])
        whole[order[place < left[group[order]]]] += 1
        steps = np.cumsum(x[rows], axis=0) * np.where(total > 0, whole / np.where(total > 0, total, 1), 0)
        out[rows] = np.diff(np.floor(steps + .5 - 1e-9), axis=0, prepend=0)
        out[rows[-1]] += whole - out[rows].sum(axis=0)
    return out


def a_year_before(y, step, first, last, today):
    """What came in the same time a year before each period, for each thing. If that is not over yet, or not known, it is as much for each day as in the last 12 months. Also says which of the two it is."""
    ago = [pd.DatetimeIndex(x - pd.DateOffset(years=1)) for x in (first, last)]
    known, ends_ = (ago[0] >= y.index[0]) & (ago[1] <= today), last_days(y.index, step)
    x, lately = np.nan_to_num(y.to_numpy(float)), y.index > today - pd.Timedelta(days=364)
    each_day = x[lately].sum(axis=0) / (lately.sum() * step)
    out = np.where(known[:, None], days_in(y.index, ends_, *ago).T / step @ x, np.outer((last - first).days + 1, each_day))
    return out, [A_YEAR_BEFORE if k else LAST_YEAR for k in known]


# Trying them out

def marks_of(said, real, blocks):
    """How far each thing is off in each block: all units together, and the typical thing. The totals are right by construction, so there is nothing to lean to."""
    off, big, both = off_by(said, real, blocks)
    return off.sum() / max(big.sum(), 1e-9), 0., 2 * (off[both > 0] / both[both > 0]).mean() if (both > 0).any() else 0.


def off_by(said, real, blocks):
    """For each thing: the units it was off, the units there were, and both together."""
    said, real = (np.stack([np.bincount(blocks, column) for column in x.T], axis=1) for x in (said, real))
    return np.abs(said - real).sum(axis=0), real.sum(axis=0), (said + real).sum(axis=0)


def earlier_days(first, today, until):
    """Four earlier days to try it on. There should be a year before each of them, or nobody can tell if a season comes back. If the files do not go back that far,
    the stretch that is shared out gets shorter."""
    days = [today - pd.Timedelta(days=until + QUARTER * k) for k in (3, 2, 1, 0)]
    after_a_year = lambda days: [d for d in days if (d - first).days >= YEAR]
    if len(found := after_a_year(days)) > 1:
        return found
    return after_a_year([today - pd.Timedelta(days=QUARTER * k) for k in (4, 3, 2, 1) if QUARTER * k < until]) or days


def comparable(marks):
    """Only the days on which every way could be tried. Those are the last ones, because some ways need a year of history first."""
    days = min(map(len, marks.values()), default=0)
    return {way: m[-days:] for way, m in marks.items()}


# Which files hold numbers from above, and what are they about?

@dataclass
class Given:
    """Numbers from above, and what they are about."""
    number: Number                              # the numbers from above
    about: Number                               # what they are about, such as the sales of each item in each store
    by: tuple                                   # for each kind of thing in them: (the kind of thing below it, the list that says what belongs to what)
    says: str                                   # what one of them is about, such as "each region"
    ratio: float                                # how large they are next to what is known of the same groups
    others: tuple = ()                          # other numbers that they could be about just as well

    def group(self, data):
        """The number of the group that each thing is in, or -1 if there is none, and the names of the groups."""
        things, groups = data.wide(self.about).columns, data.wide(self.number).columns
        if not self.by:
            return np.zeros(len(things), int), groups
        names = [things.get_level_values(self.about.things.index(c)) for c, _ in self.by]
        names = [x if facts is None else x.map(facts) for x, (_, facts) in zip(names, self.by)]
        return groups.get_indexer(names[0] if len(names) == 1 else pd.MultiIndex.from_arrays(names)), groups


def periods(data, number):
    """The first and the last day of each period in the numbers from above."""
    start, step = data.wide(number).index, data.tables[number.table].step
    if step >= 28 and start.is_month_end.all():                 # written as the last day of the month
        start = pd.DatetimeIndex([d.replace(day=1) - pd.DateOffset(months=round(step / 30.44) - 1) for d in start])
    return start, last_days(start, step)


def belongs(data, table, column, n):
    """How this kind of thing goes with the things of a number: the kind of thing below it, and what belongs to what. None if it does not."""
    family = data.family[table, column][0]
    for c in n.things:
        if data.family[n.table, c][0] == family:
            return c, None
    for t in data.tables.values():
        if t.shape == "facts" and t.name != table:
            for name in [name for name in t.columns("thing") if t.rows[name].is_unique]:
                for fact in [f for f in t.columns("thing") if f != name and data.family[t.name, f][0] == family]:
                    for c in [c for c in n.things if data.family[n.table, c][0] == data.family[t.name, name][0]]:
                        return c, dict(zip(t.rows[name], t.rows[fact]))


def numbers_from_above(data, plans=()):
    """Every file with numbers for the time to come that are about more things together, or about a longer time, than something the files know from day to day.

    `plans` are the ones of which it is known already what they are for, such as what will be made each week."""
    out = []
    for g in [g for g in data.numbers("ahead") if g not in plans]:
        t, found = data.tables[g.table], []
        if not isinstance(t, Grid) or periods(data, g)[1][-1] <= data.today:
            continue
        for n in [n for n in data.numbers("amount") if n.table != g.table and data.tables[n.table].step <= t.step and not data.tables[n.table].name.startswith("(")]:
            by = [belongs(data, g.table, c, n) for c in g.things]
            coarser = t.step > 1.5 * data.tables[n.table].step or len(by) < len(n.things) or any(b and b[1] is not None for b in by)
            if None in by or len({c for c, _ in by}) < len(by) or not coarser:
                continue
            given = Given(g, n, tuple(by), " and ".join(g.things) if not any(c.startswith("(") for c in g.things) else "each group", 1.)
            far = how_far(data, given)
            if far is not None and far[0] < np.log(ABOUT):
                given.ratio = far[1]
                found.append((far[0], len(n.things), given))
        if found:
            near = [f for f in found if f[0] <= min(f[0] for f in found) + np.log(1.1)]         # those within a tenth of each other are the same. Then it is about what is known in the most detail
            best = max(near, key=lambda f: (f[1], -f[0]))[-1]
            best.others = tuple(f[-1].about for f in near if f[-1] is not best)
            out.append(best)
    return out


def how_far(data, given):
    """How far numbers from above are from what is known of the same groups: over the same time if they go back, and otherwise a day next to a day of the last year. Returns that, and the usual ratio."""
    group, _ = given.group(data)
    if (group < 0).mean() > .5:
        return None
    y = data.wide(given.about).fillna(0)
    y = y[y.index <= data.today]
    first, last = periods(data, given.number)
    says, days = data.wide(given.number).to_numpy(float), (last - first).days.to_numpy() + 1
    inside = days_in(y.index, last_days(y.index, data.tables[given.about.table].step), first, last).T
    whole = (inside.sum(axis=1) >= .97 * days) & (last <= data.today)
    there, length = group >= 0, data.tables[given.about.table].step
    add_up = lambda x: np.stack([np.bincount(group[there], row[there], says.shape[1]) for row in np.atleast_2d(x)])
    if whole.any():
        ratio = says[whole] / np.maximum(add_up(inside[whole] / length @ y.to_numpy()), 1e-9)
    else:
        lately = y[y.index > data.today - pd.Timedelta(days=364)]
        ratio = (says / days[:, None])[last > data.today] / np.maximum(add_up(lately.mean() / length), 1e-9)
    ratio = np.log(np.maximum(ratio[~np.isnan(ratio)], 1e-9))
    return (np.median(np.abs(ratio)), float(np.exp(np.median(ratio)))) if len(ratio) else None


# The one who does it

@dataclass
class Shared:
    """Numbers from above, shared out."""
    given: Given
    way: str                                    # the way for everything together
    ways: list                                  # and for each group
    off: float                                  # how far a thing will be off in a month, if the numbers from above are right. Not a number if there is too little history to try it
    evenly: float                               # and how far if they were shared out evenly
    totals: pd.DataFrame                        # for each group and period: the number, what of it came already, what was left to share out, and what the brains expect
    answer: pd.DataFrame = None                 # steps to come x things. If there are more numbers from above about the same thing, all of them hold in it
    against: tuple = ()                         # other numbers from above that cannot be true together with this one, with both totals


class Allocator:
    """Shares out every number from above that the files have."""

    def __init__(self, data, ask, locked=None):
        """`locked` holds the way that had the job for each of them the last time."""
        self.data, self.ask, self.locked, self.far = data, ask, locked or {}, {}

    def expected(self, data, n, dates):
        """What the brains expect of each thing in these steps. Models that learned to look a few months ahead stay out of it if that is not enough."""
        days = (last_days(dates, self.data.tables[n.table].step)[-1] - data.today).days
        if days <= self.ask.ahead:
            return self.ask.answer(data, n).reindex(dates)
        far = self.far.setdefault(days, Forecaster(self.data, self.ask.found, self.ask.memory, False, days, self.ask.allowed, 0))
        base, *extra = self.ask.pick(n).split(", with ")
        name = ", with ".join(["pattern of everything" if base in MODELS else base, *(e for e in extra if e not in MODELS)])
        tools = far.tools(data, n, far.dates(data, n), taken_into_account(name, self.ask.could_matter(n)))
        return tools[name if name in tools else next(iter(tools))]().reindex(dates)

    def steps(self, n, y, until):
        """The steps to come after y, up to the one that `until` is in."""
        step, day, out = self.data.tables[n.table].step, y.index[-1], []
        while (day := next_date(day, step)) <= until:
            out.append(day)
        out = pd.DatetimeIndex(out)
        return out[out.dayofweek.isin(y.index.dayofweek)] if step < 2 else out                  # leave out the days it is always closed

    def ways(self, data, n, dates):
        y = self.ask.history(data, n, wanted=False)
        return Ways(y, data.tables[n.table].step, dates, self.ask.groupings(data, n, y), self.expected(data, n, dates) if self.ask.can(n) else None)

    def tried(self, given):
        """How far off each way was on earlier days, when the real totals are shared out: the marks of each way, and what each group was off, as {way: days x groups}."""
        n, step = given.about, self.data.tables[given.about.table].step
        first, last = periods(self.data, given.number)
        y, today, (group, names) = self.ask.history(self.data, n, wanted=False), self.data.today, given.group(self.data)
        length = max(round((last[-1] - first[-1]).days + 1), 1)
        until = min((last[-1] - today).days, max(364, length))                                  # a year is enough to see how it goes
        days = self.ask.days(n) if until <= self.ask.ahead else earlier_days(y.index[0], today, until)
        ends_, marks, apart = last_days(y.index, step), {}, {}
        for day in days:
            known = ends_ <= day
            dates = y.index[~known & (ends_ <= day + pd.Timedelta(days=max(until, self.ask.ahead if until <= self.ask.ahead else 0)))]
            if known.sum() < max(FEW, len(dates) / 4) or not len(dates):                        # less than that says too little about what comes after it
                continue
            past = self.past(day)
            ways, real, since = self.ways(past, n, dates), y.loc[dates], (dates - dates[0]).days.to_numpy()
            things = real.columns.get_indexer(ways.y.columns)
            real, mine = real.to_numpy()[:, things], group[things]
            period, month = since // length, since // max(MONTH, round(step))
            limits = [(period, mine, added_up(real, period, mine, (period.max() + 1, len(names))))]
            real = np.where(mine >= 0, real, 0)
            for name in ways.names():
                said = np.where(mine >= 0, share_out(ways.ask(name), limits), 0)
                marks.setdefault(name, []).append(marks_of(said, real, month))
                off, big, _ = off_by(said, real, month)
                apart.setdefault(name, []).append([np.bincount(mine[mine >= 0], x[mine >= 0], len(names)) for x in (off, big)])
        return comparable(marks), {k: np.array(m) for k, m in comparable(apart).items()}

    def past(self, day):
        if day not in self.ask.past:
            self.ask.past[day] = as_at(self.data, day)
        return self.ask.past[day]

    def share(self, givens):
        """Shares out numbers from above that are all about the same number, so that every one of them holds."""
        n, step = givens[0].about, self.data.tables[givens[0].about.table].step
        y, today = self.ask.history(self.data, n, wanted=False), self.data.today
        when = [periods(self.data, g.number) for g in givens]
        dates = self.steps(n, y, max(last[-1] for _, last in when))
        ways, out = self.ways(self.data, n, dates), []
        cut = np.unique(np.concatenate([[today + pd.Timedelta(days=1)], *([*first, *(last + pd.Timedelta(days=1))] for first, last in when)]).astype("datetime64[D]"))
        first, last = np.maximum(dates.to_numpy("datetime64[D]"), np.datetime64(today, "D") + 1), last_days(dates, step).to_numpy("datetime64[D]")
        pieces = [(k, max(a, c), min(b, d - 1)) for k, (a, b) in enumerate(zip(first, last)) for c, d in zip(cut[:-1], cut[1:]) if max(a, c) <= min(b, d - 1)]       # a week can be partly in one month and partly in the next
        of, start, stop = (np.array(x) for x in zip(*pieces))
        part = ((stop - start).astype(int) + 1) / ((last - first).astype(int) + 1)[of]
        own, limits, weight = self.expected(self.data, n, dates).reindex(columns=y.columns).fillna(0).to_numpy() if self.ask.can(n) else None, [], None
        for g, (a, b) in zip(givens, when):
            marks, apart = self.tried(g)
            way, by_group, off = choose(marks, apart, self.locked.get(str(g.number)))
            group, names = g.group(self.data)
            total, use = self.data.wide(g.number).to_numpy(float), b > today
            came = days_in(y.index, last_days(y.index, step), a[use], b[use]).T / step @ np.nan_to_num(y.to_numpy())
            came = np.stack([np.bincount(group[group >= 0], row[group >= 0], len(names)) for row in came])
            left = np.where(np.isnan(total[use]), np.nan, np.maximum(total[use] - came, 0))
            period = np.array([next((k for k, (c, d) in enumerate(zip(a[use].to_numpy("datetime64[D]"), b[use].to_numpy("datetime64[D]"))) if c <= s <= d), -1) for s in start])
            limits.append((period, group, left))
            if weight is None:                                  # with more than one, the way of the first is what the others are put right on
                asked, by_group = {}, by_group or [way] * len(names)
                for name in dict.fromkeys([way, *by_group]):
                    asked[name] = ways.ask(name)
                pick_ = np.array([by_group[k] if k >= 0 else way for k in group], dtype=object)
                weight = np.stack([asked[name][:, i] for i, name in enumerate(pick_)], axis=1)[of] * part[:, None]
            before, than = a_year_before(y, step, a[use], b[use], today)
            before = np.stack([np.bincount(group[group >= 0], row[group >= 0], len(names)) for row in before])
            mine = own[of] * part[:, None] if own is not None else np.full((len(of), len(group)), np.nan)
            rows = pd.DataFrame([dict(group=name_of(name) if g.by else "everything", first=c, last=d, given=t, came=x, left=l, expected=e, before=v, than=than[k], way=w)
                                 for k, (c, d) in enumerate(zip(a[use], b[use]))
                                 for name, t, x, l, e, v, w in zip(names, total[use][k], came[k], left[k], came[k] + np.bincount(group + 1, mine[period == k].sum(axis=0), len(names) + 1)[1:], before[k], by_group or [way] * len(names))])
            out.append(Shared(g, way, by_group or [way] * len(names), off, np.mean([m[0] for m in marks[EVENLY]]) if marks else np.nan, rows.dropna(subset="given")))
        x = share_out(weight, limits)
        for k, (period, group, left) in enumerate(limits):
            have = added_up(x, period, group, left.shape)
            if (off := np.abs(np.nansum(have - left)) / max(np.nansum(left), 1e-9)) > AGREE:
                out[k].against = float(np.nansum(have)), float(np.nansum(left))
        if any(s.against for s in out):                         # they cannot all be true, so a person has to say which one is. Until then the first one counts
            x = share_out(weight, limits[:1])
        inside = np.any([(period >= 0)[:, None] & (group >= 0) for period, group, _ in (limits[:1] if any(s.against for s in out) else limits)], axis=0)
        x = np.where(inside, x, 0)
        if (np.nan_to_num(y.to_numpy()) % 1 == 0).all():
            period, group, _ = limits[0]
            x = in_whole_pieces(x, period, group)
        answer = np.zeros((len(dates), x.shape[1]))
        np.add.at(answer, of, x)
        answer = pd.DataFrame(answer, dates, y.columns)
        for s in out:
            s.answer = answer
        return out

    def everything(self):
        """Every number from above in the files, shared out."""
        found, out = numbers_from_above(self.data, set(self.ask.found["plan"].values())), []
        for n in dict.fromkeys(g.about for g in found):
            out += self.share([g for g in found if g.about == n])
        return out


def choose(marks, apart, locked=None):
    """The way for everything, and a way of its own for each group that is clearly closer with another one. Also how far off that will be, each time chosen on the other days only."""
    if not marks:
        return list(MEMORY)[1], [], np.nan                      # too little history to try anything
    def groups(way, days):
        off, big = (np.stack([apart[k][days, i].sum(axis=0) for k in apart]) for i in (0, 1))
        miss = off / np.maximum(big, 1e-9)
        names, mine = list(apart), list(apart).index(way)
        return [names[k] if miss[k, g] < CLEARLY * miss[mine, g] else way for g, k in enumerate(miss.argmin(axis=0))]
    way, days = pick(marks, locked), range(len(next(iter(marks.values()))))
    off = []
    for d, best in enumerate(picks_apart(marks)):
        others = [k for k in days if k != d] or [d]
        by_group = groups(best, others)
        off.append(sum(apart[w][d, 0, g] for g, w in enumerate(by_group)) / max(sum(apart[w][d, 1, g] for g, w in enumerate(by_group)), 1e-9))
    return way, groups(way, list(days)), float(np.mean(off))


# On paper

def as_files(data, shared):
    """What `writing.write` puts away: one line for each number from above, the sales of each thing that it stands for, and what a person has to say about it."""
    from remembering import say                                  # which needs the forecaster too
    lines = [s.totals.assign(source=say(data, s.given.number), about=say(data, s.given.about), each=s.given.says, off=s.off, evenly=s.evenly) for s in shared]
    ask = []
    for s in shared:
        source, about = say(data, s.given.number), say(data, s.given.about)
        ask += [(source, f"Is {source} about {about}, or about {' or '.join(say(data, o) for o in s.given.others)}? Until you say so, it is taken as {about}.")] if s.given.others else []
        if s.against:
            first = say(data, next(o for o in shared if o.given.about == s.given.about).given.number)
            ask.append((source, f"{source} asks for {s.against[1]:,.0f} {about} where {first} leaves room for {s.against[0]:,.0f}. They cannot both be true. Which one counts? Until you say so, it is {first}."))
    columns = ["source", "about", "each", "group", "first", "last", "given", "came", "left", "expected", "before", "than", "way", "off", "evenly"]
    return pd.concat(lines)[columns] if lines else pd.DataFrame(columns=columns), {say(data, s.given.about): s.answer for s in shared}, ask
