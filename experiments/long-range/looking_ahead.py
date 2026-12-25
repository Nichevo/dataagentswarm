"""Takes a yearly forecast for whole groups down to every store, item, week and raw material, also if a part of the items does not exist yet.

It only uses what a company has today: past sales, lists of items and stores, recipes, the new forecast and the ones of earlier years. Everything else it learns from
the past, by going back to the end of each earlier year and looking at what came after it:

    the record      how far off were earlier forecasts, one year ahead, two years ahead and so on? Were they always too high?
    newcomers       how much of what was sold k years later came from things that did not exist yet?
    the range       which stores get more and more items, and what did that do to their sales?
    the season      the shape of the year. The years are joined up smoothly, so there is no jump on the first of January
    futures         a few hundred of them, each with other totals, other survivors and other newcomers. A newcomer is a copy of an item that really came in the last years

A person can give directions, one line each. Whatever is left out, they work out by themselves, and `assumed` says what that was.
"""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

W = 52
RECENT = 13                                     # weeks that say how much something sells now
LAUNCHES = 3                                    # years back in which newcomers are looked for, to copy
FUTURES = 400
HOLD = .02                                      # how close the first weeks stay to where the last year ended
FLAT = .05                                      # how much a level would rather stay the same than keep going
UNKNOWN = .3                                    # how far off a number for a new group can easily be, on top of everything else
LEARNED = 4                                     # a group's own record counts for half if it has this many numbers


@dataclass
class Known:
    """What the company has today. Nothing in here is about what will really happen."""
    sales: np.ndarray                           # items x stores x weeks
    group: np.ndarray                           # of each item
    groups: list
    opens: np.ndarray                           # of each store: the week, which can be later than today
    forecast: np.ndarray                        # years to come x groups. NaN if there is none
    earlier: np.ndarray                         # made x year x groups. Row m was made when m years were known, and column y is the y-th year
    recipes: np.ndarray                         # items x materials
    used: np.ndarray                            # years x materials
    first: int = 2021


@dataclass
class Directions:
    """All of it can be left out."""
    sells_like: dict = field(default_factory=dict)              # new group: a group that it will sell like, through the year and over the stores
    made_like: dict = field(default_factory=dict)               # new group: a group that needs about the same materials
    needs: dict = field(default_factory=dict)                   # new group: how much one piece needs of its main materials, as {material: quantity}
    more_items: dict = field(default_factory=dict)              # store: how many times as many items it will have, for each year to come
    keep_totals: bool = False                                   # the yearly numbers are a decision and not a guess, so nothing is put right


def by_year(x):
    return x.reshape(*x.shape[:-1], -1, W).sum(axis=-1)


