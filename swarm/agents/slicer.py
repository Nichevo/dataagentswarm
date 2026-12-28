"""Slicer: cuts every forecast in every way that the files know of, and picks the cut that tells the most.

Reads   numbers, chosen, marks, directions, and the forecasts of the methods that got the job
Writes  slices: for each group, the last weeks, the next weeks, the same weeks a year ago, how far off the forecast was, and a range that should hold 8 times out of 10
Cares   about the place where a change really is

If only the snacks in the north change, then all snacks together change a bit too, and so does the whole north. But inside those two not everything changes alike, so they tell less.
A group on such a crossing has to be clearly better than one name, and what is found has to be true for both halves of the things in it.
"""
from itertools import combinations

import numpy as np
import pandas as pd

from ..tools.dates import MONTH
from ..tools.nests import nests
from ..tools.wanted import went_short

GROUPS = 200                                    # of one kind. With more, only the largest
THINGS = 5000                                   # single things, the largest first
ALONE = .6                                      # a group explains a change if at least this much of it comes from that group alone
CLEARER = 1.3                                   # and a crossing has to be this many times clearer than one name
PAIRS = 20                                      # things on each crossing, so that it is no coincidence
OFF = ["miss", "one_by_one", "lean", "below", "above", "low", "high"]
HOLDS, ENOUGH = .8, 9                            # how often a range should hold, and how many misses that takes: with fewer it is made wider
NEW = 1.15                                      # on new days a method is a bit further off than on the days that it was picked on


def work(run):
    def one(number):
        ahead = run.forecast(number)
        return slices(run, run.number(number), ahead) if ahead is not None and len(ahead) else None
    for k, rows in enumerate(run.share("numbers", run.read("numbers").number, one), 1):
        if rows is not None:
            run.write("slices", rows, f"{k:03d}")


def slices(run, n, ahead):
    y, level = run.history(n).reindex(columns=ahead.columns).fillna(0), run.is_level(n)
    add = lambda x: x.mean() if level else x.sum()
    focus = run.read("directions").query("do == 'focus on'").pipe(lambda d: d[d.number == str(n)])
    then = ahead.index - pd.Timedelta(days=364)
    was = y[(y.index >= then[0] - pd.Timedelta(days=run.step(n) / 2)) & (y.index <= then[-1] + pd.Timedelta(days=run.step(n) / 2))]
    table = pd.DataFrame(dict(last=add(y.tail(len(ahead))), next=add(ahead), year_ago=add(was) if len(was) >= .9 * len(ahead) else np.nan), ahead.columns)
    names = pd.Index([", ".join(map(str, c)) if isinstance(c, tuple) else str(c) for c in ahead.columns])
    ways, misses = run.groups(n, ahead.columns), missed(run, n)
    top, out = tells_most(table["last"].to_numpy(), table.next.to_numpy(), pd.DataFrame(ways, ahead.columns)) if ways and not level else None, []
    groups = {"": np.full(len(names), "everything")} | ways
    if top and top[0] not in groups:
        groups[top[0]] = top[2]
    for way, some in focus[~focus.by.isin([*groups, "|".join(n.things)])].groupby("by"):                 # two names at once, because a person asked for them
        groups[way] = np.select([run.belongs(n, way, g, ahead.columns) for g in some.group], list(some.group), "")
    if len(names) > 1:
        groups["|".join(n.things)] = names.to_numpy(object)
    for way, group in groups.items():
        single = way == "|".join(n.things) and way != ""
        total = table.groupby(group).sum(min_count=1).drop(index="", errors="ignore")
        total["share"] = total["last"] / max(table["last"].sum(), 1e-9)
        total = total.sort_values("last", ascending=False).head(THINGS if single else GROUPS)
        off = pd.DataFrame(misses(group), columns=["group", *OFF]).set_index("group") if misses else pd.DataFrame(columns=OFF)
        total = total.join(off)
        total["low"], total["high"] = total.next - total.low * total.next.abs(), total.next + total.high * total.next.abs()
        if not y.to_numpy().min(initial=0) < 0:
            total["low"] = total.low.clip(lower=0)
        total["tells"] = ["yes" if top and (way, g) == (top[0], top[1]) else "" for g in total.index]
        out.append(total.rename_axis("group").reset_index().assign(by=way, number=str(n)))
    return pd.concat(out, ignore_index=True)


