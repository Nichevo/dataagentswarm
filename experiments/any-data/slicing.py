"""Finds every way to cut the data into groups, and picks the cut that tells the most.

Files often know more than one way to put the same things together. An item has a family and a class. A store has a region and
a size. Some ways fit inside each other, such as stores in regions. Others cross, such as families and regions. The Slicer
finds out which is which from the files alone, so the other brains know which groups they can look at, and a person can filter
by them.

When a number moved, the cut that tells the most is the one where everything in one group moved alike and the rest did not. If
only the snacks in the north moved, then all snacks together moved a bit too, and so did the whole north. But inside those two
not everything moved alike, so they tell less. A group that lies on such a crossing has to be clearly better than one name. And
what is found has to be true for both halves of the things in it.
"""
from dataclasses import dataclass
from itertools import combinations

import numpy as np
import pandas as pd

FITS = .99                                              # a few mistakes in a list do not break it
ALONE = .6                                              # a group explains a change if at least this much of it comes from that group alone
CLEARER = 1.3                                           # and a crossing has to be this many times clearer than one name


def inside(a, b):
    """The share of the rows for which every group of `a` lies in one group of `b`."""
    return pd.crosstab(a, b).max(axis=1).sum() / len(a)


def nests(labels):
    """For each way to cut the data, the coarser ways that it fits in. Two ways that are the same thing in other words only count once."""
    count = {n: len(np.unique(g)) for n, g in labels.items()}
    use = [n for n in labels if 1 < count[n]]
    twice = {b for a, b in combinations(use, 2) if count[a] == count[b] and inside(labels[a], labels[b]) == inside(labels[b], labels[a]) == 1}
    use = [n for n in use if n not in twice]
    return {a: [b for b in use if count[b] < count[a] and count[b] <= .7 * count[a] and inside(labels[a], labels[b]) >= FITS] for a in use}


def paths(labels):
    """From coarse to fine: region, then store. One path for each way to get there."""
    up = nests(labels)
    direct = {a: [b for b in bs if not any(b in up[c] for c in bs if c != b)] for a, bs in up.items()}       # region is not a direct step above store if there is a district between them
    finest = [a for a in up if not any(a in bs for bs in up.values())]

    def climb(a):
        return [[a]] if not direct[a] else [p + [a] for b in direct[a] for p in climb(b)]
    return [p for a in finest for p in climb(a)]


def crossed(labels, item, least=3, rows=20):
    """Two names at once, for those that do not fit inside each other: snacks in the north. Only if every group has enough in it to be sure of anything."""
    up, out = nests(labels), {}
    for a, b in combinations(up, 2):
        if b in up[a] or a in up[b] or pd.crosstab(labels[a], labels[b]).to_numpy().min() < rows:
            continue
        group = np.array([f"{x} in {y}" for x, y in zip(labels[a], labels[b])], object)
        if pd.Series(item).groupby(group).nunique().min() >= least:
            out[f"{a} and {b}"] = group
    return out


@dataclass
class Slice:
    """A group that explains why a number moved."""
    label: str                                          # "everything" if no group stands out
    who: str
    explains: float                                     # how much of the change is gone if it is taken out
    share: float                                        # how large it was before
    before: float
    after: float
    rest: float                                         # the change of all others, as a share
    rows: np.ndarray

    @property
    def change(self):
        return self.after / max(self.before, 1e-9) - 1


