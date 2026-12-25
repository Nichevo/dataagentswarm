"""Sums: what goes into what, and what is only luck."""
import numpy as np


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


def recipes(source, target, rows, a, b):
    """The recipe of each target thing, from the source things that a list says go into it. `source` and `target` are steps x things, with the names of the things on top."""
    known, x, y = set(zip(rows[a].astype(object), rows[b].astype(object))), source.to_numpy(float), target.to_numpy(float)
    mix = np.zeros((x.shape[1], y.shape[1]))
    for j, name in enumerate(target):
        use = np.array([(i, name) in known for i in source]) & (x.sum(axis=0) > 0)
        if use.any():
            mix[use, j] = recipe(x[:, use], y[:, j])
    return mix
