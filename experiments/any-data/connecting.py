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

from reading import same_things, yearly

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
                values = set(t.rows[c].dropna())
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
        days = t.rows.set_index(t.columns("when")[0])[named.column].dropna().sort_index()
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
        return pd.DatetimeIndex(np.sort(self.tables[number.table].rows[number.when].dropna().unique()))

    def wide(self, number, grid=None, late=False, average=False):
        """Dates x things, added up or averaged. On another grid, each date belongs to the step it falls in, or with `late`, to the next one."""
        made, asked = self.__dict__.setdefault("made", {}), (number, average)
        if grid is None and asked in made:                      # already worked out once
            return made[asked].copy()
        t = self.tables[number.table]
        rows = t.rows[t.rows[number.when].notna()]
        value = rows[number.column] if number.column else pd.Series(1., rows.index)
        when = rows[number.when]
        if grid is not None:
            at = grid.searchsorted(when, "left") if late else grid.searchsorted(when, "right") - 1
            inside = (at >= 0) & (at < len(grid)) & (when < grid[-1] + (grid[-1] - grid[-2]) if not late else True)
            rows, value, when = rows[inside], value[inside], pd.Series(grid[at[inside]], rows.index[inside])
        keys = [rows[c].to_numpy() for c in number.things]
        table = value.groupby([when.to_numpy(), *keys])
        table = table.mean() if average else table.sum(min_count=1)
        table = table.unstack(list(range(1, len(keys) + 1))) if keys else table.to_frame("all")
        if grid is None:
            made[asked] = table.copy()
        return table if grid is None else table.reindex(grid)


def name_of(column):
    """The name of each column of a table of dates x things, such as "S1, 1001"."""
    return ", ".join(map(str, column)) if isinstance(column, tuple) else str(column)


def explained(x, y):
    return 1 - ((y - x) ** 2).sum() / max((y ** 2).sum(), 1e-9)


def a_slice(data, number, most=SLICE):
    """The same data, with only some of the things that this number is about, spread evenly. That is enough to see how numbers hang together, and much quicker."""
    have = data.wide(number).columns
    if len(have) <= most:
        return data
    some = have[np.linspace(0, len(have) - 1, most).round().astype(int)]
    part, families = object.__new__(Data), data.families(number.table, number.things)
    part.today, part.family, part.tables = data.today, data.family, {}
    for t in data.tables.values():
        places = [[c for c in t.columns("thing") if data.family[t.name, c][0] == f] for f in families]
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

    x, y = x.to_numpy(), y.to_numpy()

    def link(late, y=y):
        a, b = (x[late:], y[:len(y) - late]) if late > 0 else (x[:len(x) + late], y[-late:])
        use = ~np.isnan(a) & ~np.isnan(b)
        a, b = a[use], b[use]
        spread = a.std() * b.std() if len(a) > 5 else 0
        return ((a * b).mean() - a.mean() * b.mean()) / spread if spread else 0.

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
