"""Finds how the files connect, from the values alone.

    in and out     a level changes by what comes in and what goes out
    goes into      one set of amounts is made up of another, along the links in a file
    plan for       something known in advance follows something that really happened
    moves          when this is unusually high, so is that, far more than on the wrong dates
"""
from dataclasses import dataclass, replace
from itertools import product

import numpy as np
import pandas as pd
from scipy.optimize import nnls

from reading import Grid, same_things, yearly

LUCK = 5                                        # how many times further than usual something must be before it is not luck
SLICE = 300                                     # things to look at when there are many more. What holds for these holds for the others


@dataclass(frozen=True)
class Named:
    """A column with names for some dates, such as holidays."""
    table: str
    column: str

    def __str__(self):
        return f"{self.table}.{self.column}"


@dataclass(frozen=True)
class Number:
    """A number for each date and thing: a column of a series, or events counted or added up by one of their dates."""
    table: str
    column: str
    when: str
    things: tuple

    def __str__(self):
        return f"{self.table}.{self.column or 'count'}"


class Data:
    def __init__(self, tables, today):
        self.tables, self.today = {t.name: t for t in tables}, today
        self.family = {}                                    # columns that hold the same things share a family
        for t in tables:
            for c in t.columns("thing"):
                values = set((t.names(c) if isinstance(t, Grid) else t.rows[c].dropna()).unique())
                match = next((f for f, known in self.family.values() if same_things(values, known)), len(self.family))
                self.family[t.name, c] = match, values

    def context(self, table):
        """What other files say about the things in this one, as {(thing, fact): {thing's name: fact}}."""
        out = {}
        for t in self.tables.values():
            for name in [c for c in t.columns("thing") if t.shape == "facts" and t.rows[c].is_unique]:
                for c in self.tables[table].columns("thing"):
                    if t.name != table and self.family[table, c][0] == self.family[t.name, name][0]:
                        for fact in [f for f in t.columns("thing") if f != name and 1 < t.rows[f].nunique() < len(t.rows)]:
                            out[c, fact] = dict(zip(t.rows[name], t.rows[fact]))
        return out

    def families(self, table, things):
        return tuple(self.family[table, c][0] for c in things)

    def numbers(self, *kinds):
        """Every number in the series."""
        return [Number(t.name, c, t.columns("when")[0], tuple(t.columns("thing")))
                for t in self.tables.values() if t.shape == "series" for c in t.columns(*kinds)]

    def named(self):
        """Every column that gives some dates a name."""
        return [Named(t.name, c) for t in self.tables.values() for c in t.columns("named")]

    def names(self, named, grid):
        """The name of each step in a grid of dates, or nothing. In a week with a named day in it, that is the name of the week."""
        t = self.tables[named.table]
        days = (pd.Series(t.said[named.column], t.dates) if isinstance(t, Grid) else t.rows.set_index(t.columns("when")[0])[named.column]).dropna().sort_index()
        at = grid.searchsorted(days.index, "right") - 1
        inside = (at >= 0) & (days.index < grid[at] + pd.Series(grid).diff().median())
        return days[inside].groupby(at[inside]).first().reindex(range(len(grid))).set_axis(grid)

    def grouped(self, families, step):
        """Everything that really happened, for each of these families of things: series, and events counted and added up."""
        for t in self.tables.values():
            if t.shape not in ("series", "events") or t.step > step:
                continue
            places = [[c for c in t.columns("thing") if self.family[t.name, c][0] == f] for f in families]
            columns = t.columns("amount", "level") if t.shape == "series" else [None] + t.columns("fixed")
            for things in product(*places):
                for when, c in product(t.columns("when"), columns):
                    yield Number(t.name, c, when, things)

    def grid(self, number):
        t = self.tables[number.table]
        return pd.DatetimeIndex(t.dates if isinstance(t, Grid) else np.sort(t.rows[number.when].dropna().unique()))

    def wide(self, number, grid=None, late=False, average=False):
        """Dates x things, added up or averaged. On another grid, each date belongs to the step it falls in, or with `late`, to the next one."""
        made, asked = self.__dict__.setdefault("made", {}), (number, average)
        if grid is None and asked in made:                      # already worked out once
            return made[asked].copy(deep=False)
        t = self.tables[number.table]
        table = from_grid(t, number, grid, late, average) if isinstance(t, Grid) else from_rows(t, number, grid, late, average)
        if grid is None:
            table = pd.DataFrame(locked(table.to_numpy()), table.index, table.columns, copy=False)
            made[asked] = table.copy(deep=False)
        return table


