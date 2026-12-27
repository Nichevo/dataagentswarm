"""A forecast of the totals by a model of its own, such as each department in each shop.

The forecasts of the single things can all be a little too low or too high at the same time. One by one that hardly shows, but together it does.
A total moves much more evenly than one item, so the weekday, a holiday or the start of a new trend can be seen in it much earlier.
So here one model learns from the totals of all groups, and after that the things are put right, so that they add up to it.
With too few things or too short a history for that, the total of everything gets a simple forecast of its own, and the things go half or all of the way to it.
"""
import numpy as np
import pandas as pd

from .learn import can_learn, learn
from .pattern import EVERY_YEAR, VOTE, YEAR_AGO, Pattern, begun, extras, recent

THINGS, WEEKS = 40, 70                          # with fewer things a total is hardly steadier than the things, and with a shorter history there is no year to compare with
EACH = 20                                       # things in a group, on average. In a smaller one the total is not steadier either
SERIES = 400                                    # totals to learn from
EXAMPLES, FROM_EACH = 200_000, 4                # at most this many in all, and for each step of each total
BACK = 160                                      # weeks back to take examples from
AT_MOST = 2.                                    # no thing is made more than this many times as large or as small
MODEL = dict(objective="l2", learning_rate=.05, num_leaves=63, min_data_in_leaf=60, feature_fraction=.6, bagging_fraction=.7, bagging_freq=1, lambda_l2=1., max_bin=255, num_threads=1, seed=0, deterministic=True, force_row_wise=True, verbose=-1)
ROUNDS = 300


def enough(y, step):
    """Is there enough to learn from? Months are too few and too far apart."""
    return step < 28 and y.shape[1] >= THINGS and (y.index[-1] - y.index[0]).days >= 7 * WEEKS and can_learn()


def ways(groupings, things):
    """The ways to add up, from everything together to the smallest groups that are still large enough. Two ways to group are also combined, such as each department in each shop.

    `groupings` are (which kind of thing it is about, the group of each thing)."""
    out = [np.zeros(things, int)]
    single = [(about, g) for about, g in groupings if 1 < g.max() + 1 <= things / EACH]
    out += [g for _, g in single]
    for k, (about, g) in enumerate(single):
        for other, h in single[k + 1:]:
            both = pd.factorize(g * (h.max() + 1) + h)[0]
            if other != about and both.max() + 1 <= things / EACH and both.max() > max(g.max(), h.max()):
                out.append(both)
    out = sorted(out, key=lambda g: g.max())
    while sum(g.max() + 1 for g in out) > SERIES and len(out) > 1:
        out.pop()
    return out