def missed(run, n):
    """A function that says how far off the chosen method was on the earlier days, for each group: as a total, one by one, on which side, and how far below and above a range has to reach.

    A group is added up first, on each of those days. So what goes wrong everywhere at the same time makes its range wider, and what cancels out does not."""
    m, chosen = run.read("marks"), run.read("chosen")
    method = chosen.method[chosen.number == str(n)].iloc[0]
    days, real, step, parts = m.day[(m.number == str(n)) & (m.method == method) & (m.quick == "no") & m.miss.notna()], run.history(n), run.step(n), []
    short = went_short(run, n, real)
    for day in days:
        said = run.at(day).tried(str(n), method)
        if said is not None:
            came = real.reindex(index=said.index, columns=run.wide(n).columns).fillna(0)
            said = said.reindex(columns=came.columns).fillna(0)
            if short is not None:                               # more was wanted than what came out of an empty shelf, so a forecast was not too high there
                out_of_it = short.reindex(index=came.index, columns=came.columns, fill_value=False)
                came = came.where(~out_of_it, np.fmax(came, said))
            parts.append([x.groupby(np.arange(len(x)) // max(round(size / step), 1)).sum().to_numpy() for size in (MONTH, 7) for x in (said, came)])
    if not parts:
        return None
    said, came, *weeks = (np.concatenate(x) for x in zip(*parts))

    def by(group):
        wide = run.wide(n).columns
        names, code = np.unique(pd.Series(group, run.forecast(str(n)).columns).reindex(wide).fillna("").to_numpy(str), return_inverse=True)
        into = lambda x: np.stack([np.bincount(code, row, len(names)) for row in x])
        s, c, one = into(said), into(came), np.bincount(code, np.abs(said - came).sum(axis=0), len(names))
        big = np.maximum(np.abs(c).sum(axis=0), 1e-9)
        return list(zip(names, np.minimum(np.abs(s - c).sum(axis=0) / big, 9), np.minimum(one / big, 9), np.clip((s - c).sum(axis=0) / big, -9, 9), *reach(*map(into, weeks), NEW), *reach(s, c)))
    return by


def reach(said, came, wider=1.):
    """How far below and above a forecast a range has to go, as a share of the forecast. It goes by where the misses were, so it can be longer on one side."""
    off, wider = (came - said) / np.maximum(np.abs(said).mean(axis=0), 1e-9), wider * max(ENOUGH / len(said), 1) ** .5
    low, high = (np.quantile(off, q, axis=0, method="weibull") for q in ((1 - HOLDS) / 2, (1 + HOLDS) / 2))
    return np.clip(-low * wider, 0, 9), np.clip(high * wider, 0, 9)


def crossed(labels):
    """Two names at once, for those that do not fit inside each other: snacks in the north."""
    up, out = nests(labels), {}
    for a, b in combinations(up, 2):
        if b not in up[a] and a not in up[b] and len(np.unique(labels[a])) * len(np.unique(labels[b])) <= GROUPS and pd.crosstab(labels[a], labels[b]).to_numpy().min() >= PAIRS:
            out[f"{a}|{b}"] = np.array([f"{x}, {y}" for x, y in zip(labels[a], labels[b])], object)
    return out


def tells_most(before, after, ways):
    """Which group explains the change from `before` to `after`? Both have one number for each thing. Returns the way to group, the group, and the group of each thing. None if no group stands out."""
    labels = {w: ways[w].fillna("").to_numpy(str) for w in ways if ways[w].nunique() <= GROUPS}
    total, rate = before.sum(), after.sum() / max(before.sum(), 1e-9)
    half = np.arange(len(before)) % 2 == 0

    def split(mine, on=slice(None)):
        """How clear it is that this group has a rate of its own, and how much of the change that explains."""
        b, a, m = before[on], after[on], mine[on]
        inside, rest = a[m].sum() / max(b[m].sum(), 1e-9), a[~m].sum() / max(b[~m].sum(), 1e-9)
        own, shared = (inside - rest) * b[m].sum(), (rest - 1) * b.sum()
        clear = 2 * sum(x * np.log(max(r, 1e-9) / max(rate, 1e-9)) for x, r in ((a[m].sum(), inside), (a[~m].sum(), rest)))
        return clear, abs(own) / max(abs(own) + abs(shared), 1e-9)

    def best(some):
        found = [(*split(group == g), name, g, group) for name, group in some.items() for g in np.unique(group) if before[group == g].sum() <= .6 * total]
        return max(found, key=lambda f: f[0], default=None)
    top, pair = best({w: labels[w] for w in nests(labels)}), best(crossed(labels))
    if pair and (top is None or pair[0] >= CLEARER * top[0]):
        top = pair
    if top is None or top[1] < ALONE:
        return None
    _, _, name, g, group = top
    if (group == g).sum() > 3 and min(split(group == g, half)[1], split(group == g, ~half)[1]) < ALONE / 2:
        return None
    return name, g, group
