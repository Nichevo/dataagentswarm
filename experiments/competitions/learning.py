"""One model that learns from all series at once. For each series, each earlier step t and each number of steps ahead it sees what was known
at the end of t, and learns what came of it. NaN is a value that nobody knows, for example the sales of an empty shelf. It is left out of everything."""
import os

import lightgbm as lgb
import numpy as np

THREADS = int(os.environ.get("THREADS", 4))
WINDOWS = (1, 2, 4, 8, 13, 26, 52)                             # weeks
QUARTER = 13
USUAL = dict(objective="l1", learning_rate=.05, num_leaves=63, min_data_in_leaf=200, feature_fraction=.6, bagging_fraction=.7, bagging_freq=1, lambda_l2=1.,
             verbose=-1, num_threads=THREADS, max_bin=127)


def add_up(x):
    return np.vstack([np.zeros(x.shape[1]), np.cumsum(x, 0, dtype=float)])


class Seen:
    """Y is steps x series, and `year` is the number of steps in a year. groups: a name -> the code of the group of each series."""

    def __init__(self, Y, groups, week, year=52, price=None):
        self.Y, self.year, self.week, self.price = Y, year, week, price
        steps, self.series = Y.shape
        Z, known = np.nan_to_num(Y), ~np.isnan(Y)
        self.first = np.where((Z > 0).any(0), (Z > 0).argmax(0), steps)
        known &= np.arange(steps)[:, None] >= self.first       # before its first sale a series did not exist
        self.sums, self.some, self.squares, self.count = add_up(Z * known), add_up((Z > 0) * known), add_up(Z ** 2 * known), add_up(known)
        self.value, self.last = np.empty((steps, self.series)), np.empty((steps, self.series))
        value, last = np.zeros(self.series), np.full(self.series, -10 ** 6)
        for t in range(steps):
            value, last = np.where(known[t], Z[t], value), np.where(Z[t] > 0, t, last)
            self.value[t], self.last[t] = value, last
        self.groups = {g: np.asarray(code) for g, code in groups.items()}
        self.totals = {g: add_up(np.stack([np.bincount(code, z, code.max() + 1) for z in Z])) for g, code in self.groups.items()}
        if price is not None:
            seen = ~np.isnan(price)
            self.prices, self.priced = add_up(np.where(seen, price, 0)), add_up(seen)
            now, self.now = np.full(self.series, np.nan), np.empty((steps, self.series))
            for t in range(steps):
                now = np.where(seen[t], price[t], now)
                self.now[t] = now

    def mean(self, t, weeks, sums=None):
        """The average of what is known of the weeks that end with t. If nothing is, of everything before."""
        sums, start = self.sums if sums is None else sums, max(t + 1 - weeks, 0)
        n = self.count[t + 1] - self.count[start]
        return np.where(n > 0, (sums[t + 1] - sums[start]) / np.maximum(n, 1), sums[t + 1] / np.maximum(self.count[t + 1], 1))

    def size(self, t):
        """How large a series is. The model sees and says everything as a multiple of this, so that small and large ones can learn from each other."""
        return np.maximum(.5 * self.mean(t, QUARTER) + .3 * self.mean(t, self.year) + .2 * self.mean(t, 4), 1e-9)

    def alive(self, t):
        """The series that sold something in the last year. The others are expected to stay at nothing."""
        return np.flatnonzero(t - self.last[t] < self.year)

    def at(self, t, who, ahead):
        """What was known of the series `who` at the end of t. One row for each number of weeks ahead and each series."""
        year, size = self.year, self.size(t)[who]
        spread = lambda w: np.sqrt(np.maximum(self.mean(t, w, self.squares) - self.mean(t, w) ** 2, 0))
        columns = [self.mean(t, w)[who] / size for w in WINDOWS] + [self.value[max(t - k, 0)][who] / size for k in range(4)]
        columns += [self.mean(t, w, self.some)[who] for w in (4, QUARTER, year)] + [spread(w)[who] / size for w in (QUARTER, year)]
        columns += [np.log(size), np.minimum(t - self.last[t][who], 60), np.minimum(t + 1 - self.first[who], 110), (self.count[t + 1] - self.count[max(t + 1 - QUARTER, 0)])[who]]
        for g, code in self.groups.items():
            total = self.totals[g]
            mean = lambda w: (total[t + 1] - total[max(t + 1 - w, 0)]) / min(w, t + 1)
            quarter = np.maximum(mean(QUARTER), 1e-9)
            columns += [(mean(1) / quarter)[code[who]], (mean(4) / quarter)[code[who]], (mean(QUARTER) / np.maximum(mean(year), 1e-9))[code[who]]]
        if self.price is not None:
            def usual(w):
                n, start = self.priced[t + 1] - self.priced[max(t + 1 - w, 0)], max(t + 1 - w, 0)
                return np.where(n > 0, (self.prices[t + 1] - self.prices[start]) / np.maximum(n, 1), np.nan)
            columns += [(self.now[t] / usual(year))[who], (usual(4) / usual(year))[who], np.log1p(self.now[t][who])]
        columns = np.stack(columns, 1)
        return np.concatenate([np.hstack([columns, np.stack(self.season(t, who, h, size), 1)]) for h in ahead]).astype(np.float32), size

    def season(self, t, who, h, size):
        """The same weeks of one and two years ago, next to what was usual just before this moment in those years."""
        columns = [np.full(len(who), h), np.full(len(who), self.week(t + h))]
        for back in (self.year, 2 * self.year):
            a, b, then = t + h - back - 1, t + h - back + 2, t - back + 1
            if a < 0 or then < QUARTER:
                columns += [np.full(len(who), np.nan)] * (2 + len(self.groups))
                continue
            n, k = self.count[b] - self.count[a], self.count[then] - self.count[then - QUARTER]
            here = np.where(n > 0, (self.sums[b] - self.sums[a]) / np.maximum(n, 1), np.nan)
            before = np.where(k > 0, (self.sums[then] - self.sums[then - QUARTER]) / np.maximum(k, 1), np.nan)
            columns += [here[who] / size, np.where(before > 0, here / np.maximum(before, 1e-9), np.nan)[who]]
            for g, code in self.groups.items():
                total = self.totals[g]
                here, before = (total[b] - total[a]) / 3, (total[then] - total[then - QUARTER]) / QUARTER
                columns.append(np.where(before > 0, here / np.maximum(before, 1e-9), np.nan)[code[who]])
        return columns


