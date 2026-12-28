"""When does something have to come, and how much? Puts the rule of a planning system together from the usual blocks, and keeps the simplest that writes the same plan again."""
from dataclasses import dataclass, replace
from math import floor

import numpy as np
import pandas as pd

from .balance import SURE, better, last_digit
from .plans import Rule, Setting, place_of

EVEN = .01                                      # a simpler rule may get this much less right
LEARN = .6                                      # share of the plan to learn from. The rest is for checking
RARE = 1 / 3                                    # something comes less often than this for each week without: count both kinds of weeks for half
MANY = 1500                                     # cells to look at for one number
UNITS = ("pieces", "ahead", "average")          # a number of pieces, weeks of coming demand, or weeks of average demand


def cover(value, demand, after):
    """How many weeks of the demand after a week does this last? `value` and `after` have one number for each row of `demand`."""
    longer = np.concatenate([demand, np.repeat(demand[:, -4:].mean(axis=1, keepdims=True), 24, axis=1)], axis=1)
    total = np.concatenate([np.zeros((len(demand), 1)), longer.cumsum(axis=1)], axis=1)
    rows = np.arange(len(demand))
    goal = np.maximum(value, 0) + total[rows, after + 1]
    at = np.minimum((total <= goal[:, None] + 1e-9).sum(axis=1) - 1, total.shape[1] - 2)
    return np.where(value < 0, -1e-3, at + np.clip((goal - total[rows, at]) / np.maximum(total[rows, at + 1] - total[rows, at], 1e-9), 0, 1) - after - 1)


def roundest(low, high):
    """The roundest number above `low` and not above `high`. People like to set round numbers."""
    low, high = float(low), float(high)
    for step in (100, 50, 10, 5, 1, .5, .25, .1, .05):
        x = floor(high / step + 1e-9) * step
        if x > low + 1e-9:
            middle = round((low + high) / 2 / step) * step
            return middle if low < middle <= high else x
    return (low + high) / 2


def best_point(low, high):
    """The number that is above `low` and not above `high` for as many cells as possible, and the share of cells it is right for."""
    if not len(high):
        return np.nan
    if len(high) > MANY:
        some = np.random.default_rng(0).permutation(len(high))[:MANY]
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
