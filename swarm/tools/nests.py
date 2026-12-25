"""Which ways to put things together fit inside each other, such as stores in regions, and which cross, such as families and regions."""
from itertools import combinations

import numpy as np
import pandas as pd

FITS = .99                                      # a few mistakes in a list do not break it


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
