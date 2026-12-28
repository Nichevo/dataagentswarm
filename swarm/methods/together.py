"""One model that learns from all things together, such as every item in every store.

A single item has too little history to learn much from. Thousands of them together have plenty, and most things that happen to one item have
happened to another one before. So here every earlier week of every thing is one example: what could be seen in that week, and what came after it.
That is how the best teams in forecasting competitions work. It needs a library that learns, see learn.py.
"""
import numpy as np
import pandas as pd

from ..tools.folder import alone
from .effects import on_named_days
from .learn import learn
from .pattern import AS_GOOD_AS_CLOSED, begun
from .seen import told_ahead

THINGS, WEEKS = 100, 40                         # with a shorter history, or with fewer numbers than so many things have in so many weeks, there is too little to learn from
EXAMPLES, EACH = 200_000, 40                    # at most this many in all, and for each thing
AGAIN = 8                                       # with fewer things than that, each number is used about this many times, each time seen from another day
BACK = 110                                      # weeks back to take examples from
WINDOWS = (1, 2, 4, 8, 13, 26, 52)              # weeks
GROUPS = 6                                      # ways to put the things together that it may see
FAR = 60                                        # steps. A promotion that is further away than that does not matter
KINDS = {"the middle": dict(objective="quantile", alpha=.55), "the average": dict(objective="tweedie", tweedie_variance_power=1.5)}        # one model for each. What they say is averaged
MIDDLE = dict(objective="quantile", alpha=.5)
MODEL = dict(learning_rate=.08, num_leaves=31, min_data_in_leaf=100, feature_fraction=.6, bagging_fraction=.7, bagging_freq=1, lambda_l2=1., max_bin=127, num_threads=1, seed=0, deterministic=True, force_row_wise=True, verbose=-1)
ROUNDS = 150
HEAVY = 1_000_000                               # numbers to learn from. Then this takes so long that others should help
RUNS = 3                                        # for the forecast that counts. Trying things out on earlier days takes one


def enough(y, step):
    """Is there enough to learn from? Months are too few and too far apart."""
    return step < 28 and y.size >= THINGS * WEEKS and (y.index[-1] - y.index[0]).days >= 7 * WEEKS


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
        self.influences = [(x := np.nan_to_num(table).astype(np.float32), so_far(x).astype(np.float32), column, *self.nearest(x > 0), self.answer(x > 0, column, real, on)) for table, column in influences]

    @staticmethod
    def so_far(x, every=1):
        """Running totals, or for every weekday apart. Row k is the total before step k."""
        out = np.zeros((len(x) + every, x.shape[1]))
        for k in range(len(x)):
            out[k + every] = out[k] + x[k]
        return out

    @staticmethod
    def nearest(there):
        """For every step, the last one up to then with a promotion or whatever it is, and the first one from then on."""
        at = np.arange(len(there), dtype=np.int32)[:, None]
        return np.maximum.accumulate(np.where(there, at, -FAR)), np.minimum.accumulate(np.where(there, at, len(there) + FAR)[::-1])[::-1]

    def answer(self, there, column, real, on):
        """How many times as much each thing sold until then on days with a promotion or whatever it is, against days without. The first days count for little: it starts from no difference."""
        out, level = np.ones((self.steps + 1, self.things), np.float32), np.zeros(self.things)
        share = .25 / self.week if self.week > 1 else .1       # how much the newest step counts in the level that a day is compared with
        with_, without = np.full((2, self.things), 3.), np.full((2, self.things), 3.)                # how much of its level it sold in all, and on how many days
        for k in range(self.steps):
            level += np.maximum(share, 1 / (self.count[k] + 1)) * on[k] * (real[k] - level)
            apart, yes = np.clip(real[k] / np.maximum(level, 1e-9), 0, 10), there[k, column]
            with_ += np.where(on[k] & yes, (apart, np.ones(self.things)), 0)
            without += np.where(on[k] & ~yes, (apart, np.ones(self.things)), 0)
            out[k + 1] = with_[0] / with_[1] / (without[0] / without[1])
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
        for x, total, column, since, until, answer in self.influences:       # a promotion then, how much of it there was lately, what is near that day, and what this thing does with it
            c, on, end, next_ = column[i], t + h, t + len(x) - self.steps, until[t + h, column[i]]                                 # at the end of step t, nobody knows more than what is before `end`
            out += [x[on, c], (total[t + 1, c] - total[np.maximum(t + 1 - 13 * w, 0), c]) / np.minimum(13 * w, t + 1)]
            out += [x[on - 1, c], np.where(on < end, x[np.minimum(on + 1, len(x) - 1), c], np.nan), np.minimum(on - since[on, c], FAR), np.where(next_ <= end, np.minimum(next_ - on, FAR), FAR), (total[on + 1, c] - total[t + 1, c]) / h, x[t, c]]
            out += [np.where(x[on, c] > 0, answer[t + 1, i], 1), answer[t + 1, i]]
        return np.stack(np.broadcast_arrays(*out), axis=1).astype(np.float32), size