def locked(x):
    """The same numbers, but nobody can write in them, because others look at them too."""
    x = x.view()
    x.flags.writeable = False
    return x


def steps_of(when, grid, late):
    """The step of the grid that each date belongs to, and which dates are inside it."""
    at = grid.searchsorted(when, "left") if late else grid.searchsorted(when, "right") - 1
    return at, (at >= 0) & (at < len(grid)) & (True if late else np.asarray(when < grid[-1] + (grid[-1] - grid[-2])))


def from_rows(t, number, grid, late, average):
    """Rows, such as deliveries, added up or counted for each date and thing."""
    when, use = t.rows[number.when].to_numpy(), t.rows[number.when].notna().to_numpy()
    if grid is not None:
        at, inside = steps_of(pd.DatetimeIndex(when), grid, late)
        use &= inside
    place, use = np.zeros(len(when), dtype=np.int64), np.flatnonzero(use)
    codes = [codes_of(t, c) for c in number.things]
    for code, names in codes:
        place = place * (len(names) + 1) + code
        use = use[code[use] >= 0]
    dates, at = (grid, at[use]) if grid is not None else np.unique(when[use], return_inverse=True)
    there, place = np.unique(place[use], return_inverse=True)
    levels = []
    for code, names in reversed(codes):
        levels.insert(0, names[there % (len(names) + 1)])
        there = there // (len(names) + 1)
    things = pd.Index(["all"]) if not levels else pd.Index(levels[0], name=number.things[0]) if len(levels) == 1 else pd.MultiIndex.from_arrays(levels, names=number.things)
    value = t.rows[number.column].to_numpy(float)[use] if number.column else np.ones(len(use))
    known, cell = ~np.isnan(value), at * len(things) + place
    total, count = (np.bincount(cell[known], w, minlength=len(dates) * len(things)).reshape(len(dates), len(things)) for w in (value[known], None))
    return pd.DataFrame(np.where(count > 0, total / np.where(average, np.maximum(count, 1), 1), np.nan), pd.DatetimeIndex(dates), things)


def codes_of(t, column):
    """Which thing is on each row, as a number that goes by the order of the names, and the names. -1 is none."""
    known = t.__dict__.setdefault("codes", {})                  # asked for again and again
    if column not in known:
        code, names = pd.factorize(t.rows[column], sort=True)
        known[column] = code, np.asarray(names, dtype=object)
    return known[column]


def from_grid(t, number, grid, late, average):
    x, dates, things = t.table(number.column).to_numpy(), t.dates, t.things
    if tuple(t.columns("thing")) != tuple(number.things):       # only some of the kinds of things, or in another order
        if number.things:
            names = list(map(t.names, number.things))
            place, things = pd.factorize(names[0] if len(names) == 1 else pd.MultiIndex.from_arrays(names), sort=True)
        else:
            place, things = np.zeros(len(things), int), pd.Index(["all"])
        x = put_together(x.T, place, len(things), average).T
    if grid is not None:
        at, inside = steps_of(dates, grid, late)
        x, dates = put_together(x[inside], at[inside], len(grid), average), grid
    return pd.DataFrame(x, dates, things, copy=False)


def put_together(x, place, many, average=False):
    """Adds up, or averages, the rows of x that have the same place. What is not known does not count, and where nothing is known there is no answer."""
    order = np.argsort(place, kind="stable")
    x, place = x if (order[1:] > order[:-1]).all() else x[order], place[order]
    first, known = np.flatnonzero(np.diff(place, prepend=-1)), ~np.isnan(x)
    out = np.full((many, x.shape[1]), np.nan)
    if len(first) == len(place):                                # one of each, so there is nothing to add up
        out[place] = x
    elif len(first):
        total, count = np.add.reduceat(np.where(known, x, 0.), first, axis=0), np.add.reduceat(known, first, axis=0, dtype=int)
        out[place[first]] = np.where(count > 0, total / np.where(average, np.maximum(count, 1), 1), np.nan)
    return out