def examples(seen, until, ahead, every=2, back=110, rows=400_000, seed=0, least=20):
    """Earlier steps of which the outcome is known at `until`, or a random part of them: what could be seen, what came, and the size."""
    rng, X, y, size = np.random.default_rng(seed), [], [], []
    steps = np.arange(until - ahead, max(until - ahead - back, least), -every)
    share = rows / max(sum(len(seen.alive(t)) * ahead for t in steps), 1)
    for t in steps:
        alive = seen.alive(t)
        for h in range(1, ahead + 1):
            who = alive[rng.random(len(alive)) < share] if share < 1 else alive
            who = who[~np.isnan(seen.Y[t + h][who])]
            x, s = seen.at(t, who, [h])
            X.append(x), y.append(seen.Y[t + h][who] / s), size.append(s)
    return np.concatenate(X), np.concatenate(y), np.concatenate(size)


def learn(examples, rounds=300, power=1., **more):
    """`power` says how much a large series counts: 1 is by its size, .5 by the square root of it."""
    X, y, size = examples
    return lgb.train({**USUAL, "seed": 0, **more}, lgb.Dataset(X, y, weight=size ** power), rounds)


def tell(model, seen, t, ahead):
    who, out = seen.alive(t), np.zeros((ahead, seen.series))
    x, size = seen.at(t, who, range(1, ahead + 1))
    out[:, who] = np.maximum(model.predict(x, num_threads=THREADS).reshape(ahead, -1), 0) * size
    return out