def answer(seen):
    """One model that learned from everything together. It sees the groups in the files, and whatever is known in advance.

    On some days with a name, such as the first of January, everybody is as good as closed. It does not learn from those. Otherwise two Sundays on which everybody was
    closed would make it think that Sundays are quiet.
    """
    y = seen.y
    influences, open_ = what_is_known(seen)
    learn_from = begun(y).where(np.repeat(open_[:len(y), None] == 1, y.shape[1], axis=1))
    return ahead(learn_from, seen.dates, [seen.group(name) for name in list(seen.now.groups(seen.n))[:GROUPS]], influences, seen.run.each_step, RUNS if seen.run.today == seen.now.today else 1, seen.now.share).mul(open_[len(y):], axis=0)


def what_is_known(seen):
    """Everything that is known in advance, for all steps so far and the ones to come, each with the column for each thing. And how much was open on each step: below 1 if everybody was as good as closed."""
    y, both = seen.y, seen.both
    influences, everything, open_ = [], np.zeros(y.shape[1], int), np.ones(len(both))
    for name in seen.run.names():
        for c in seen.run.table(name).columns("named"):
            effect = on_named_days(seen.names((name, c)), y.sum(axis=1).to_frame(), both)
            open_ = np.where(effect[:, 0] < AS_GOOD_AS_CLOSED, effect[:, 0], open_)
            influences.append((effect, everything))
    for driver in told_ahead(seen.now, seen.n):
        x, names = seen.on_dates(driver)
        influences.append((np.column_stack([x, np.zeros(len(x))]), everything if names is None else x.columns.get_indexer(names)))        # the last column is for things that it says nothing about
    return influences, open_


def ahead(y, dates, groups=(), influences=(), only_middle=False, runs=1, share=alone):
    """What comes next for every thing, as dates x things. y is dates x things, with NaN before a thing began. Halfway between the middle and the average of what could happen, or only the middle.
    With several runs, each one learns from other examples, and what they say is averaged. `share` lets others help, see tools/folder.py."""
    seen, out = Seen(y, dates, groups, influences), np.zeros((len(dates), y.shape[1]))
    awake, kinds, last = np.flatnonzero(seen.steps - 1 - seen.last[-1] < 52 * seen.week), [MIDDLE] if only_middle else list(KINDS.values()), {}
    now = np.full(len(awake), seen.steps - 1)

    def one_model(which):
        run, kind = which
        if run not in last:                                     # both kinds learn from the same examples
            last.clear()
            last[run] = examples(seen, len(dates), run)
        x, came, size = last[run]
        if not len(awake) or len(x) <= 10 * MODEL["min_data_in_leaf"]:
            return None
        says = learn(x, came, size, {**MODEL, **kind, "seed": run}, ROUNDS)
        return np.stack([np.maximum(says(seen.look(now, awake, np.full(len(awake), k + 1))[0]), 0) for k in range(len(dates))])
    said = share("models", [(run, kind) for kind in kinds for run in range(runs)], one_model, y.size > HEAVY)
    for run in range(runs):
        mine = said[run::runs]
        if mine[0] is not None:
            out[:, awake] += np.mean(mine, axis=0) * seen.size(now, awake)
    return pd.DataFrame(out / runs, dates, y.columns)


def examples(seen, many, run):
    """What could be seen in some earlier steps, what came after it, and how large that thing is, which is also how much the example counts."""
    y, rng = seen.y, np.random.default_rng(run)
    want = min(EXAMPLES, EACH * seen.things if seen.things >= THINGS else AGAIN * y.size)
    draw = lambda size, low, high: rng.integers(low, high, size)
    i, h = draw(3 * want, 0, seen.things), draw(3 * want, 1, many + 1)
    t = seen.steps - 1 - h - draw(3 * want, 0, max(min(BACK * seen.week, seen.steps - many - 8 * seen.week), 1))
    fine = (t >= 8 * seen.week) & (t > seen.first[i])
    t, i, h = t[fine], i[fine], h[fine]
    fine = np.flatnonzero((t - seen.last[t, i] < 52 * seen.week) & ~np.isnan(seen.y[t + h, i]))[:want]        # what has been asleep for a year is expected to sleep on
    t, i, h = t[fine], i[fine], h[fine]
    x, size = seen.look(t, i, h)
    return x, np.maximum(seen.y[t + h, i], 0) / size, size
