"""When does something have to come, and how much? Puts the rule of a planning system together from the usual blocks, and keeps the simplest that writes the same plan again."""
from dataclasses import replace

import numpy as np
import pandas as pd

from .balance import SURE, better, last_digit
from .lines import Cells, best_point, in_unit, lines
from .plans import Rule, place_of

LEARN = .6                                      # share of the plan to learn from. The rest is for checking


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
    alone = s_rows.shape[1] == 1
    if alone:                                                           # a part that always comes in the same amount: is that a size, or the smallest order? As with the other parts
        same = (np.where(arrive > 0, arrive, np.nan) == size[:, None]).sum(axis=1) == (arrive > 0).sum(axis=1)
        if (size[~same] == 0).mean() > .5 and "size" not in source:
            size = np.zeros(len(size))
    smallest = pd.Series(smallest).groupby(r).first().reindex(range(len(rows))).fillna(0).to_numpy()
    own = own_smallest(r, sent, smallest, size, alone)
    options = [np.zeros(len(rows)), *listed_smallest({n: x for n, x in numbers.items() if n != source.get("size")}, r, sent, size), *([own] if own.any() else [])]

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


def listed_smallest(numbers, r, sent, size):
    """The columns of a list that could say how much an order is at least, for each row. `sent` is what was sent to the rows `r`."""
    for known in numbers.values():
        least = np.where(size > 0, np.ceil(np.nan_to_num(known) / np.maximum(size, 1e-9) - 1e-6) * size, np.nan_to_num(known))
        real = (sent > 0) & (least[r] > np.maximum(size[r], 0) + 1e-6)
        if real.any() and (sent[real] >= least[r][real] - .1).all() and np.mean(sent[real] <= least[r][real] + .1) > .15:
            yield least


def own_smallest(r, sent, smallest, size, alone):
    """The smallest that was ever sent to each row, if that came back so often that it has to be a rule, and otherwise 0."""
    there, often = sent > 0, np.bincount(r, np.abs(sent - smallest[r]) < 1e-6, len(size))
    if alone:
        return np.where((often >= 2) & (smallest >= 2 * np.maximum(size, 1)), smallest, 0)
    rule = there.any() and often.sum() > .3 * there.sum() and np.median(smallest[r[there]] / np.maximum(size[r[there]], 1)) >= 2
    return smallest if rule else np.zeros(len(size))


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