def smooth(years, season, before=None, flat=None):
    """A level for each week that moves as evenly as it can, so that level times season adds up to each yearly number. `before` are the weeks just before the first one."""
    n, m0 = len(season), 0 if before is None else len(before) // 4
    m = m0 + n // 4                                                                 # one level for every four weeks is enough
    bend, step, hold = np.diff(np.eye(m), 2, axis=0), np.diff(np.eye(m), 1, axis=0), np.eye(m)[:m0]
    add = np.zeros((len(years), m))
    for y in range(len(years)):
        np.add.at(add[y], m0 + np.arange(y * W, (y + 1) * W) // 4, season[y * W:(y + 1) * W])
    q = bend.T @ bend + HOLD * hold.T @ hold + (FLAT if flat is None else flat) * step.T @ step + 1e-9 * np.eye(m)
    right = HOLD * hold.T @ before.reshape(-1, 4).mean(axis=1) if m0 else np.zeros(m)
    level = np.linalg.solve(np.block([[q, add.T], [add, -1e-12 * np.eye(len(years))]]), np.r_[right, years])[:m][m0:]
    return np.repeat(np.maximum(level, 0), 4)


class LookingAhead:
    def __init__(self, known, directions=None, record=True, newcomers=True, ranges=True, joined=True):
        self.k, self.say, self.use = known, directions or Directions(), dict(record=record, newcomers=newcomers, ranges=ranges, joined=joined)
        k = known
        self.items, self.stores, weeks = k.sales.shape
        self.past, self.ahead, self.n = weeks // W, len(k.forecast), len(k.groups)
        self.year = by_year(k.sales).astype(float)                                  # items x stores x years
        in_group = lambda x: np.stack([x[k.group == g].sum(axis=0) for g in range(self.n)])
        self.group_store_year, self.group_week = in_group(self.year), in_group(k.sales.sum(axis=1).astype(float))
        self.begun = np.where((some := k.sales.any(axis=1)).any(axis=1), some.argmax(axis=1), weeks)
        self.gone = weeks - some[:, ::-1].argmax(axis=1)                            # the week after the last sale
        self.new = self.group_week.sum(axis=1) == 0                                 # groups without a single item
        self.assumed = []
        self.totals = self.put_right() if record and not self.say.keep_totals else k.forecast.copy()

    # The record of earlier forecasts

    def put_right(self):
        """How far off were they, for each year further ahead? They are only put right if that would have helped before."""
        k, rows = self.k, []
        real = self.group_store_year.sum(axis=1)                                    # groups x years
        for m in range(k.earlier.shape[0]):
            for y in range(m, self.past):
                for g in range(self.n):
                    if real[g, y] > 0 and k.earlier[m, y, g] > 0:
                        early = real[g, :m].sum() == 0
                        whole = real[g, y] if y + 1 >= self.past or real[g, max(y - 1, 0)] > 0 else np.nan          # the first year of a group is not a whole one, but the forecast knew that too
                        rows.append((m, y - m + 1, g, early, np.log(k.earlier[m, y, g] / (whole if whole == whole else real[g, y]))))
        rec = pd.DataFrame(rows, columns=["made", "h", "group", "early", "off"])
        run = rec[~rec.early]
        slope = lambda r: (r.off * r.h).sum() / max((r.h ** 2).sum(), 1e-9)          # how much too high for each year ahead
        ways = {"as they are": lambda r: np.zeros(self.n), "all alike": lambda r: np.full(self.n, slope(r)),
                "each group": lambda r: np.array([(lambda q: slope(r) + len(q) / (len(q) + LEARNED) * (slope(q) - slope(r)))(r[r.group == g]) if (r.group == g).any() else slope(r) for g in range(self.n)])}
        marks = {}
        for name, way in ways.items():                                              # leave out what was made in one year, and learn from the others
            miss = [np.abs(r.off - way(run[run.made != m])[r.group] * r.h) for m in run.made.unique() for r in [run[run.made == m]]]
            marks[name] = np.concatenate(miss).mean()
        self.way = min(marks, key=lambda w: marks[w] * (1 if w == "as they are" else 1.03))
        self.lean = ways[self.way](run)
        rest = run.assign(off=run.off - self.lean[run.group] * run.h)
        together = rest.groupby(["made", "h"]).off.mean()
        self.spread = float(np.sqrt((rest.off ** 2 / rest.h).mean()))                # for one year ahead. It grows with the root of the years
        self.common = float(min(np.sqrt((together ** 2 / together.index.get_level_values("h")).mean()), .8 * self.spread))
        early = rec[rec.early]
        self.lean_new = 0.
        if len(early):                                                              # a group that had yet to start. There are few of them, so half of it is believed
            extra = (early.off - self.lean[early.group] * early.h).groupby(early.group).mean()
            self.lean_new = float(extra.sum() / (len(extra) + 1))
        h = np.arange(1, self.ahead + 1)[:, None]
        return self.k.forecast / np.exp(self.lean * h + np.where(self.new, self.lean_new, 0))

    # Items that come and go

    def turnover(self):
        """What share of a group's sales comes from items that are there today, for each year to come. Learned from the end of each earlier year."""
        share, rows = np.ones((self.ahead, self.n)), []
        if not self.use["newcomers"]:
            return share
        total = self.year.sum(axis=1)
        for c in range(1, self.past):
            for y in range(c, self.past):
                for g in np.flatnonzero(self.group_week[:, :c * W].sum(axis=1) > 0):
                    who = self.k.group == g
                    rows.append((y - c + 1, g, total[who & (self.begun < c * W), y].sum() / total[who, y].sum()))
        rows = pd.DataFrame(rows, columns=["h", "group", "share"])
        rows["gone"] = -np.log(rows.share.clip(.02, .995))
        mean = rows.groupby("h").gone.mean()
        n = rows.groupby("h").size()
        power, start = np.polyfit(np.log(mean.index), np.log(mean), 1, w=np.sqrt(n)) if len(mean) > 1 else (1.2, np.log(mean.iloc[0]))
        usual = lambda h: np.exp(start + power * np.log(h))
        rows["ratio"] = rows.gone / usual(rows.h)
        own = rows.groupby("group").ratio.agg(["mean", "size"]).reindex(range(self.n))
        ratio = (1 + (own["mean"] - 1) * own["size"] / (own["size"] + LEARNED)).fillna(1).to_numpy()
        self.turn_spread = float(np.log(rows.ratio.clip(.1)).std())
        h = np.arange(1, self.ahead + 1)
        share = np.exp(-usual(h)[:, None] * ratio)
        share[:, self.new] = 0
        # how many newcomers there are, next to the items of today
        count = [(y - c + 1, ((self.begun >= c * W) & (total[:, y] > 0)).sum() / max(((self.begun < c * W) & (self.gone > c * W - RECENT)).sum(), 1)) for c in range(1, self.past) for y in range(c, self.past)]
        count = pd.DataFrame(count, columns=["h", "n"]).groupby("h").n.mean()
        self.many = np.polyval(np.polyfit(np.r_[0, count.index], np.r_[0, count], 1), h)
        return share

    def survivors(self):
        """How much each item of today will still sell in each year to come, next to the others in its group."""
        weeks = self.k.sales.shape[-1]
        sells = self.k.sales.sum(axis=1).astype(float)
        now = sells[:, -RECENT:].sum(axis=1)
        keep = np.ones((self.ahead, self.items))
        if self.use["newcomers"]:
            age_now, on = (weeks - self.begun) / W, now > 0
            # the chance that an item is gone within a year, by its age. An item that was there from the first week on is older than it looks
            seen = [((c * W - self.begun[i]) / W, self.gone[i] < min((c + 1) * W, weeks) - 6) for c in range(1, self.past) for i in np.flatnonzero((self.begun < c * W) & (self.gone >= c * W))]
            seen = pd.DataFrame(seen, columns=["age", "gone"])
            bands = [0, 1, 2, 3, 99]
            chance = seen.groupby(pd.cut(seen.age, bands), observed=False).gone.agg(["sum", "size"])
            chance = ((chance["sum"] + 4 * seen.gone.mean()) / (chance["size"] + 4)).to_numpy()
            left = on.astype(float)
            for h in range(self.ahead):
                risk = chance[np.clip(np.digitize(age_now + h, bands) - 1, 0, 3)]
                keep[h], left = left * (1 - risk / 2), left * (1 - risk)
            fading = (before := sells[:, -39:-13].sum(axis=1) / 2) > 0
            fading &= now < .6 * before * self.group_week[self.k.group][:, -RECENT:].sum(axis=1) / np.maximum(self.group_week[self.k.group][:, -39:-13].sum(axis=1) / 2, 1)
            keep[:, fading] *= np.array([.35, .1, .05, .05, .05])[:self.ahead, None]
            self.chance = chance
        size = now * keep
        return size / np.maximum(np.stack([np.bincount(self.k.group, row, self.n) for row in size]), 1e-9)[:, self.k.group]

    # Stores and what they have on the shelf

    def shares_of_stores(self):
        """How the sales of each group are shared out over the stores in each year to come, and which part of the range each store has."""
        k, h = self.k, np.arange(1, self.ahead + 1)
        there = np.stack([(self.year[k.group == g] > 0).sum(axis=0) for g in range(self.n)])                                                     # groups x stores x years
        on = np.stack([(self.year[k.group == g].sum(axis=1) > 0).sum(axis=0) for g in range(self.n)])
        part = there.sum(axis=0) / np.maximum(on.sum(axis=0), 1)                                                                             # stores x years
        open_from = np.maximum(np.ceil(k.opens / W), 0).astype(int)                                                                          # the first whole year
        sold = self.group_store_year / np.maximum(self.group_store_year.sum(axis=1, keepdims=True), 1e-9)
        # a store that has more of a range sells more, but not in proportion. How much more is learned from the stores themselves
        x, y = [], []
        for s in range(self.stores):
            for a in range(open_from[s], self.past - 1):
                x.append(np.log(max(part[s, a + 1], .01) / max(part[s, a], .01)))
                y.append(np.log(max(self.group_store_year[:, s, a + 1].sum(), 1) / max(self.group_store_year[:, s, a].sum(), 1)))
        x, y = np.array(x) - np.mean(x), np.array(y) - np.mean(y)
        self.pull = float(np.clip((x * y).sum() / max((x ** 2).sum(), 1e-9), 0, 1))
        now, parts = sold[:, :, -1].copy(), np.repeat(part[:, -1:], self.ahead, axis=1)
        old = open_from < self.past
        if self.use["ranges"]:
            for s in np.flatnonzero(old):
                years = np.arange(open_from[s], self.past)
                steep = np.polyfit(years, part[s, years], 1)[0] * len(years) / (len(years) + 1.5) if len(years) > 1 else 0
                parts[s] = np.clip(part[s, -1] + max(steep, 0) * np.cumsum(.93 ** h), 0, 1)
        for s, times in self.say.more_items.items():
            parts[s] = np.clip(part[s, -1] * np.asarray(times), 0, 1)
        usual_part = np.median(part[old, -1])
        out = np.repeat(now[None], self.ahead, axis=0)
        for year in range(self.ahead):
            more = np.where(old, parts[:, year] / np.maximum(part[:, -1], .01), 1) ** self.pull
            out[year] = now * more
            for s in np.flatnonzero(~old):                                          # a store that is new, or will open: like half of the stores are, after a slow first half year
                open_for = np.clip((self.past + year + 1) - k.opens[s] / W, 0, 1.25) - .15
                out[year][:, s] = np.median(now[:, old], axis=1) * np.clip(open_for, 0, 1)
                parts[s, year] = usual_part
        for g in np.flatnonzero(self.new):                                          # nobody has sold it yet
            out[:, g] = out[:, k.groups.index(self.say.sells_like[k.groups[g]])] if k.groups[g] in self.say.sells_like else out[:, ~self.new].mean(axis=1)
        self.parts = parts
        return out / np.maximum(out.sum(axis=2, keepdims=True), 1e-9)

    # The year

    def season(self):
        """How much each week of the year differs from the average week, for each group."""
        shape, weight = np.ones((self.n, W)), np.zeros(self.n)
        weeks = self.group_week.reshape(self.n, self.past, W)
        for g in np.flatnonzero(~self.new):
            whole = [y for y in range(self.past) if (weeks[g, y] > 0).all() and (y == 0 or (weeks[g, y - 1] > 0).all())] or [self.past - 1]
            level = np.repeat(weeks[g, whole].mean(axis=1), W)                          # without this the growth within a year would count as a part of the season
            if self.use["joined"] and len(whole) > 1 and len(whole) == whole[-1] - whole[0] + 1:
                level = smooth(weeks[g, whole].sum(axis=1), np.ones(len(level)))
            line = (weeks[g, whole].ravel() / np.maximum(level, 1e-9)).reshape(-1, W)
            shape[g], weight[g] = line.mean(axis=0), len(whole)
        everything = np.average(shape[~self.new], axis=0, weights=self.group_week[~self.new].sum(axis=1))
        for g in range(self.n):
            if self.new[g]:
                like = self.say.sells_like.get(self.k.groups[g])
                shape[g] = shape[self.k.groups.index(like)] if like else everything
            else:
                shape[g] = (weight[g] * shape[g] + .5 * everything) / (weight[g] + .5)
        return shape / shape.mean(axis=1, keepdims=True)

    def into_weeks(self, totals):
        """Yearly numbers as weeks. Each year still adds up, but the level moves smoothly from one year to the next."""
        shape, out, n = self.season(), np.zeros((self.n, self.ahead * W)), self.ahead * W
        for g in range(self.n):
            season = np.tile(shape[g], self.ahead)
            want = np.nan_to_num(totals[:, g])
            if not self.use["joined"]:
                out[g] = season * np.repeat(want / W, W)
                continue
            if self.new[g]:                                                         # it starts somewhere in its first year. The second year says about where
                first = int(np.argmax(want > 0))
                climb = lambda start: np.clip((np.arange(n) - start) / W, 0, 1)      # it takes about a year to get going
                part = lambda start: (x := by_year(season * climb(start)))[first] / x[first + 1]
                aim = want[first] / max(want[first + 1], 1) if first + 1 < self.ahead else None
                start = min(range(first * W, (first + 1) * W - 2, 2), key=lambda s: abs(part(s) - aim)) if aim is not None else first * W + W // 4
                season = season * climb(start)
            before = None if self.new[g] else self.group_week[g, -W:] / shape[g]
            x = season * smooth(want, season, before, .05 if self.new[g] else FLAT)
            have = by_year(x)
            out[g] = x * np.repeat(want / np.maximum(have, 1e-9), W)
        return out

    # All of it

    def share_out(self, totals=None):
        """Units for each year. `items`: years x items x stores, for the items of today. `newcomers`: years x groups x stores, for all that do not exist yet."""
        totals = np.nan_to_num(self.totals if totals is None else totals)
        self.old, self.size, self.store = self.turnover(), self.survivors(), self.shares_of_stores()
        listed = self.k.sales[:, :, -RECENT:].any(axis=2)
        items, new = np.zeros((self.ahead, self.items, self.stores)), np.zeros((self.ahead, self.n, self.stores))
        for y in range(self.ahead):
            for g in range(self.n):
                want = totals[y, g] * self.store[y, g]
                who = np.flatnonzero((self.k.group == g) & (self.size[y] > 0))
                if not len(who):
                    new[y, g] = want
                    continue
                had = listed[who].mean(axis=0)                                      # a store that gets more items also gets some that it does not have today
                more = np.clip((self.parts[:, y] - self.parts[:, 0]) / np.maximum(1 - self.parts[:, 0], .05), 0, 1) if self.use["ranges"] else 0
                x = self.size[y, who][:, None] * np.where(listed[who], 1, more) + 1e-12
                a, rows, columns = x, totals[y, g] * self.old[y, g] * self.size[y, who], None
                part = np.where(had > 0, self.old[y, g], 0)
                columns = want * part * self.old[y, g] / max((self.store[y, g] * part).sum(), 1e-9)
                for _ in range(30):                                                 # until it adds up both ways
                    a = a * (rows / np.maximum(a.sum(axis=1), 1e-12))[:, None]
                    a = a * (columns / np.maximum(a.sum(axis=0), 1e-12))[None]
                items[y, who], new[y, g] = a, want - columns
        return items, new

    def materials(self, seed=0, futures=FUTURES, check=True):
        """How much of each raw material each year needs: futures x years x materials."""
        k, rng, h = self.k, np.random.default_rng(seed), np.arange(1, self.ahead + 1)
        items, new = self.share_out()
        totals = np.nan_to_num(self.totals)
        lost = self.losses()
        spread, common = (self.spread, self.common) if hasattr(self, "spread") else (.05, .02)
        launched = lambda g: np.flatnonzero((k.group == g) & (self.begun >= max(1, (self.past - LAUNCHES) * W)))
        weight = lambda who: np.exp(-(self.past * W - self.begun[who]) / W / 1.5) * np.sqrt(self.year[who].sum(axis=(1, 2)))
        out = np.zeros((futures, self.ahead, k.recipes.shape[1]))
        old_mix = np.stack([self.size[y] for y in range(self.ahead)])
        running = np.flatnonzero(~self.new)
        for f in range(futures):
            walk = np.cumsum(rng.normal(0, np.sqrt(max(spread ** 2 - common ** 2, 1e-9)), (self.ahead, self.n)) + rng.normal(0, common, (self.ahead, 1)), axis=0)
            walk += np.where(self.new, rng.normal(0, UNKNOWN, self.n), 0)
            units = totals * np.exp(walk)
            turn = np.exp(rng.normal(0, getattr(self, "turn_spread", 0) * .6, self.n))
            for g in range(self.n):
                name, share = k.groups[g], self.old[:, g] ** turn[g]
                from_ = k.groups.index(self.say.made_like[name]) if name in self.say.made_like else int(rng.choice(running)) if self.new[g] else g
                pool = launched(from_)
                pool = pool if len(pool) >= 3 else np.flatnonzero(k.group == from_)
                p, recipe = weight(pool), k.recipes
                if name in self.say.needs:                                          # what a person knows comes first, and the rest is as for others
                    list_ = np.zeros(k.recipes.shape[1])
                    for material, quantity in self.say.needs[name].items():
                        list_[material] = quantity
                    recipe = np.where(k.recipes[pool].mean(axis=0) > np.quantile(k.recipes[pool].mean(axis=0), .9), 0, k.recipes) * .5 + list_ * rng.lognormal(0, UNKNOWN, len(list_))
                many = np.maximum(np.round(self.many * (k.group[self.size[0] > 0] == from_).sum()).astype(int), 1) if self.use["newcomers"] else np.ones(self.ahead, int)
                copies = rng.choice(pool, many.max(), p=p / p.sum())                # newcomers, in the order in which they come
                if name in self.say.made_like:                                      # like it, but not the same: some need what other groups need
                    copies = np.where(rng.random(len(copies)) < UNKNOWN, rng.choice(launched(int(rng.choice(running))), len(copies)), copies)
                worth = rng.lognormal(0, .6, many.max())
                stay = rng.random(self.items) < .5
                for y in range(self.ahead):
                    if share[y] > 0:
                        mix = old_mix[y] * (k.group == g) * np.where(stay, 1.5, .5)  # some of the items of today do better than others
                        out[f, y] += units[y, g] * share[y] * mix / max(mix.sum(), 1e-9) @ k.recipes / (1 - lost)
                    w = worth[:many[y]] / worth[:many[y]].sum()
                    out[f, y] += units[y, g] * (1 - share[y]) * w @ recipe[copies[:many[y]]] / (1 - lost)
        middle = np.median(out, axis=0)
        return np.maximum(middle + (out - middle) * self.wider()[:, None], 0) if check else out

    def wider(self):
        """Were the futures wide enough? They go back to the end of earlier years, with the forecast of that time, and count how often the truth was between low and high. It should be eight times out of ten."""
        k, far = self.k, []
        for m in range(2, self.past):
            who = self.begun < m * W
            forecast = k.earlier[m, m:self.past]
            then = Known(k.sales[who][:, :, :m * W], k.group[who], k.groups, k.opens, np.where(np.isnan(forecast), 0, forecast), k.earlier[:m], k.recipes[who], k.used[:m], k.first)
            out = LookingAhead(then, None if not self.say.keep_totals else Directions(keep_totals=True), **self.use).materials(futures=120, check=False)
            low, middle, high = np.quantile(out, [.1, .5, .9], axis=0)
            real = k.used[m:self.past]
            use = (real > 0) & (middle > .02 * middle.max())
            off = np.where(real > middle, (real - middle) / np.maximum(high - middle, 1e-9), (middle - real) / np.maximum(middle - low, 1e-9))
            far += [(h + 1, x) for h in range(len(real)) for x in off[h][use[h]]]
        if not far:
            return np.ones(self.ahead)
        far = pd.DataFrame(far, columns=["h", "off"])
        self.off_before = float((far.off <= 1).mean())
        each, times = far.groupby("h").off.quantile(.8), self.past - far.h.unique() - 1                  # one year ahead was seen more often than three
        each = (each * times + far.off.quantile(.8)) / (times + 1)
        return np.clip(np.maximum.accumulate(each.reindex(range(1, self.ahead + 1)).ffill().to_numpy()), .8, 3)

    def losses(self):
        """How much more was used than the recipes say, over the last years."""
        says = self.year.sum(axis=1).T @ self.k.recipes
        return float(1 - says[-3:].sum() / self.k.used[-3:].sum())


def production(weeks, cover=4, most=None):
    """How many pieces to make each week, with the same number in all weeks of a quarter, so that there are always `cover` weeks in stock. `most` is what can be made in a week.

    `weeks` is what is needed in each week. Returns the pieces for each week, and what cannot be made in time."""
    n = len(weeks)
    need = np.cumsum(weeks) + np.array([weeks[t + 1:t + 1 + cover].sum() if t + 1 < n else 0 for t in range(n)]) - weeks[:cover].sum()              # it starts with that many weeks in stock
    out, made = np.zeros(n), 0.
    for a in range(0, n, 13):
        out[a:a + 13] = max(((need[a:a + 13] - made) / np.arange(1, len(need[a:a + 13]) + 1)).max(), 0)
        made += out[a:a + 13].sum()
    if most is not None:                                        # what is too much for a quarter is made in the quarters before
        over = 0.
        for a in reversed(range(0, n, 13)):
            want = out[a] + over
            out[a:a + 13] = min(want, most)
            over = max(want - most, 0)
        return out, over * 13
    return out, 0.
