"""Things that are new: the ones that took over from an old one get its history, and the ones that nobody knew before begin as earlier new ones did."""
import numpy as np
import pandas as pd

NEW = 26                                        # weeks. Until then a thing may still be getting going
BEFORE = 8                                      # weeks that a file has to go back before a thing began
OFTEN = .7                                      # share of the steps with something in it. Of a thing that sells now and then nobody can see when it began
FEW = 3                                         # earlier ones, that did not begin on the same day
SHAPES = [(short, slow) for short in np.arange(.1, .95, .1) for slow in (1, 2, 3, 4, 6)]                # how much is missing at first, and in how many weeks most of that is gone
SURE, MAYBE = .5, .1                            # of a pair, to use it, and to leave a new thing as it is
CLEAR = .97                                     # the curve has to leave this much less unexplained, or there is none


def carried_over(run, n, y, until):
    """The history of what took over from something else goes on from there. The old one ends, and nothing more is expected of it."""
    for r in run.read("successors").query("sure >= @SURE").itertuples():
        for k, c in enumerate(n.things):
            if run.family(n.table, c) != r.family or r.since > until:
                continue
            names = y.columns.get_level_values(k).astype(str)
            old, new = (np.flatnonzero(names == x) for x in (r.old, r.new))
            rest = lambda at: [tuple(v for i, v in enumerate(col if isinstance(col, tuple) else (col,)) if i != k) for col in y.columns[at]]
            place = dict(zip(rest(new), new))
            pairs = [(a, place[where]) for a, where in zip(old, rest(old)) if where in place]
            if pairs:
                x = y.to_numpy(float).copy()
                a, b = map(list, zip(*pairs))
                x[:, b] = np.where(np.isnan(x[:, a]) & np.isnan(x[:, b]), np.nan, np.nan_to_num(x[:, a]) + np.nan_to_num(x[:, b]))
                x[:, a] = 0
                y = pd.DataFrame(x, y.index, y.columns)
    return y


def getting_going(run, n, y, both):
    """For each step until now and to come, the share of its later size that a new thing has. None if there are no new things, or if the earlier ones did not need time either."""
    maybe = run.read("successors").query("sure >= @MAYBE")      # what may have taken over from something else does not begin small
    known = np.any([y.columns.get_level_values(k).astype(str).isin(maybe.new[maybe.family == run.family(n.table, c)]) for k, c in enumerate(n.things)] or [np.zeros(y.shape[1], bool)], axis=0)
    x, days = y.to_numpy(float), (y.index - y.index[0]).days.to_numpy()
    some = np.nan_to_num(x) > 0
    first = np.where(some.any(axis=0), some.argmax(axis=0), len(x) - 1)
    age = (days[:, None] - days[first][None]) / 7               # weeks
    often = np.where(age >= 0, some, np.nan)
    began = (days[first] >= 7 * BEFORE) & (np.nanmean(often, axis=0) >= OFTEN)
    began &= ~known
    old, new = began & (age[-1] >= NEW), began & (age[-1] < NEW)
    if not new.any() or len(set(first[old])) < FEW:
        return None
    others = pd.Series(np.nansum(np.where(began, 0, x), axis=1)).rolling(5, center=True, min_periods=1).mean().to_numpy()      # the time of the year, as those have it that were always there
    others = others / max(others.mean(), 1e-9) if (others > 0).all() else np.ones(len(x))
    part, at = x[:, began] / others[:, None], age[:, began]
    use = (at >= 1) & (at < NEW) & ~np.isnan(part)              # the first week may have begun halfway

    def off(shape):
        """How far all of them are from this curve, each with a size of its own."""
        c = curve(np.maximum(at, 0), *shape)
        c = c * np.maximum(np.where(use, part, 0).sum(axis=0) / np.maximum(np.where(use, c, 0).sum(axis=0), 1e-9), 1e-9)
        return float((np.where(use, part - c, 0) ** 2 / c).sum())           # luck is larger where more is expected
    best = min(SHAPES, key=off)
    if off(best) > CLEAR * off((0, 1)):
        return None
    ages = ((both - y.index[0]).days.to_numpy()[:, None] - days[first][None]) / 7
    return pd.DataFrame(np.where(new & (ages >= 0), np.minimum(curve(ages, *best), .999), 1), both, y.columns)


def curve(weeks, short, slow):
    return 1 - short * np.exp(-weeks / slow)
