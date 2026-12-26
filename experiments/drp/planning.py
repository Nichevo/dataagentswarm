"""Learns how a planning system works from the plan it writes, and then does the same sums with any forecast.

Nobody tells the brains how the system works, or what the columns mean. They know the usual building blocks of such
systems, try them on the numbers, and keep the simplest combination that writes the same plan again:

    what is left       one row of numbers is the stock: what was left before, plus what comes in, minus what goes out
    what goes out      the forecast, or the orders in hand where they are higher
    the line           the stock may not fall under it. A fixed number, so many weeks of coming demand, or the higher of the two
    how full           back up to the line, or further, up to a maximum
    the size           whole cases or pallets, a smallest shipment, or exactly what is needed
    the truck          how long it takes, how often it goes, and how many weeks can no longer change
    who feeds whom     what leaves for the stores is the demand of the warehouse

A number in a block may be the same everywhere, or differ by group, by place, by item, or by both. It may also be in
another file. Everything is learned from the first part of the plan, and checked on the rest.
"""
from dataclasses import dataclass, field, replace
from itertools import combinations, product

import numpy as np
import pandas as pd

SURE = .9                                               # share of the cells that a block must get exactly right
EVEN = .01                                              # a simpler block may get this much less right
LEARN = .6                                              # share of the plan to learn from. The rest is for checking
RARE = 1 / 3                                            # something arrives less often than this for each week without: count both kinds of weeks for half
UNITS = ("pieces", "ahead", "average")                  # a number of pieces, weeks of coming demand, or weeks of average demand


# The plan as tables of numbers

@dataclass
class Sheet:
    """A plan, as one table for each column. The rows are items and places, and the columns are weeks or months."""
    rows: pd.DataFrame                                  # which item and place each row is about
    dates: pd.DatetimeIndex
    x: dict                                             # column -> rows x dates


def sheet(t):
    when, things = t.columns("when")[0], t.columns("thing")
    numbers = [c for c in t.rows if c not in (when, *things) and t.kind[c] != "ignore"]
    wide = t.rows.set_index([*things, when])[numbers].unstack().sort_index()
    return Sheet(wide.index.to_frame(index=False), pd.DatetimeIndex(wide[numbers[0]].columns), {c: wide[c].fillna(0).to_numpy(float) for c in numbers})


def spread(t, label):
    """The same table, with a column of its own for each kind of row."""
    when, value = t.columns("when")[0], next(c for c in t.rows if t.kind[c] not in ("when", "thing", "ignore"))
    others = [c for c in t.columns("thing") if c != label]
    rows = t.rows.set_index([*others, when, label])[value].unstack().reset_index()
    rows.columns = [str(c) for c in rows]
    return type(t)(t.name, rows, {when: "when"} | {c: "thing" for c in others} | {c: "ahead" for c in rows if c not in (when, *others)}, "series", t.step)


def last_digit(x):
    return next((u for u in (1, .1, .01) if np.abs(np.round(x / u) * u - x).max() < 1e-6), .001)


# What is left, what comes in and what goes out

@dataclass
class Balance:
    left: str
    comes_in: list
    goes_out: tuple                                     # one column, or two of which the higher one counts
    share: float
    late: tuple = ()                                    # a column that only comes in some weeks later, and how many weeks for each row


def later(x, weeks):
    """Each row moved back in time by its own number of weeks."""
    at = np.arange(x.shape[1]) - np.reshape(weeks, (-1, 1))
    return np.where(at >= 0, np.take_along_axis(x, np.maximum(at, 0), axis=1), 0)


def earlier(x, weeks):
    at = np.arange(x.shape[1]) + np.reshape(weeks, (-1, 1))
    return np.where(at < x.shape[1], np.take_along_axis(x, np.minimum(at, x.shape[1] - 1), axis=1), 0)


def better(new, old, wrong=.003):
    """A longer explanation is only taken if it gets at least half of what was still wrong right. Shares of cells."""
    return new - old > max((1 - old) / 2, wrong)


def find_balance(s, last=(), most=20000):
    """Which column is the stock that is left? It must be right to the last digit, in nearly every cell.

    `last` holds numbers from other files, on the last day before the plan. If one of them is the stock, the first week can be checked too.
    """
    found = best = search_balance(s, None, most)
    fits = .5                                                           # any other number than the stock would hardly ever be right
    for x in last if found else ():
        if trial := search_balance(s, x, most):
            came = sum((s.x[c][:, 0] for c in trial.comes_in), 0) - np.max([s.x[c][:, 0] for c in trial.goes_out], axis=0)
            right = np.mean(np.abs(s.x[trial.left][:, 0] - came - x) <= .3)
            if right > fits:
                best, fits = trial, right
    return best


