"""Which features help? A small agent that tries them on earlier weeks, and keeps only what earns its place.

    1  how far off is the model now, on three earlier stretches with the rest hidden?
    2  add each new family alone. Drop those that do not help on average
    3  take the best one, add the next best, and so on. A family stays if it makes the forecast at least half a percent better, and better on two of the three stretches

It never takes away what is there. An earlier version did, if the forecast did not get worse without it. On later weeks that made the supermarkets 4% worse.
"""
import json

import lightgbm
import numpy as np

from features import NEW, NOW, Features
from sharing import BACK, KINDS, MODEL, ROUNDS

EXAMPLES, BETTER = 60_000, .005
QUICK = dict(learning_rate=.16, rounds=70)                     # for trying. The marks are for the model as the brains use it


class Stretch:
    """One moment in the past: what could be seen, and what came."""

    def __init__(self, case, back, seed=0, examples=EXAMPLES):
        """`back` is how many stretches before the end of the file."""
        end = len(case.y) - (back + 1) * case.ahead
        y, self.ahead = case.y[:end], case.ahead
        dates = case.y.index[end:end + case.ahead]
        begun = y.columns[y.notna().any()]
        at = case.y.columns.get_indexer(begun)
        seen = Features(y[begun], dates, {k: np.unique(g[at], return_inverse=True)[1] for k, g in case.groups.items()}, {k: x[begun][:end + case.ahead] for k, x in case.known.items()}, {k: x[begun][:end] for k, x in case.others.items()})
        rng, w, steps = np.random.default_rng(seed), seen.week, end
        want = 3 * examples
        i, h = rng.integers(0, seen.things, want), rng.integers(1, case.ahead + 1, want)
        t = steps - 1 - h - rng.integers(0, max(min(BACK * w, steps - case.ahead - 8 * w), 1), want)
        fine = (t >= 8 * w) & (t > seen.first[i])
        t, i, h = t[fine], i[fine], h[fine]
        fine = np.flatnonzero((t - seen.last[t, i] < 52 * w) & ~np.isnan(seen.y[t + h, i]))[:examples]
        t, i, h = t[fine], i[fine], h[fine]
        self.x, size = seen.by_family(t, i, h)
        self.weight, self.answer = size, np.maximum(seen.y[t + h, i], 0) / size
        real = case.y[begun].to_numpy()[end:end + case.ahead]
        awake = np.flatnonzero(steps - 1 - seen.last[-1] < 52 * w)
        k, j = np.nonzero(~np.isnan(real[:, awake]))
        self.ask, self.size = seen.by_family(np.full(len(k), steps - 1), awake[j], k + 1)
        self.real, self.total = real[k, awake[j]], np.nansum(real)
        self.asleep = self.total - self.real.sum()              # sold by things that nobody expected to wake up

    def off(self, families, seed=0, learning_rate=MODEL["learning_rate"], rounds=ROUNDS):
        """How far off is a model that sees only these families? The sum of all misses as a share of all sales."""
        use = [f for f in ("always", *families) if f in self.x]
        x, ask = np.hstack([self.x[f] for f in use]), np.hstack([self.ask[f] for f in use])
        learn = lightgbm.Dataset(x, self.answer, weight=self.weight, params=dict(max_bin=MODEL["max_bin"], verbose=-1, num_threads=1), free_raw_data=False)
        said = np.mean([np.maximum(lightgbm.train({**MODEL, **kind, "seed": seed, "learning_rate": learning_rate}, learn, rounds).predict(ask, num_threads=1), 0) for kind in KINDS.values()], axis=0) * self.size
        return float((np.abs(said - self.real).sum() + self.asleep) / self.total)


class Finder:
    def __init__(self, stretches, store=None):
        """`store` is a file that keeps every try, so that nothing has to be tried twice."""
        self.stretches, self.store, self.there = stretches, store, [f for f in (*NOW, *NEW) if f in stretches[0].x]
        self.known = {tuple(k.split("|")): np.array(v) for k, v in json.loads(store.read_text()).items()} if store and store.exists() else {}

    def off(self, families):
        key = tuple(f for f in self.there if f in families)
        if key not in self.known:
            self.known[key] = np.array([s.off(key, **QUICK) for s in self.stretches])
            if self.store:
                self.store.write_text(json.dumps({"|".join(k): v.tolist() for k, v in self.known.items()}))
        return self.known[key]

    def gain(self, families, than):
        """How much better, for each stretch, as a share of the miss."""
        return 1 - self.off(families) / self.off(than)

    def find(self):
        now = [f for f in NOW if f in self.there]
        alone = {f: self.gain([*now, f], now) for f in self.there if f in NEW}
        without = {f: -self.gain([k for k in now if k != f], now) for f in now}
        keep, steps = list(now), []
        for f in sorted((f for f in alone if alone[f].mean() > 0), key=lambda f: -alone[f].mean()):
            g = self.gain([*keep, f], keep)
            stays = bool(g.mean() >= BETTER and (g > 0).sum() >= len(g) - 1)
            steps.append((f, float(g.mean()), stays))
            keep += [f] if stays else []
        return keep, alone, without, steps