def tells_most(before, after, labels, item, crossings=True):
    """Which group explains the change from `before` to `after`? Both have one number for each row."""
    before, after = np.asarray(before, float), np.asarray(after, float)
    total, rate = before.sum(), after.sum() / max(before.sum(), 1e-9)
    half = np.isin(item, np.unique(item)[::2])

    def split(mine, on=slice(None)):
        """How clear it is that this group has a rate of its own, how much of the change that explains, and the change of all others."""
        b, a, m = before[on], after[on], mine[on]
        inside, rest = a[m].sum() / max(b[m].sum(), 1e-9), a[~m].sum() / max(b[~m].sum(), 1e-9)
        own, shared = (inside - rest) * b[m].sum(), (rest - 1) * b.sum()
        clear = 2 * sum(x * np.log(max(r, 1e-9) / max(rate, 1e-9)) for x, r in ((a[m].sum(), inside), (a[~m].sum(), rest)))
        return clear, abs(own) / max(abs(own) + abs(shared), 1e-9), rest - 1

    def best(some):
        found = []
        for name, group in some.items():
            for g in np.unique(group):
                mine = group == g
                if before[mine].sum() <= .6 * total and len(np.unique(item[~mine])) > 2:
                    found.append((*split(mine), name, g, mine))
        return max(found, key=lambda f: f[0], default=None)

    top = best({n: labels[n] for n in nests(labels)})
    if crossings and (pair := best(crossed(labels, item))) and (top is None or pair[0] >= CLEARER * top[0]):
        top = pair
    if top is None or top[1] < ALONE or (len(np.unique(item[top[5]])) > 3 and min(split(top[5], half)[1], split(top[5], ~half)[1]) < ALONE / 2):
        return Slice("everything", "everything", 1., 1., float(total), float(after.sum()), float(rate - 1), np.arange(len(before)))
    _, e, rest, name, g, mine = top
    return Slice(name, g, float(e), float(before[mine].sum() / max(total, 1e-9)), float(before[mine].sum()), float(after[mine].sum()), float(rest), np.flatnonzero(mine))


def same_or_mix(top0, bottom0, top1, bottom1, group):
    """A share or an average can move while nothing changed in any group, only because one group became larger. How much of the change is that?

    Returns the change that is there within the groups, and the change that comes from the mix. Together they are the whole change.
    """
    t = pd.DataFrame(dict(a=top0, b=bottom0, c=top1, d=bottom1)).groupby(np.asarray(group)).sum()
    q0, q1, w0, w1 = t.a / t.b.clip(lower=1e-9), t.c / t.d.clip(lower=1e-9), t.b / t.b.sum(), t.d / t.d.sum()
    middle = ((w0 + w1) / 2 * (q0 + q1) / 2).sum()
    return float(((w0 + w1) / 2 * (q1 - q0)).sum()), float(((w1 - w0) * ((q0 + q1) / 2 - middle)).sum())


def differs_most(top, bottom, labels, most=15):
    """The cut whose groups differ most from each other in one number divided by another. That is the first one to look at."""
    size, value = np.asarray(bottom, float), np.asarray(top, float) / np.maximum(bottom, 1e-9)
    around = lambda g: (size * (value - pd.Series(size * value).groupby(g).transform("sum") / pd.Series(size).groupby(g).transform("sum").clip(lower=1e-9)) ** 2).sum()
    left = {n: around(g) / max(len(size) - len(np.unique(g)), 1) for n, g in labels.items() if len(np.unique(g)) <= most}
    return min(left, key=left.get, default=next(iter(labels)))


def cube(labels, dates, numbers, item, week="week", span=4, year=52, most=1500, first=None):
    """The numbers for the page, with every way to cut them. If there are too many rows, the finest names are added up first. `first` is the cut to begin with."""
    use = dict(nests(labels))
    names, order = {n: labels[n] for n in use}, sorted(use, key=lambda n: (len(np.unique(labels[n])), n))
    while len(item) > most and len(order) > 1:                                              # too much for one page
        order = order[:-1]
        keys = pd.MultiIndex.from_arrays([names[n] for n in order])
        numbers = {k: pd.DataFrame(v).groupby(keys).sum() for k, v in numbers.items()}
        index = next(iter(numbers.values())).index
        names, numbers = {n: index.get_level_values(i).to_numpy() for i, n in enumerate(order)}, {k: v.to_numpy() for k, v in numbers.items()}
        item = np.arange(len(index))
    clean = lambda n: n.split(".")[-1].replace("each ", "").replace("_", " ").capitalize()
    lists = [dict(name=clean(n), groups=[str(g) for g in np.unique(names[n])], of=np.unique(names[n], return_inverse=True)[1].tolist()) for n in order]
    return dict(kind="explore", week=week, span=span, year=year, first=order.index(first) if first in order else 0, dates=[f"{d:%Y-%m-%d}" for d in dates], labels=lists, inside={i: [j for j, m in enumerate(order) if n in use[m]] for i, n in enumerate(order)},
                numbers={k: np.round(v).astype(int).tolist() if np.allclose(v, np.round(v)) else np.round(v, 2).tolist() for k, v in numbers.items()})
