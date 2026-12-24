"""One model that learns from all things together, such as every item in every store.

A single item has too little history to learn much from. Thousands of them together have plenty, and most things that happen to one item have
happened to another one before. So here every earlier week of every thing is one example: what could be seen in that week, and what came after it.
That is how the best teams in forecasting competitions work.

It needs LightGBM. Without it nothing is missing, except that the brains cannot choose this method.
"""
import numpy as np
import pandas as pd

try:
    import lightgbm
except ImportError:
    lightgbm = None

THINGS, WEEKS = 100, 40                         # with fewer things or a shorter history there is too little to learn from
EXAMPLES, EACH = 200_000, 40                    # at most this many in all, and for each thing
BACK = 110                                      # weeks back to take examples from
WINDOWS = (1, 2, 4, 8, 13, 26, 52)              # weeks
KINDS = {"the middle": dict(objective="quantile", alpha=.55), "the average": dict(objective="tweedie", tweedie_variance_power=1.5)}        # one model for each. What they say is averaged
MODEL = dict(learning_rate=.08, num_leaves=31, min_data_in_leaf=100, feature_fraction=.6, bagging_fraction=.7, bagging_freq=1, lambda_l2=1., max_bin=127, num_threads=1, seed=0, deterministic=True, force_row_wise=True, verbose=-1)
ROUNDS = 150


def enough(y, step):
    """Is there enough to learn from? Months are too few and too far apart."""
    return lightgbm is not None and step < 28 and y.shape[1] >= THINGS and (y.index[-1] - y.index[0]).days >= 7 * WEEKS


