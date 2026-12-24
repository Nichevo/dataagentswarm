"""Three sums that used to need SciPy. They are short, and give the same answers, so there is one library less that can be missing."""
import numpy as np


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


def recipe(sources, target):
    """How much of each source goes into the target, if nothing can be negative. One source after the other gets a share, and one that would go below zero loses it (Lawson and Hanson)."""
    a, b = sources.T @ sources, sources.T @ target
    x, has, close = np.zeros(len(b)), np.zeros(len(b), bool), 1e-10 * max(np.abs(b).max(), 1e-12)
    for _ in range(3 * len(b)):
        left = np.where(has, -np.inf, b - a @ x)                # what each of the others could still explain
        if left.max() <= close:
            break
        has[left.argmax()] = True
        while True:
            new = np.zeros(len(b))
            new[has] = np.linalg.lstsq(a[np.ix_(has, has)], b[has], rcond=None)[0]
            below = has & (new <= 0)
            if not below.any():
                break
            x += (x[below] / np.maximum(x[below] - new[below], 1e-300)).min() * (new - x)
            has &= ~(below & (x <= 1e-12 * max(x.max(), 1e-300)))
            x[~has] = 0
        x = new
    return x


def unlikely(count):
    """How many times its own error an average of so many numbers has to be away from nothing, before that is luck in less than one of 20 cases (Student's t)."""
    n, z = count - 1, 1.959964
    if n < 4:
        return {1: 12.7062, 2: 4.3027, 3: 3.1824}[n]
    return z + (z ** 3 + z) / (4 * n) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * n ** 2) + (3 * z ** 7 + 19 * z ** 5 + 17 * z ** 3 - 15 * z) / (384 * n ** 3)