class Totals:
    """Everything that could be seen of the totals at the end of any earlier step. y is steps x totals."""

    def __init__(self, y, when, level, calendar, influences):
        self.y, self.level, self.influences = y, level, influences
        self.week = when.dayofweek.nunique() if (when[1:] - when[:-1]).days.to_numpy().min() < 7 else 1        # steps in a week
        self.so_far = np.vstack([np.zeros(y.shape[1]), np.cumsum(y, axis=0)])
        self.calendar = [when.dayofweek.to_numpy(), when.day.to_numpy(), when.month.to_numpy(), when.dayofyear.to_numpy()]
        self.names = [np.pad(c, 2, mode="edge") for c in calendar]                                               # for the step before and the ones after

    def look(self, t, i, h):
        """What can be seen after t steps about total i, h steps ahead. One line for each. Returns the size too."""
        w, step, year = self.week, t - 1 + h, 52 * self.week
        usual = lambda a, b: np.where(b > 0, (self.so_far[np.maximum(b, 0), i] - self.so_far[np.maximum(a, 0), i]) / np.maximum(np.maximum(b, 0) - np.maximum(a, 0), 1), np.nan)
        at = lambda s: np.where(s >= 0, self.y[np.clip(s, 0, len(self.y) - 1), i], np.nan)
        size = np.maximum(usual(t - 4 * w, t), 1e-9)
        same = [at(step - w * -(-h // w) - w * k) / size for k in range(8)]                                      # the same day in the last weeks
        base = np.maximum(usual(t - year - 4 * w, t - year), 1e-9)
        out = [h, self.level[i], i, *(usual(t - k * w, t) / size for k in (1, 2, 8, 16, 52)), same[0], same[1], np.mean(same[:4], axis=0), np.mean(same, axis=0)]
        out += [at(step - year) / base, at(step - year - w) / base, at(np.minimum(step - year + w, t - 1)) / base, usual(step - year - w // 2, step - year + w // 2 + 1) / base, base / size]
        out += [c[step] for c in self.calendar] + [x[step, i] for x in self.influences]
        out += [names[step + 2 + k] for names in self.names for k in (0, 1, -1, 2)]
        return np.stack([np.asarray(x, np.float32) for x in out], axis=1), size


def ahead(y, dates, ways, names=(), influences=()):
    """What the totals will be, as dates x totals, one table for each way to add up. y is steps x things. `names` holds the name of each step as a code, and `influences` tables of steps x things."""
    add_up = lambda x, g, by=1.: np.stack([np.bincount(g, row, g.max() + 1) for row in np.nan_to_num(x)]) / by
    totals, level = np.hstack([add_up(y.to_numpy(float), g) for g in ways]), np.repeat(np.arange(len(ways)), [g.max() + 1 for g in ways])
    moves = [np.hstack([add_up(x, g, np.bincount(g)) for g in ways]) for x in influences]
    seen, known, many, rng = Totals(totals, y.index.append(dates), level, names, moves), len(y), len(dates), np.random.default_rng(0)
    back = max(min(BACK * seen.week, known - many - 8 * seen.week), 1)
    want = min(EXAMPLES, FROM_EACH * back * totals.shape[1])
    i, h = rng.integers(0, totals.shape[1], want), rng.integers(1, many + 1, want)
    t = known - h - rng.integers(0, back, want)
    t, i, h = (v[t >= 8 * seen.week] for v in (t, i, h))
    x, size = seen.look(t, i, h)
    first = x.shape[1] - 4 * len(names)
    says, everyone = learn(x, np.minimum(totals[t - 1 + h, i] / size, 20), None, MODEL, ROUNDS, [2, *range(first, x.shape[1])]), np.arange(totals.shape[1])
    out = np.zeros((many, totals.shape[1]))
    for k in range(many):
        x, size = seen.look(np.full(len(everyone), known), everyone, np.full(len(everyone), k + 1))
        out[k] = np.maximum(says(x), 0) * size
    return [out[:, level == k] for k in range(len(ways))]


def put_right(forecast, group, total):
    """The same forecast, but so that the things in each group add up to its total."""
    now = forecast.T.groupby(group).sum().T.to_numpy()
    return forecast * np.clip(np.where(now > 0, total / np.maximum(now, 1e-9), 1), 1 / AT_MOST, AT_MOST)[:, group]


def with_totals(seen, said):
    """What was said about the things, put right by a model of the totals in the smallest groups."""
    run, n, y = seen.now, seen.n, seen.y
    facts = {fact: c for (c, fact) in run.context(n.table)} | {c: c for c in n.things}                 # which kind of thing each group is about
    group = ways([(facts[name], seen.group(name)) for name in run.groups(n)], y.shape[1])
    names, moves = [], []
    for what in extras(run, n).values():
        if isinstance(what, tuple):
            names.append(pd.factorize(seen.names(what).fillna(""))[0])
        elif what is not None:
            moves.append(np.nan_to_num(seen.lined_up(what).to_numpy(float)))
    return put_right(said, group[-1], ahead(begun(y), seen.dates, group, names, moves)[-1])


def from_above(seen, said, part, takes):
    """The total of everything gets a forecast of its own, and what was said about the things goes that `part` of the way to it. This is for when there is too little for a model of the totals."""
    could, everything = extras(seen.now, seen.n), np.zeros(seen.y.shape[1], int)
    p, large = Pattern(begun(seen.y).sum(axis=1).to_frame(), seen.dates, seen.step, np.zeros(1, int)), recent(begun(seen.y), seen.step).fillna(0)
    for what in filter(None, map(could.get, takes)):
        if isinstance(what, tuple):
            p.named(seen.names(what))
        else:                                   # such as a promotion: the total moves with how much of everything has one
            x = seen.lined_up(what)
            p.moved((x.fillna(x.mean()).fillna(0) * large).sum(axis=1).to_frame() / max(large.sum(), 1e-9), False)
    total, now = p.ahead([k for k in takes if k in (EVERY_YEAR, YEAR_AGO)] + [VOTE]).to_numpy(), said.sum(axis=1).to_numpy()[:, None]
    return put_right(said, everything, now + part * (total - now))