def name_of(column):
    """The name of each column of a table of dates x things, such as "S1, 1001"."""
    return ", ".join(map(str, column)) if isinstance(column, tuple) else str(column)


def explained(x, y):
    return 1 - ((y - x) ** 2).sum() / max((y ** 2).sum(), 1e-9)


def a_slice(data, number, some=None):
    """The same data, with only some of the things that this number is about. If it does not matter which, they are spread evenly: that is enough to see how numbers hang together, and much quicker."""
    if some is None:
        have = data.wide(number).columns
        if len(have) <= SLICE:
            return data
        some = have[np.linspace(0, len(have) - 1, SLICE).round().astype(int)]
    part, families = object.__new__(Data), data.families(number.table, number.things)
    part.today, part.family, part.tables = data.today, data.family, {}
    for t in data.tables.values():
        places = [[c for c in t.columns("thing") if data.family[t.name, c][0] == f] for f in families]
        if isinstance(t, Grid):
            use = np.zeros(len(t.things), bool)
            for things in product(*places):
                names = list(map(t.names, things))
                use |= (names[0] if len(names) == 1 else pd.MultiIndex.from_arrays(names)).isin(some)
            part.tables[t.name] = t if use.all() or not all(places) else t.only(use)
            continue
        use = np.zeros(len(t.rows), bool)
        for things in product(*places):
            use |= (t.rows[things[0]] if len(things) == 1 else pd.MultiIndex.from_frame(t.rows[list(things)])).isin(some)
        part.tables[t.name] = t if t.name == number.table and use.all() or not all(places) else replace(t, rows=t.rows[use])
    return part


