"""Things that rise and fall together, whether or not any file says that they belong together."""
import numpy as np
import pandas as pd

from ..tools.dates import MONTH, days_apart

CROWD = 1000                                    # things that are held against each other, one by one. With more, the biggest ones make the groups
MOST = 8                                        # groups


def alike(y):
    """Puts the columns of y that rise and fall together in one group. Returns the group of each, or None if there is nothing to gain.

    More groups are only made for as long as each column is described clearly better by the rest of its own group than before.
    """
    size, things = max(round(MONTH / max(days_apart(y.index), 1)), 1), y.shape[1]
    if things < 4 or len(y) < 8 * size:
        return None
    months = y.iloc[len(y) % size:].groupby(np.arange(len(y) - len(y) % size) // size).sum()
    curve = np.sqrt((months / months.mean().replace(0, np.nan)).fillna(1).clip(lower=0)).to_numpy().T
    if things <= CROWD:
        return in_groups(curve)
    big = np.sort(np.argsort(-months.sum().to_numpy(), kind="stable")[:CROWD])
    found = in_groups(curve[big])
    if found is None:
        return None
    middle = np.array([curve[big][found == g].mean(axis=0) for g in range(found.max() + 1)])
    even = lambda x: (x - x.mean(axis=1, keepdims=True)) / np.maximum(x.std(axis=1, keepdims=True), 1e-9)
    group = (even(curve) @ even(middle).T).argmax(axis=1)       # each of the others joins the group that it looks most like
    group[big] = found
    return pd.factorize(group)[0]


def in_groups(curve):
    """The group of each row, for rows that rise and fall together. None if one group for all does as well."""
    things, same = len(curve), np.nan_to_num(np.corrcoef(curve))
    np.fill_diagonal(same, 1)
    tree, best, group = in_tree(1 - same, MOST), np.inf, None
    for k in range(1, min(MOST, things - 1) + 1):
        g = tree[k]
        others = (g[:, None] == g) & ~np.eye(things, dtype=bool)
        others[~others.any(axis=1)] = ~np.eye(things, dtype=bool)[~others.any(axis=1)]      # one on its own has only everyone else to go by
        off = ((curve - others / others.sum(axis=1, keepdims=True) @ curve) ** 2).sum(axis=1)
        off = (off / np.maximum(((curve - curve.mean(axis=1, keepdims=True)) ** 2).sum(axis=1), 1e-9)).mean()
        if off < .95 * best:
            best, group = off, pd.factorize(g)[0]               # numbered in the order in which they come, as the last digit of a sum may change the order in the tree
    return group if group is not None and group.max() > 0 else None


def in_tree(apart, most):
    """Puts the two things that are closest together, again and again. `apart` says how far apart any two are, and two groups are as far apart as their things are on average.

    Returns the group of each thing for every number of groups up to `most`.
    """
    d, n = np.array(apart, float), len(apart)
    np.fill_diagonal(d, np.inf)
    size, group, out = np.ones(n), np.arange(n), {n: np.arange(n)} if n <= most else {}
    near = d.argmin(axis=1)                                     # the closest one to each, so that not everything has to be searched each time
    far = d[group, near]
    for left in range(n - 1, 0, -1):
        i = far.argmin()
        i, j = sorted((i, near[i]))
        d[i] = (size[i] * d[i] + size[j] * d[j]) / (size[i] + size[j])
        d[i, i], d[j] = np.inf, np.inf
        d[:, i], d[:, j] = d[i], np.inf
        size[i] += size[j]
        group[group == j] = i
        again = np.isin(near, (i, j))
        again[[i, j]] = True
        closer = d[:, i] < far
        near[closer], far[closer] = i, d[closer, i]
        near[again] = d[again].argmin(axis=1)
        far[again] = d[again, near[again]]
        if left <= most:
            out[left] = group.copy()
    return out