class Seen:
    """Everything that could be seen at the end of any earlier step. y is steps x things, with NaN before a thing began."""

    def __init__(self, y, dates, groups, influences):
        """`groups` holds ways to put the things together, as a code for each thing. `influences` are tables for all steps of y and `dates`, known in advance, each with the column for each thing."""
        self.y, self.week = y.to_numpy(float), y.index.dayofweek.nunique() if (y.index[1:] - y.index[:-1]).days.to_numpy().min() < 7 else 1       # steps in a week
        self.steps, self.things = self.y.shape
        self.when = y.index.append(dates)
        real, on = np.nan_to_num(self.y), ~np.isnan(self.y)
        so_far = lambda x, d=1: self.so_far(np.asarray(x, float), d)
        self.total, self.count, self.some, self.square = so_far(real), so_far(on), so_far(real > 0), so_far(real ** 2)
        self.weekday = so_far(real, self.week) if self.week > 1 else None
        self.first = np.where(on.any(axis=0), on.argmax(axis=0), self.steps)
        self.last = np.maximum.accumulate(np.where(real > 0, np.arange(self.steps)[:, None], -10 ** 4))
        self.groups = [(g, so_far(np.stack([np.bincount(g, row, g.max() + 1) for row in real]))) for g in groups]
        self.influences = [(x := np.nan_to_num(table).astype(np.float32), so_far(x).astype(np.float32), column) for table, column in influences]

    @staticmethod
    def so_far(x, every=1):
        """Running totals, or for every weekday apart. Row k is the total before step k."""
        out = np.zeros((len(x) + every, x.shape[1]))
        for k in range(len(x)):
            out[k + every] = out[k] + x[k]
        return out

    def usual(self, t, i, weeks, what=None):
        """The average of the last weeks before the end of step t."""
        what, a = self.total if what is None else what, np.maximum(t + 1 - weeks * self.week, 0)
        n = self.count[t + 1, i] - self.count[a, i]
        return np.where(n > 0, (what[t + 1, i] - what[a, i]) / np.maximum(n, 1), 0)

    def size(self, t, i):
        """How large a thing is. Everything is measured in this, so that large and small things can learn from each other."""
        return np.maximum(.5 * self.usual(t, i, 13) + .3 * self.usual(t, i, 52) + .2 * self.usual(t, i, 4), 1e-9)

    def look(self, t, i, h):
        """What can be seen at the end of step t about thing i, h steps ahead. One line for each. Returns the size too."""
        size, w, then = self.size(t, i), self.week, self.when[t + h]
        out = [self.usual(t, i, k) / size for k in WINDOWS] + [self.usual(t, i, k, self.some) for k in (4, 13, 52)]
        out += [np.sqrt(np.maximum(self.usual(t, i, k, self.square) - self.usual(t, i, k) ** 2, 0)) / size for k in (13, 52)]
        out += [np.log(size), np.minimum(t - self.last[t, i], 60 * w) / w, np.minimum(t + 1 - self.first[i], 110 * w) / w, h, then.isocalendar().week.to_numpy(float), then.dayofweek, then.day]
        if w > 1:                                               # the same day in the last weeks
            newest = t + h - w * -(-h // w)
            out += [(self.weekday[newest + w, i] - self.weekday[np.maximum(newest + w - w * k, newest % w), i]) / k / size for k in (1, 4, 8)]
        part = lambda total, g, a, b: (total[np.maximum(b, 0), g] - total[np.maximum(a, 0), g]) / np.maximum(np.maximum(b, 0) - np.maximum(a, 0), 1)
        for group, total in self.groups:                        # what its group is doing now
            g, end = group[i], t + 1
            lately = np.maximum(part(total, g, end - 13 * w, end), 1e-9)
            out += [part(total, g, end - w, end) / lately, part(total, g, end - 4 * w, end) / lately, lately / np.maximum(part(total, g, end - 52 * w, end), 1e-9)]
        for year in (52 * w, 104 * w):                          # what came next a year ago, for the thing itself and for its groups
            a, b, was = t + h - year - w, np.minimum(t + h - year + w, t) + 1, t + 1 - year           # never past the end of step t
            there, n, m = (a >= 0) & (b > a), self.count[np.maximum(b, 0), i] - self.count[np.maximum(a, 0), i], self.count[np.maximum(was, 0), i] - self.count[np.maximum(was - 13 * w, 0), i]
            then_, lately = part(self.total, i, a, b), part(self.total, i, was - 13 * w, was)
            out += [np.where(there & (n > 0), then_ / size, np.nan), np.where(there & (m > 0) & (lately > 0), then_ / np.maximum(lately, 1e-9), np.nan)]
            for group, total in self.groups:
                g = group[i]
                lately = part(total, g, was - 13 * w, was)
                out.append(np.where(there & (was >= 4 * w) & (lately > 0), part(total, g, a, b) / np.maximum(lately, 1e-9), np.nan))
        for x, total, column in self.influences:                # a promotion then, and how much of it there was lately
            c = column[i]
            out += [x[t + h, c], (total[t + 1, c] - total[np.maximum(t + 1 - 13 * w, 0), c]) / np.minimum(13 * w, t + 1)]
        return np.stack(np.broadcast_arrays(*out), axis=1).astype(np.float32), size


def ahead(y, dates, groups=(), influences=()):
    """What comes next for every thing, as dates x things. y is dates x things, with NaN before a thing began."""
    seen, many, rng = Seen(y, dates, groups, influences), len(dates), np.random.default_rng(0)
    want = min(EXAMPLES, EACH * seen.things)
    draw = lambda size, low, high: rng.integers(low, high, size)
    i, h = draw(3 * want, 0, seen.things), draw(3 * want, 1, many + 1)
    t = seen.steps - 1 - h - draw(3 * want, 0, max(min(BACK * seen.week, seen.steps - many - 8 * seen.week), 1))
    fine = (t >= 8 * seen.week) & (t > seen.first[i])
    t, i, h = t[fine], i[fine], h[fine]
    fine = np.flatnonzero((t - seen.last[t, i] < 52 * seen.week) & ~np.isnan(seen.y[t + h, i]))[:want]        # what has been asleep for a year is expected to sleep on
    t, i, h = t[fine], i[fine], h[fine]
    x, size = seen.look(t, i, h)
    learn = lightgbm.Dataset(x, np.maximum(seen.y[t + h, i], 0) / size, weight=size, params=dict(max_bin=MODEL["max_bin"], verbose=-1, num_threads=1), free_raw_data=False)
    awake = np.flatnonzero(seen.steps - 1 - seen.last[-1] < 52 * seen.week)
    out = np.zeros((many, seen.things))
    if len(awake) and len(fine) > 10 * MODEL["min_data_in_leaf"]:
        models = [lightgbm.train({**MODEL, **kind}, learn, ROUNDS) for kind in KINDS.values()]
        for k in range(many):
            x, size = seen.look(np.full(len(awake), seen.steps - 1), awake, np.full(len(awake), k + 1))
            out[k, awake] = np.mean([np.maximum(m.predict(x, num_threads=1), 0) for m in models], axis=0) * size
    return pd.DataFrame(out, dates, y.columns)