def in_and_out(data, level):
    """Is each change in this number the sum of other numbers? Returns the share explained and [(number, + or -)]."""
    data = a_slice(data, level)
    have = data.wide(level)
    grid, step = have.index, data.tables[level.table].step
    others = [n for n in data.grouped(data.families(level.table, level.things), step) if (n.table, n.column) != (level.table, level.column)]
    best = 0, [], None
    # Dates may mark the start or the end of a step. The first half may lack things that started before the files did.
    for skip, late, ahead in product((0, len(grid) // 2), (False, True), (False, True)):
        if skip and best[0] > .9:
            break
        change = have.diff().shift(-1 if ahead else 0)
        flows = [data.wide(n, grid, late).reindex(columns=have.columns).fillna(0).to_numpy() for n in others]
        use = change.notna().to_numpy() & (grid <= data.today)[:, None]
        use[-1] = use[:skip] = False
        if use.any(axis=1).sum() < 12:                              # too few steps to be sure of anything
            continue
        y, x = change.to_numpy()[use], np.stack([f[use] for f in flows], axis=1) if flows else np.zeros((use.sum(), 0))
        keep = [i for i in range(len(others)) if x[:, i].any()]
        cut = int(.7 * len(y))                                      # learn from the earlier part, and check on the rest
        fit = lambda k: explained(x[cut:, k] @ np.linalg.lstsq(x[:cut, k], y[:cut], rcond=None)[0], y[cut:]) if k else 0
        if not y[cut:].any():                                       # it never changes, so nothing can explain why it does
            continue
        score = fit(keep)
        while len(keep) > 1:                                        # drop whatever is not needed
            trials = [fit([i for i in keep if i != j]) for j in keep]
            if max(trials) < score - .01:
                break
            keep.pop(int(np.argmax(trials)))
            score = max(trials)
        if score > best[0] + 1e-6 and len(y) >= 10 * len(keep):       # with little to go on, enough numbers can explain anything
            sizes = np.linalg.lstsq(x[:, keep], y, rcond=None)[0]
            best = score, [(others[i], float(s)) for i, s in zip(keep, sizes)], (late, ahead)
    return best


def usual(y, window=4):
    """What a simple recent average would have said."""
    return y.rolling(window, min_periods=1).mean().shift()


def miss(forecast, real):
    both = (forecast.notna() & real.notna()).to_numpy()
    return np.abs(forecast - real).to_numpy()[both].sum() / max(np.abs(real.to_numpy()[both]).sum(), 1e-9)


def learn_mix(source, target, linked):
    """How much of each source thing goes into each target thing. Nothing can be negative."""
    mix = np.zeros((source.shape[1], target.shape[1]))
    for j in range(target.shape[1]):
        use = linked[:, j] & (source.sum() > 0)
        if use.any():
            mix[use, j] = nnls(source[:, use], target[:, j], maxiter=10000)[0]
    return mix


def goes_into(data, link):
    """For one file of links: which amounts on one side are made up of which amounts on the other?"""
    t = data.tables[link]
    found = []
    for a, b in ((a, b) for a in t.columns("thing") for b in t.columns("thing") if a != b):
        fa, fb = data.families(link, [a]), data.families(link, [b])
        for target in [n for n in data.numbers("amount", "level") if data.families(n.table, n.things) == fb]:
            y = data.wide(target)
            y = y[y.notna().any(axis=1)].fillna(0)
            for source in data.grouped(fa, data.tables[target.table].step):
                x = data.wide(source, y.index).fillna(0)
                pairs = set(zip(t.rows[a], t.rows[b]))
                linked = np.array([[(i, j) in pairs for j in y.columns.get_level_values(-1)] for i in x.columns.get_level_values(-1)])
                cut = int(.7 * len(y))
                mix = learn_mix(x.to_numpy()[:cut], y.to_numpy()[:cut], linked)
                wrong = miss(pd.DataFrame(x.to_numpy()[cut:] @ mix, y.index[cut:], y.columns), y[cut:])
                if wrong < .6 * miss(usual(y)[cut:], y[cut:]):
                    found.append((wrong, source, target, (link, a, b)))
    return min(found, key=lambda f: f[0]) if found else None


def plan_for(data, plan):
    """What really happened that this plan was about, or None."""
    p = data.wide(plan)
    p = p[p.index <= data.today]
    if len(p) < 5:                                                  # it only says what is still to come
        return None
    families, step = data.families(plan.table, plan.things), data.tables[plan.table].step
    found = []
    for real in data.grouped(families, step):
        r = data.wide(real, p.index).reindex(columns=p.columns)
        r = r[r.notna().any(axis=1)].fillna(0)
        if len(r) < 5:
            continue
        q, half = p.reindex(r.index), len(r) // 2
        ratio = r[:half].sum() / q[:half].sum().replace(0, np.nan)
        wrong = miss(q[half:] * ratio, r[half:])
        if .3 < r.sum().sum() / max(q.sum().sum(), 1e-9) < 3 and wrong < .8 * miss(usual(r)[half:], r[half:]):
            found.append((wrong, real))
    return min(found, key=lambda f: f[0]) if found else None


def given_forecast(data, real):
    """Is there already a forecast of this number, in the same file? It has about the same size, is smoother, and does about as well as a recent average."""
    y = data.wide(real).dropna(how="all")
    y = y[y.index <= data.today]
    if len(y) < 12:
        return None
    rough = lambda z: z.diff().abs().sum().sum() / max(z.sum().sum(), 1e-9)
    found = []
    for n in data.numbers("amount", "level", "ahead"):
        if n.table != real.table or n.column == real.column:
            continue
        x = data.wide(n).reindex(y.index)
        ratio = y.sum() / x.sum().replace(0, np.nan)
        if .4 < ratio.median() < 2.5 and rough(x) < .8 * rough(y):
            wrong = miss(x * ratio, y)
            if wrong < 1.1 * miss(usual(y), y):
                found.append((wrong, n))
    return min(found, key=lambda f: f[0])[1] if found else None


def unusual(x, step):
    """How far each value is from its own surroundings, once the shape of the week and the year is taken out."""
    if step < 2:
        x = x / x.groupby(x.index.dayofweek).transform("mean").replace(0, np.nan) * x.mean()
    x = x - yearly(x.index, x)
    return x - x.rolling(9, center=True, min_periods=5).mean()


def moves(data, driver, number, sure=True):
    """Are the two unusual at the same times? To be `sure`, they must line up far better on the right dates than they do on wrong ones.

    Returns how well they line up, and how much 1 more of the driver adds to the number, as a share of its average.
    """
    steps = [max(data.tables[n.table].step, 1) for n in (driver, number)]
    grid = data.grid(driver) if steps[0] >= steps[1] else data.grid(number)
    grid = grid[grid <= data.today - pd.Timedelta(days=max(steps) - 1)]
    if len(grid) < 20:
        return 0., 0.
    x, y = data.wide(driver, grid, average=True), data.wide(number, grid).fillna(0)
    y = y / y.mean().replace(0, np.nan)
    if not driver.things:
        y.columns = x.columns
    x, y = unusual(x, max(steps)), unusual(y.reindex(columns=x.columns), max(steps))

    x, y = (np.ascontiguousarray(z, float) for z in (x, y))
    sides = {id(z): (np.nan_to_num(z), (~np.isnan(z)).astype(float), np.nan_to_num(z) ** 2) for z in (x, y)}      # for sums over what is known on both sides

    def link(late, y=y):
        a, on_a, square_a = (z[late:] if late > 0 else z[:len(z) + late] for z in sides[id(x)])
        b, on_b, square_b = (z[:len(z) - late] if late > 0 else z[-late:] for z in sides[id(y)])
        total = lambda p, q: np.dot(p.ravel(), q.ravel())
        many = total(on_a, on_b)
        if many <= 5:
            return 0.
        mean_a, mean_b = total(a, on_b) / many, total(on_a, b) / many
        spread = np.sqrt(max(total(square_a, on_b) / many - mean_a ** 2, 0) * max(total(on_a, square_b) / many - mean_b ** 2, 0))
        return (total(a, b) / many - mean_a * mean_b) / spread if spread > 1e-12 else 0.

    strength = link(0)
    if sure:
        most = min(60, len(grid) // 2, round(300 / max(steps)))                 # less than a year, as some things come back every year
        # What happens every month lines up again a month later. That much is to be expected, and only the rest is luck.
        wrong_dates = [link(k) - strength * link(k, x) for late in range(5, most + 1) for k in (late, -late)]
        if len(wrong_dates) < 10 or abs(strength) < LUCK * np.std(wrong_dates):
            return 0., 0.
    use = ~np.isnan(x) & ~np.isnan(y)
    return strength, (x[use] * y[use]).sum() / max((x[use] ** 2).sum(), 1e-9)


def moved_by_it(data, driver):
    """Everything that this outside influence moves. Such a thing either concerns everything or is known in advance."""
    found, ahead = [], data.tables[driver.table].kind[driver.column] == "ahead"
    for number in data.grouped(data.families(driver.table, driver.things), 99) if ahead or not driver.things else []:
        if (number.table, number.column) != (driver.table, driver.column) and (number.things or data.tables[number.table].columns("thing")):
            strength, slope = moves(data, driver, number)
            if strength:
                found.append((number, strength, slope))
    return found


LOOKS = {"in and out": in_and_out, "goes into": goes_into, "plan for": plan_for, "moves": moved_by_it}


def looks(data):
    """Everything that is worth a look, as (what to look for, where). None of them needs the answer of another one."""
    return [("in and out", level) for level in data.numbers("amount", "level")] + [("goes into", t.name) for t in data.tables.values() if t.shape == "links"] \
        + [("plan for", plan) for plan in data.numbers("ahead")] + [("moves", driver) for driver in data.numbers("amount", "level", "ahead")]


def connect(data, answers=None):
    """Everything that can be found, in the order that makes the next step easier. `answers` holds what each look found, if that is known already.

    `ask` holds the files of links that the numbers do not explain, so that a person can say what they are for.
    """
    found, answers = dict(balance={}, mix={}, plan={}, driver={}, ask=[]), answers or {(what, where): LOOKS[what](data, where) for what, where in looks(data)}
    of = lambda kind: [(where, answer) for (what, where), answer in answers.items() if what == kind and answer]
    for level, (share, flows, how) in of("in and out"):
        if share > .9:
            found["balance"][level] = flows, how
            data.tables[level.table].kind[level.column] = "level"       # now it is certain
            data.tables[level.table].unsure.discard(level.column)
            for n, _ in flows:
                if data.tables[n.table].shape == "series":
                    data.tables[n.table].kind[n.column] = "amount"
                    data.tables[n.table].unsure.discard(n.column)
    for link, best in of("goes into"):
        found["mix"][best[2]] = best[1], best[3]
    found["ask"] = [where for (what, where), answer in answers.items() if what == "goes into" and not answer]
    for plan, best in of("plan for"):
        found["plan"][best[1]] = plan
    plans = set(found["plan"].values())
    for driver, moved in of("moves"):
        for number, strength, slope in moved if driver not in plans else []:            # a plan is not an outside influence
            found["driver"].setdefault(number, []).append((strength, slope, driver))
    return found
