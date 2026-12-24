"""What one model for all things can look at. Each family of features is a few columns that belong together, and can be left out or added.

The first seven are what ../any-data/sharing.py had before this test. The other nine are new, and two of them are in sharing.py now. All are made from any file in the
same way: they only need to know which numbers are known in advance, and which are not. Nothing in here knows what a promotion is.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1] / "any-data"))
from sharing import WINDOWS, Seen

NOW = ("recent averages", "how regular", "the calendar", "same weekday", "its groups", "a year ago", "known ahead")
HELPED = ("before and after", "its own answer")         # new ones that did so well that sharing.py has them now
NEW = ("the last days one by one", "smoothed level", "highest and lowest", "a simple first guess", "before and after", "its own answer", "its own calendar", "things that move alike", "other numbers")


def running(real, on, share):
    """An average in which the newest step counts most. Row k is the value at the end of step k."""
    out, level, known = np.empty_like(real), np.zeros(real.shape[1]), np.zeros(real.shape[1])
    for k in range(len(real)):
        a = np.maximum(share, 1 / (known + 1)) * on[k]
        level, known = level + a * (real[k] - level), known + on[k]
        out[k] = level
    return out


def alike(real, size, many=24, seed=0):
    """Things whose weeks go up and down together, as a code for each thing. A few rounds of k-means."""
    x = real[len(real) % size:].reshape(-1, size, real.shape[1]).sum(axis=1)[-52:]
    x = np.log1p(x) - np.log1p(x).mean(axis=0)
    x = (x / np.maximum(np.sqrt((x ** 2).sum(axis=0)), 1e-9)).T
    centre = x[np.random.default_rng(seed).choice(len(x), min(many, len(x)), replace=False)]
    for _ in range(12):
        code = (x @ centre.T).argmax(axis=1)
        centre = np.stack([x[code == k].mean(axis=0) if (code == k).any() else centre[k] for k in range(len(centre))])
        centre /= np.maximum(np.linalg.norm(centre, axis=1, keepdims=True), 1e-9)
    return np.unique(code, return_inverse=True)[1]


class Features(Seen):
    """Everything that could be seen at the end of any earlier step, by family. `y` ends today, and the tables in `known` go on for `ahead` steps."""

    def __init__(self, y, dates, groups, known, others):
        everything = np.arange(y.shape[1])
        super().__init__(y, dates, list(groups.values()), [(x, everything) for x in known.values()])
        w = self.week
        real, on = np.nan_to_num(self.y), ~np.isnan(self.y)
        self.real, self.on = real, on
        self.fast = [running(real, on, a / w) for a in ((.1, .25, .6, 1.5) if w > 1 else (.05, .1, .2, .4))]
        roll = pd.DataFrame(self.y).rolling(4 * w if w > 1 else 8, min_periods=1)
        self.ends = [np.nan_to_num(x.to_numpy()) for x in (roll.max(), roll.min(), roll.median())]
        self.half = pd.DataFrame(real).rolling(26 * w, min_periods=1).mean().to_numpy()
        self.family = alike(real, w)
        self.found = [(self.family, self.so_far(np.stack([np.bincount(self.family, row, self.family.max() + 1) for row in real])))]
        self.others = []
        for x in others.values():
            x, there = np.nan_to_num(np.asarray(x, float)), ~np.isnan(np.asarray(x, float))
            self.others.append((self.so_far(x * there), self.so_far(there)))

    def by_family(self, t, i, h):
        """The columns, as a dictionary from the family to a table with a row for each example. Also returns the size of each thing at that moment."""
        now, size = self.look(t, i, h)
        w, g, k = self.week, len(self.groups), len(self.influences)
        order = ["recent averages"] * len(WINDOWS) + ["how regular"] * 5 + ["always", "how regular", "how regular", "always"] + ["the calendar"] * 3 + ["same weekday"] * (3 if w > 1 else 0) + ["its groups"] * 3 * g
        order += (["a year ago"] * (2 + g)) * 2 + (["known ahead"] * 2 + ["before and after"] * 6 + ["its own answer"] * 2) * k
        assert len(order) == now.shape[1]
        out = {name: now[:, [j for j, o in enumerate(order) if o == name]] for name in ("always", *NOW, *HELPED)}
        out |= {name: np.stack(np.broadcast_arrays(*columns), axis=1).astype(np.float32) for name, columns in self.new(t, i, h, size, w).items() if columns}
        return {name: x for name, x in out.items() if x.shape[1]}, size

    def new(self, t, i, h, size, w):
        out, then = {}, t + h
        out["the last days one by one"] = [np.where(t >= k, self.real[np.maximum(t - k, 0), i] / size, np.nan) for k in range(7 if w > 1 else 6)]
        smooth = [x[t, i] / size for x in self.fast]
        out["smoothed level"] = [*smooth, smooth[2] / np.maximum(smooth[0], 1e-3), smooth[3] / np.maximum(smooth[1], 1e-3)]
        out["highest and lowest"] = [x[t, i] / size for x in self.ends]
        # what a person with a calculator would say: the level now, times the usual shape of the week, times the change that the group made a year ago
        level, weekday, year = smooth[1], 1., np.ones(len(t))
        if w > 1:
            newest = then - w * -(-h // w)
            same = np.stack([np.where(newest - w * k >= 0, self.y[np.maximum(newest - w * k, 0), i], np.nan) for k in range(4)])
            middle = np.nan_to_num(np.median(np.nan_to_num(same), axis=0)) / size
            total = lambda k: (self.weekday[newest + w, i] - self.weekday[np.maximum(newest + w - w * k, newest % w), i]) / k
            weekday = np.clip(total(8) / np.maximum(self.usual(t, i, 8), 1e-9), 0, 7)
        else:
            middle = np.median(np.stack([self.real[np.maximum(t - k, 0), i] for k in range(4)]), axis=0) / size
        for group, total in self.groups[:1]:
            q, a, b, was = group[i], then - 52 * w - w, then - 52 * w + w + 1, t + 1 - 52 * w
            ok = was >= 8 * w
            before = (total[np.maximum(was, 0), q] - total[np.maximum(was - 8 * w, 0), q]) / (8 * w)
            year = np.where(ok, np.clip((total[np.maximum(b, 0), q] - total[np.maximum(a, 0), q]) / (2 * w + 1) / np.maximum(before, 1e-9), .3, 3), 1)
        out["a simple first guess"] = [middle, level * weekday, level * weekday * year]
        if w > 1:
            newest = then - w * -(-h // w)
            half = (self.weekday[newest + w, i] - self.weekday[np.maximum(newest + w - w * 26, newest % w), i]) / np.minimum(26, newest // w + 1)
            out["its own calendar"] = [half / np.maximum(self.half[t, i], 1e-9)]
        q, total = self.found[0][0][i], self.found[0][1]
        part = lambda a, b: (total[np.maximum(b, 0), q] - total[np.maximum(a, 0), q]) / np.maximum(np.maximum(b, 0) - np.maximum(a, 0), 1)
        lately, was = np.maximum(part(t + 1 - 13 * w, t + 1), 1e-9), t + 1 - 52 * w
        out["things that move alike"] = [part(t + 1 - w, t + 1) / lately, part(t + 1 - 4 * w, t + 1) / lately,
                                         np.where(was >= 4 * w, part(then - 53 * w, np.minimum(then - 51 * w, t) + 1) / np.maximum(part(was - 13 * w, was), 1e-9), np.nan)]
        out["other numbers"] = []
        for total, count in self.others:
            mean = lambda weeks: (lambda a: (total[t + 1, i] - total[a, i]) / np.maximum(count[t + 1, i] - count[a, i], 1e-9))(np.maximum(t + 1 - weeks * w, 0))
            usual = np.maximum(mean(26), 1e-9)
            out["other numbers"] += [mean(1) / usual, mean(4) / usual, usual / size if usual.max() > 1.5 else usual]
        return out