def search_balance(s, before, most):
    some = np.random.default_rng(0).permutation(len(s.rows))[:max(most // len(s.dates), 50)]
    x, unit = {c: v[some] for c, v in s.x.items()}, {c: last_digit(v) for c, v in s.x.items()}

    def options():
        """Every way to add up, shortest first, with what is still missing in each cell and how much of that is only rounding."""
        for many in range(1, min(len(x), 6)):
            for left in x:
                others = [c for c in x if c != left]
                change = np.diff(x[left], axis=1, prepend=np.nan if before is None else before[some, None])
                for out in [(c,) for c in others] + list(combinations(others, 2)):
                    taken = np.max([x[c] for c in out], axis=0)
                    for ins in combinations([c for c in others if c not in out], many - len(out)) if many >= len(out) else ():
                        off = change + taken - sum((x[c] for c in ins), np.zeros(change.shape))
                        use = ~np.isnan(off) & ((change != 0) | (taken != 0))
                        yield left, ins, out, off, use, sum(unit[c] for c in (left, left, *out, *ins)) / 2 + 1e-6

    best = Balance("", [], (), 0)
    for left, ins, out, off, use, slack in options():
        share = np.mean(np.abs(off[use]) <= slack) if use.any() else 0
        if better(share, best.share):
            best = Balance(left, list(ins), out, share)
    if best.share < SURE:                                               # is what is missing something that left some weeks before?
        for left, ins, out, off, use, slack in list(options()):
            if np.mean(np.abs(off[use]) <= slack) > .3:
                for c in [c for c in x if c not in (left, *ins, *out)]:
                    share, weeks = arrives_later(s, some, off, use, x[c], slack + unit[c] / 2)
                    if better(share, best.share):
                        best = Balance(left, list(ins), out, share, (c, weeks))
    return best if best.share >= SURE else None


def arrives_later(s, some, off, use, x, slack):
    """Does this column explain what is still missing, if each place gets it a number of weeks later?"""
    place, lags, good = s.rows.iloc[some, place_of(s.rows)].to_numpy(), {}, np.zeros(off.shape, bool)
    for p in np.unique(place):
        mine = place == p
        trials = [np.abs(np.nan_to_num(off[mine]) - later(x[mine], np.full(mine.sum(), k))) <= slack for k in range(13)]
        lags[p] = int(np.argmax([t[use[mine]].mean() for t in trials]))
        good[mine] = trials[lags[p]]
    return good[use].mean(), s.rows.iloc[:, place_of(s.rows)].map(lags).to_numpy()


def place_of(rows):
    """Which column of names is the place? The one with fewer names, as there are more items than places."""
    return int(np.argmin([rows[c].nunique() for c in rows]))


# When it leaves, and for whom

def find_leaving(s, balance, arrive):
    """Which column says when it leaves? The one that is what arrives, moved forward by the same number of weeks for all of a place.

    Returns the column, the weeks for each row, and how many weeks at the start do not follow it because they can no longer change.
    """
    place, best = s.rows.iloc[:, place_of(s.rows)].to_numpy(), (0,)
    for c in [c for c in s.x if c not in (balance.left, *balance.comes_in, *balance.goes_out)]:
        weeks, good, use = np.zeros(len(place), int), [], []
        for p in np.unique(place):
            mine, trials = place == p, []
            for k in range(13):
                a, b = s.x[c][mine][:, :len(s.dates) - k], arrive[mine][:, k:]
                on = (a > 0) | (b > 0)
                trials.append((np.abs(a - b) <= .1 + 1e-6)[on].mean() if on.any() else 0)
            weeks[mine] = int(np.argmax(trials))
        same = np.abs(s.x[c] - earlier(arrive, weeks)) <= .1 + 1e-6
        there = (np.arange(len(s.dates)) + weeks[:, None] < len(s.dates)) & ((s.x[c] > 0) | (earlier(arrive, weeks) > 0))
        wrong = (~same & there).sum(axis=0) / np.maximum(there.sum(axis=0), 1) > .1
        fixed = int(np.argmin(wrong)) if wrong[0] else 0
        share = same[:, fixed:][there[:, fixed:]].mean()
        if share > max(best[0], SURE):
            best = share, c, weeks, fixed
    return best[1:] if len(best) > 1 else None


def find_feeding(s, out, ship):
    """The places whose demand is what leaves for all the others, for each item."""
    names, places = s.rows.columns, s.rows.iloc[:, place_of(s.rows)]
    item, found = s.rows[[c for c in names if c != places.name]].astype(str).agg(" ".join, axis=1), []
    for p in places.unique():
        mine, rest = (places == p).to_numpy(), pd.DataFrame(ship[(places != p).to_numpy()]).groupby(item[(places != p).to_numpy()].to_numpy()).sum()
        total = rest.reindex(item[mine].to_numpy()).to_numpy()
        use = (total > 0) | (out[mine] > 0)
        if use.any() and np.mean(np.abs(total - out[mine])[use] <= .5) >= SURE:
            found.append(p)
    return found


# The rule: when does something have to arrive, and how much?

def cover(value, demand, after):
    """How many weeks of the demand after a week does this last? `value` and `after` have one number for each row of `demand`."""
    longer = np.concatenate([demand, np.repeat(demand[:, -4:].mean(axis=1, keepdims=True), 24, axis=1)], axis=1)
    total = np.concatenate([np.zeros((len(demand), 1)), longer.cumsum(axis=1)], axis=1)
    rows = np.arange(len(demand))
    goal = np.maximum(value, 0) + total[rows, after + 1]
    at = np.minimum((total <= goal[:, None] + 1e-9).sum(axis=1) - 1, total.shape[1] - 2)
    return np.where(value < 0, -1e-3, at + np.clip((goal - total[rows, at]) / np.maximum(total[rows, at + 1] - total[rows, at], 1e-9), 0, 1) - after - 1)


def weeks_ahead(demand, keep):
    """The demand of the next `keep` weeks, after each week."""
    longer = np.concatenate([demand, np.repeat(demand[:, -4:].mean(axis=1, keepdims=True), 24, axis=1)], axis=1)
    total = np.concatenate([np.zeros((len(demand), 1)), longer.cumsum(axis=1)], axis=1)
    now, rows = np.arange(demand.shape[1]) + 1, np.arange(len(demand))[:, None]
    at = np.minimum(now + np.reshape(keep, (-1, 1)), total.shape[1] - 1.001)
    low = np.floor(at).astype(int)
    return total[rows, low] + (at - low) * (total[rows, low + 1] - total[rows, low]) - total[:, now]


def roundest(low, high):
    """The roundest number above `low` and not above `high`. People like to set round numbers."""
    for step in (100, 50, 10, 5, 1, .5, .25, .1, .05):
        x = np.floor(high / step + 1e-9) * step
        if x > low + 1e-9:
            middle = np.round((low + high) / 2 / step) * step
            return middle if low < middle <= high else x
    return (low + high) / 2


def best_point(low, high):
    """The number that is above `low` and not above `high` for as many cells as possible, and the share of cells it is right for."""
    if not len(high):
        return np.nan
    some = np.random.default_rng(0).permutation(len(high))[:1500]
    low, high = low[some], high[some]
    at = np.unique(high[np.isfinite(high)])
    if not len(at):
        return np.nan
    count = ((low[:, None] < at) & (at <= high[:, None])).sum(axis=0)
    if not count.max():
        return np.nan
    best = at[np.flatnonzero(count == count.max())[-1]]
    inside = (low < best) & (best <= high)
    bottom = low[inside].max()
    return roundest(bottom if np.isfinite(bottom) else best - 1e-6, high[inside].min())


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
class Cells:
    """Every moment a truck could come: what would be left just before the next one without it, and what was sent."""
    row: np.ndarray
    week: np.ndarray                                    # the last week before the next truck
    without: np.ndarray
    sent: np.ndarray
    low: np.ndarray                                     # how full it was made: above this, and not above `high`
    high: np.ndarray
    learn: np.ndarray


def in_unit(unit, value, cells, demand):
    if unit == "pieces":
        return value
    if unit == "average":
        return value / np.maximum(demand[cells.row].mean(axis=1), 1e-9)
    return np.where(np.isfinite(value), cover(np.where(np.isfinite(value), value, 0), demand[cells.row], cells.week), value)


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


def find_trucks(s, rows, arrive):
    """The first week that something new can arrive at each place, and how often."""
    place = s.rows.iloc[rows, place_of(s.rows)].to_numpy()
    first, every = np.zeros(len(rows), int), np.ones(len(rows), int)
    for p in np.unique(place):
        mine = place == p
        weeks = np.flatnonzero((arrive[mine] > 0).any(axis=0))
        first[mine] = weeks[0] if len(weeks) else arrive.shape[1]
        every[mine] = max((k for k in (1, 2, 3, 4) if len(weeks) > 2 and ((weeks - weeks[0]) % k == 0).all()), default=1)
    return first, every


def find_size(item, arrive):
    """The largest number that all shipments of an item are a multiple of. 0 if they are not whole numbers, or anything goes."""
    size = {}
    for i in np.unique(item):
        sent = arrive[item == i]
        sent = sent[sent > 0]
        size[i] = int(np.gcd.reduce(np.round(sent).astype(int))) if len(sent) and np.abs(sent - np.round(sent)).max() < 1e-6 else 0
    return np.array([size[i] if size[i] > 1 else 0 for i in item], float)


def facts_about(s, tables, rows):
    """Every number and label that another file has for the items, the places, or both, as {name: value for each row}."""
    numbers, labels = {}, {}
    for t in tables:
        if t.shape not in ("facts", "links"):
            continue
        match = {}
        for c in t.columns("thing"):
            for mine in s.rows:
                if mine not in match.values() and len(set(s.rows[mine]) & set(t.rows[c])) >= .8 * min(s.rows[mine].nunique(), t.rows[c].nunique()):
                    match[c] = mine
                    break
        keys = list(match)
        if not keys or t.rows.duplicated(keys).any():
            continue
        found = s.rows.iloc[rows][[match[c] for c in keys]].set_axis(keys, axis=1).merge(t.rows, how="left", on=keys)
        for c in [c for c in t.rows if c not in keys]:
            if t.kind[c] == "thing":
                labels[f"{t.name}.{c}"] = found[c].astype(str).to_numpy()
            elif pd.api.types.is_numeric_dtype(found[c]):
                numbers[f"{t.name}.{c}"] = found[c].to_numpy(float)
    return numbers, labels


def recognised(value, numbers):
    """Is this the same as a column in another file, but for one fixed ratio? Returns its name and the ratio."""
    for name, known in numbers.items():
        with np.errstate(all="ignore"):
            ratio = known / value
        use = np.isfinite(ratio)
        if use.sum() >= .9 * max((value > 0).sum(), 1) and np.mean(np.abs(ratio[use] / np.median(ratio[use]) - 1) < .02) > SURE and np.median(ratio[use]) in (1, 7, 30, 28, 1 / 7):
            return name, float(np.median(ratio[use]))


def learn_rule(s, rows, demand, arrive, left, tables, trucks=None, sure=None):
    """Puts the rule together from blocks: the simplest that explains when something arrives, and how much.

    The blocks are chosen on weeks that they did not learn from. Then their numbers are learned once more, from the whole plan.
    `trucks` is given if the first week that something can arrive, how often, and in which week, are known already. `sure` says in which
    weeks what arrives, or that nothing does, comes from the rule alone, and not from anything else, such as a limit.
    """
    s_rows = s.rows.iloc[rows].reset_index(drop=True)
    place, item = s_rows.iloc[:, place_of(s.rows)].to_numpy(), s_rows.iloc[:, 1 - place_of(s.rows)].to_numpy() if s_rows.shape[1] > 1 else s_rows.iloc[:, 0].to_numpy()
    numbers, labels = facts_about(s, tables, rows)
    demand, arrive, left = (x[rows] for x in (demand, arrive, left))
    weeks = demand.shape[1]
    first, every, day = trucks or [(a := find_trucks(s, rows, arrive))[0], a[1], a[0]]
    size, source = find_size(item, arrive), {}
    for name, known in numbers.items():                                 # too few shipments can make a size look too large
        sent = np.where(arrive > 0, arrive / np.maximum(known[:, None], 1e-9), 0)
        if (known > 1).all() and np.mean(np.abs(sent - np.round(sent))[arrive > 0] < 1e-6) > .99 and np.mean(size == known) > .5:
            size, source["size"] = known, name

    r, w = np.nonzero((np.arange(weeks) >= first[:, None]) & ((np.arange(weeks) - day[:, None]) % every[:, None] == 0) & (np.arange(weeks) + every[:, None] <= weeks))
    last = w + every[r] - 1
    sent, after = arrive[r, w], left[r, last]
    smallest = pd.Series(np.where(sent > 0, sent, np.nan)).groupby(item[r]).transform("min").to_numpy()
    if sure is not None:
        keep = sure[rows][r, w]
        r, w, last, sent, after, smallest = (x[keep] for x in (r, w, last, sent, after, smallest))
    options, alone = [np.zeros(len(rows))], s_rows.shape[1] == 1
    if alone:                                                           # a part that always comes in the same amount: is that a size, or the smallest order? As with the other parts
        same = (np.where(arrive > 0, arrive, np.nan) == size[:, None]).sum(axis=1) == (arrive > 0).sum(axis=1)
        if (size[~same] == 0).mean() > .5 and "size" not in source:
            size = np.zeros(len(size))
    for name, known in numbers.items():                                 # a list may say what the smallest one is
        at_least = np.where(size > 0, np.ceil(np.nan_to_num(known) / np.maximum(size, 1e-9) - 1e-6) * size, np.nan_to_num(known))
        real = (sent > 0) & (at_least[r] > np.maximum(size[r], 0) + 1e-6)
        if real.any() and name != source.get("size") and (sent[real] >= at_least[r][real] - .1).all() and np.mean(sent[real] <= at_least[r][real] + .1) > .15:
            options.append(at_least)
    smallest = pd.Series(smallest).groupby(r).first().reindex(range(len(rows))).fillna(0).to_numpy()
    often = np.bincount(r, np.abs(sent - smallest[r]) < 1e-6, len(rows))
    large = smallest >= 2 * np.maximum(size, 1)
    own = np.where((often >= 2) & large, smallest, 0) if alone else smallest if (sent > 0).any() and often.sum() > .3 * (sent > 0).sum() and np.median(smallest[r[sent > 0]] / np.maximum(size[r[sent > 0]], 1)) >= 2 else np.zeros(len(rows))
    if own.any():
        options.append(own)

    slack = .15 if last_digit(arrive) < 1 else .05
    groups = {"everything": np.zeros(len(rows), int), **{f"each {n}": pd.factorize(v)[0] for n, v in labels.items()}, "each place": pd.factorize(place)[0],
              "each item": pd.factorize(item)[0], "each item and place": np.arange(len(rows))}
    groups = {n: g for n, g in groups.items() if n in ("everything", "each item and place") or 0 < g.max() < len(rows) - 1}
    best, kinds = None, lambda line, full: ([(x.unit, x.by, x.source) for x in line + full], line[0] is full[0])
    for least in options:
        gap = np.where(size[r] > 0, size[r], slack)
        low = np.where(sent <= 0, -np.inf, np.where((least[r] > 0) & (sent <= least[r] + 1e-6), after - sent, after - gap)) - (slack if (size == 0).all() else 1e-6)
        cells = Cells(r, last, after - sent, sent, low, after + slack, last < LEARN * weeks)
        for line, full, share in lines(cells, demand, numbers, groups):
            cost = sum(x.many for x in line + (full if full is not line else [])) + (0 if least is not own else (least > 0).sum() if alone else 1)
            if best is None or (better(share, best[0]) if cost >= best[1] else not better(best[0], share)):
                best = share, cost, Rule(line, full, size, least, first, every, day, dict(source)), cells
    share, _, rule, cells = best
    cells.learn[:] = True
    again, wanted = [], kinds(rule.line, rule.full)
    for line, full, right in lines(cells, demand, numbers, groups, everything=True):
        if kinds(line, full) == wanted:
            again.append((right, line, full))
        elif again:
            break
    if again:
        _, rule.line, rule.full = max(again, key=lambda x: x[0])
    put_right(rule, cells, demand)
    return rule, share, numbers


def put_right(rule, cells, demand):
    """A line of a list can say something else than the plan does, or nothing. For such a row, what the plan does is what counts."""
    if any(a is not b for a, b in zip(rule.line, rule.full)):
        return
    at = lambda xs: np.max([x.level(demand)[cells.row, cells.week] for x in xs], axis=0) if xs else np.full(len(cells.row), -np.inf)
    for k, x in enumerate(list(rule.line)):
        if not x.source:
            continue
        rest = at(rule.line[:k] + rule.line[k + 1:])
        here = (cells.sent > 0) & (cells.low > rest + .1)               # it was filled up higher than anything else asks for, so because of this number
        low, high, value = np.where(here, cells.low, -np.inf), cells.high, x.value.copy()
        fits = lambda v: (low < v + .15) & (v <= high + .15)
        share = pd.Series(fits(at([x]))).groupby(cells.row).mean().reindex(range(len(value)), fill_value=1).to_numpy()
        low, high = in_unit(x.unit, low, cells, demand), in_unit(x.unit, high, cells, demand)
        for row in np.flatnonzero(np.isnan(value) | (share < .5)):
            mine = cells.row == row
            point = best_point(low[mine], high[mine]) if (mine & here).any() else np.nan
            if point == point and ((low[mine] < point + .15) & (point <= high[mine] + .15)).mean() > SURE:
                rule.other.append((x.source, int(row), float(value[row]), float(point)))
                value[row] = point
        new = replace(x, value=value)
        same, rule.line = rule.full is rule.line, [new if y is x else y for y in rule.line]
        rule.full = rule.line if same else list(rule.line)


def lines(cells, demand, numbers, groups, everything=False):
    """Every line that could be behind the plan, and the share of later cells it is right for. Simplest first."""
    check, on = ~cells.learn | everything, cells.sent > 0
    reach = cells.week + 1 < demand.shape[1]                            # nothing can be said about the weeks after the plan ends
    unit = {u: tuple(in_unit(u, v, cells, demand) for v in (cells.low, cells.high, cells.without)) for u in UNITS}
    known = lambda u: check & reach & ((u != "ahead") | (cells.week + np.where(np.isfinite(unit["ahead"][1]), unit["ahead"][1], 0) + 1 < demand.shape[1]))

    def settings(low, high, use):
        """Everything it could be, in any unit and for any group. `low` and `high` are given in each unit."""
        for u in UNITS:
            for name, value in numbers.items():
                yield Setting(u, "", value, name)
            for by, g in groups.items():
                value = np.full(len(demand), np.nan)
                pick = cells.learn & use & ((u != "ahead") | (cells.week + np.where(np.isfinite(high[u]), high[u], 0) + 1 < demand.shape[1]))
                if len(np.unique(g)) > .5 * max(pick.sum(), 1):
                    continue
                order = np.argsort(g[cells.row[pick]], kind="stable")
                row, a, b = g[cells.row[pick]][order], low[u][pick][order], high[u][pick][order]
                edges = np.flatnonzero(np.r_[True, row[1:] != row[:-1], True])
                points = {row[i]: best_point(a[i:j], b[i:j]) for i, j in zip(edges[:-1], edges[1:])}
                yield Setting(u, by, np.array([points.get(k, np.nan) for k in g], float))

    def right(line, full=None):
        """In which cells does this say the same as the plan: whether something comes, and how much?"""
        at = lambda xs: np.max([x.level(demand)[cells.row, cells.week] for x in xs], axis=0)
        now = at(line)
        want = now if full is None else at(full)
        return np.where(on, (cells.without < now + .3) & (cells.low < want + .15) & (want <= cells.high + .15), now <= cells.high + .15)

    def score(good, use):
        """The share of cells it is right for. If something only arrives now and then, those few cells count as much as all the others."""
        parts = [good[use & on], good[use & ~on]]
        rare = 0 < len(parts[0]) < RARE * len(parts[1])
        return np.mean([x.mean() for x in parts]) if rare else good[use].mean() if use.any() else np.nan

    lo, hi = ({u: unit[u][k] for u in UNITS} for k in (0, 1))
    nothing = {u: np.full(len(cells.row), -np.inf) for u in UNITS}
    found = []
    for x in settings(lo, hi, np.ones(len(on), bool)):                  # one line for both
        found.append(([x], [x], score(right([x]), known(x.unit))))
    top = max(f[2] for f in found)
    yield from found
    if top >= .985 and not everything:
        return
    # The higher of two. Each of them can be no higher than the stock ever gets down to.
    fixed = [x for x in (f[0][0] for f in found) if x.unit == "pieces" and (x.source or x.by == "each item and place")]
    for by, g in groups.items():
        if by == "each item and place":
            continue
        use = cells.learn & reach & (cells.week + hi["ahead"] + 1 < demand.shape[1])
        lowest = pd.Series(hi["ahead"][use]).groupby(g[cells.row[use]]).quantile(.002).reindex(range(g.max() + 1))
        ahead = Setting("ahead", by, np.array([roundest(v - .12, v + .02) if np.isfinite(v) else np.nan for v in lowest])[g])
        there = cells.week + np.ceil(np.nan_to_num(ahead.value))[cells.row] + 1 < demand.shape[1]
        left_over = cells.learn & on & there & (cells.low >= ahead.level(demand)[cells.row, cells.week] + .1)
        under = pd.Series(cells.high[cells.learn]).groupby(cells.row[cells.learn]).min().reindex(range(len(demand))).to_numpy()
        over = pd.Series(cells.low[left_over]).groupby(cells.row[left_over]).max().reindex(range(len(demand))).to_numpy()
        value = np.array([roundest(a, b) if np.isfinite(a) and a < b else np.nan if not np.isfinite(a) else b for a, b in zip(over, under)])
        for x in [*fixed, Setting("pieces", "each item and place", value)]:
            both = [x, ahead]
            yield both, both, score(right(both), known("ahead"))
    # A minimum and a maximum
    trigger = {u: (np.where(on, unit[u][2], -np.inf), np.where(on, np.inf, unit[u][1])) for u in UNITS}
    low, high = ({u: trigger[u][k] for u in UNITS} for k in (0, 1))
    starts = [(x, np.mean(right([x], None if x is None else [Setting("pieces", "", np.zeros(len(demand)))])[known(x.unit) & ~on]) + np.mean((cells.without < x.level(demand)[cells.row, cells.week] + .3)[known(x.unit) & on]))
              for x in settings(low, high, np.ones(len(on), bool))]
    fills = [(x, np.mean(((cells.low < (v := x.level(demand)[cells.row, cells.week]) + .15) & (v <= cells.high + .15))[known(x.unit) & on])) for x in settings(lo, hi, on)]
    starts, fills = ([o for o in options if o[1] == o[1]] for options in (starts, fills))
    if not starts or not fills:
        return
    simplest = lambda options: min((o for o in options if o[1] >= max(p[1] for p in options) - 2 * EVEN), key=lambda o: o[0].many)[0]
    line, full = simplest(starts), simplest(fills)
    yield [line], [full], score(right([line], [full]), known("ahead"))


# All together

@dataclass
class Learned:
    sheet: Sheet
    balance: Balance
    arrive: str
    ship: str
    weeks: np.ndarray                                   # how long the truck takes, for each row
    fixed: int
    feeding: list                                       # places that supply the others
    rules: dict                                         # kind of place -> rows, rule, share of cells it is right for
    step: float
    numbers: dict

    def demand(self, x=None):
        x = x or self.sheet.x
        return np.max([x[c] for c in self.balance.goes_out], axis=0)

    @property
    def expected(self):
        """The column with the forecast. If orders in hand count as well, it is the smoother of the two."""
        rows = self.rules["sells"][0]
        return min(self.balance.goes_out, key=lambda c: np.abs(np.diff(self.sheet.x[c][rows], axis=1)).sum() / max(self.sheet.x[c][rows].sum(), 1e-9))

    @property
    def due(self):
        given = [c for c in self.balance.comes_in if c != self.arrive]
        return sum((self.sheet.x[c] for c in given), np.zeros((len(self.sheet.rows), len(self.sheet.dates))))

    @property
    def stock(self):
        """What there was before the plan began."""
        x, arrive = self.sheet.x, self.arrivals()
        return x[self.balance.left][:, 0] - self.due[:, 0] - arrive[:, 0] + self.demand()[:, 0]

    def arrivals(self):
        x = self.sheet.x
        return later(x[self.ship], self.weeks) if self.balance.late else x[self.arrive]

    def closed(self, rows):
        """How many weeks can no longer change for these rows? The warehouse can have other rules than the stores."""
        plan, rule = (x[rows, :self.fixed] for x in (self.sheet.x[self.ship], earlier(self.arrivals(), self.weeks)))
        there = (plan > 0) | (rule > 0)
        return self.fixed if there.any() and (np.abs(plan - rule) > .1 + 1e-6)[there].mean() > .1 else 0

    def plan(self, demand=None, stock=None, due=None):
        """The same sums, with any demand for the places that sell. Returns what arrives, what is left and what leaves, for each row and week."""
        demand, stock, due = (self.demand() if demand is None else demand).copy(), self.stock if stock is None else stock, self.due if due is None else due
        arrive, left, leaves = np.zeros(demand.shape), np.zeros(demand.shape), np.zeros(demand.shape)
        names, item = self.sheet.rows, self.sheet.rows.iloc[:, 1 - place_of(self.sheet.rows)].to_numpy()
        for kind, (rows, rule, _) in self.rules.items():
            if kind == "feeds others":
                asked = pd.DataFrame(leaves).groupby(item).sum()
                demand[rows] = asked.reindex(item[rows]).to_numpy()
            arrive[rows], left[rows] = rule.run(demand[rows], stock[rows], due[rows])
            leaves[rows] = earlier(arrive[rows], self.weeks[rows])
            closed = self.closed(rows)
            leaves[rows, :closed] = self.sheet.x[self.ship][rows, :closed]
        return dict(demand=demand, arrive=arrive, left=left, ship=leaves)

    def until(self):
        """How many weeks of what arrives can be worked out for each row. The last ones depend on weeks after the plan ends."""
        last = np.full(len(self.sheet.rows), len(self.sheet.dates))
        for kind, (rows, rule, _) in self.rules.items():                # the places that sell come first
            if kind == "feeds others":
                last[rows] = np.delete(last - self.weeks, rows).min()
            ahead = np.max([np.where(x.unit == "ahead", np.nan_to_num(x.value), 0) for x in rule.line + rule.full], axis=0)
            last[rows] -= np.ceil(ahead).astype(int) + rule.every - 1
        return last

    def redone(self, start=0):
        """The share of numbers that the brains get exactly right, among those that can be known and are not zero. From a week on, if asked."""
        mine, out, until, week = self.plan(), {}, self.until(), np.arange(len(self.sheet.dates))
        for name, real, last in (("arrive", self.arrivals(), until), ("ship", self.sheet.x[self.ship], until - self.weeks), ("left", self.sheet.x[self.balance.left], until)):
            use = ((mine[name] > 0) | (real > 0)) & (week < last[:, None]) & (week >= start)
            out[name] = np.mean(np.abs(mine[name] - real)[use] <= .5)
        return out


def before(s, tables, plan):
    """The last numbers before the plan starts for each row, from every file about the same items and places."""
    found = []
    for t in tables:
        if t is plan or t.shape != "series" or len(t.columns("thing")) != s.rows.shape[1]:
            continue
        match = {mine: c for mine in s.rows for c in t.columns("thing") if len(set(s.rows[mine]) & set(t.rows[c])) >= .8 * min(s.rows[mine].nunique(), t.rows[c].nunique())}
        when = t.columns("when")[0]
        if len(match) == s.rows.shape[1]:
            last = t.rows[t.rows[when] == t.rows[when][t.rows[when] < s.dates[0]].max()].set_index([match[c] for c in s.rows])
            last = last[t.columns("level", "amount")].reindex(pd.MultiIndex.from_frame(s.rows) if s.rows.shape[1] > 1 else s.rows.iloc[:, 0])
            found += list(last.to_numpy(float).T)
    return found


def learn(tables):
    """Finds the plan among the files, and works out how the system that wrote it works. None if there is no plan."""
    for t in tables:
        if t.shape != "series" or not t.columns("thing"):
            continue
        looks = [t] if len(t.columns("ahead", "amount", "level")) >= 3 else [spread(t, c) for c in t.columns("thing") if 3 <= t.rows[c].nunique() <= 15 and len(t.columns("thing")) > 1]
        for u in looks:
            s = sheet(u)
            if len(s.rows.columns) > 2 or not (balance := find_balance(s, before(s, tables, t))):
                continue
            to_end = lambda c: (s.x[c][:, -len(s.dates) // 3:] > 0).mean()
            if balance.late:
                arrive, ship, weeks, fixed = balance.late[0], balance.late[0], balance.late[1], 0
                arrives = later(s.x[ship], weeks)
            else:
                arrive = max(balance.comes_in, key=to_end)
                arrives = s.x[arrive]
                ship, weeks, fixed = find_leaving(s, balance, arrives)
            out = np.max([s.x[c] for c in balance.goes_out], axis=0)
            feeding = find_feeding(s, out, s.x[ship])
            learned = Learned(s, balance, arrive, ship, weeks, fixed, feeding, {}, t.step, {})
            feeds = s.rows.iloc[:, place_of(s.rows)].isin(feeding).to_numpy()
            others = [o for o in tables if o is not t]
            for kind, rows in (("sells", np.flatnonzero(~feeds)), ("feeds others", np.flatnonzero(feeds))):
                if len(rows):
                    rule, share, numbers = learn_rule(s, rows, out, arrives, s.x[balance.left], others)
                    learned.rules[kind] = rows, rule, share
                    if found := recognised(weeks[rows].astype(float), numbers):
                        rule.source["weeks"] = found
            return learned
