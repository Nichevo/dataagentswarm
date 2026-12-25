"""A made-up company with a forecast for the next five years, and what really happens in them.

The company knows five years of sales, for each item in each store and week. It has a forecast of the next five years, for each product group and year, for all stores
together. It also kept the forecasts of earlier years. What it does not know:

    items       about one in six is replaced each year. In the fifth year, most of what is sold is something that nobody has heard of yet
    groups      two new product groups start, in the second and in the fourth year. There are no items for them, only the yearly numbers
    stores      some get more items every year, some do not. A few new ones open
    materials   the newest items need other materials than the oldest ones, and a new group needs a few that were never bought before

A year has 52 weeks here, and its months have 4, 4 and 5 weeks.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

W, PAST, AHEAD = 52, 5, 5                       # weeks in a year, years known, years to come
YEARS = PAST + AHEAD
MONTH = np.repeat(np.arange(12), [4, 4, 5] * 4)                # the month of each week of a year
FIRST = 2021                                    # the first year
GROUPS, NEW_AT = 9, (6.2, 8.2)                  # product groups there are now, and when the new ones start, in years from the beginning
MATERIALS = 60


@dataclass
class Company:
    sales: np.ndarray                           # items x stores x weeks, for all ten years. What comes after PAST years is only there to mark a forecast
    items: pd.DataFrame                         # item, group, start and end in weeks
    stores: pd.DataFrame                        # store, and the week in which it opens
    groups: list
    forecasts: pd.DataFrame                     # made (the last year that was known), year, group, units
    recipes: np.ndarray                         # items x materials: how much one piece needs
    loss: np.ndarray                            # how much of the materials is lost while a group is made
    like: dict                                  # for each new group, the group that it is really most like. Only a person could know that
    used: np.ndarray                            # years x materials, what was really used

    @property
    def today(self):
        return PAST * W

    def known_items(self):
        return np.flatnonzero(self.items.start < self.today)

    def known_stores(self):
        """Those that are open, and those that will open within two years. Nobody has decided anything about later ones."""
        return np.flatnonzero(self.stores.opens < self.today + 2 * W)


def make(seed, stores=40):
    rng = np.random.default_rng(seed)
    weeks, n_groups = YEARS * W, GROUPS + len(NEW_AT)
    t, year = np.arange(weeks), np.arange(weeks) // W
    names = [f"G{k + 1}" for k in range(n_groups)]
    begins = np.r_[np.full(GROUPS - 1, -99.), rng.uniform(1., 1.6), NEW_AT]                             # one of the groups of today was new in the second year, so there is something to learn from

    # items: each group has a number of places, and an item that ends is mostly replaced
    rows = []
    for g in range(n_groups):
        places, since = int(rng.integers(10, 26)), int(max(begins[g], -4) * W)
        life = lambda: int(26 + rng.weibull(1.6) * 5.2 * W)
        for _ in range(places):
            start = since + int(rng.integers(0, 40)) if begins[g] > 0 else -int(rng.integers(0, 4 * W))
            end = start + max(life(), 60)
            while start < weeks:
                if end > 0:
                    rows.append((g, start, end))
                start, end = (end - int(rng.integers(0, 20)) if rng.random() < .92 else end + int(rng.integers(10, 60))), end + max(life(), 60)
            if rng.random() < .45:              # the group gets a place more, at some time
                start = int(rng.integers(max(since, 0), weeks))
                rows.append((g, start, start + max(life(), 60)))
    items = pd.DataFrame(sorted(rows, key=lambda r: r[1]), columns=["group", "start", "end"])
    items.insert(0, "item", [f"{1001 + k}" for k in range(len(items))])
    n = len(items)
    appeal, start, end, group = rng.lognormal(0, .7, n), items.start.to_numpy(), items.end.to_numpy(), items.group.to_numpy()
    life = np.clip((t[None] - start[:, None]) / rng.integers(12, 30, n)[:, None], 0, 1) ** .7 * np.clip((end[:, None] - t[None]) / 26, 0, 1)          # it gets going, and fades out

    # stores: how large they are, how much of the range they have, and how that grows
    size, opens = rng.lognormal(0, .5, stores), np.full(stores, -999)
    opens[-6:] = np.sort(rng.integers(int(2.5 * W), int(9.5 * W), 6))
    has, grows = rng.uniform(.35, .85, stores), np.where(rng.random(stores) < .45, rng.uniform(.04, .11, stores), rng.uniform(0, .015, stores))
    wish = rng.random((n, stores)) - .12 * np.log(appeal)[:, None]                                       # what sells well is in more stores
    share = np.clip(has[:, None] + grows[:, None] * t[None] / W, 0, 1.05)                                 # stores x weeks
    open_ = np.clip((t[None] - opens[:, None]) / 26, 0, 1)

    # what is sold: a store sells more of a group if it has more of it, but not in proportion
    growth, level = rng.normal(.025, .05, n_groups), rng.lognormal(0, .5, n_groups) * 9000
    drift = np.cumsum(np.r_[np.zeros(n_groups)[None], rng.normal(0, .045, (YEARS, n_groups))], axis=0)
    trend = np.stack([growth[g] * t / W + np.interp(t / W, np.arange(YEARS + 1), drift[:, g]) for g in range(n_groups)])
    ramp = np.clip((t[None] / W - begins[:, None]) / 1.4, 0, 1) ** .8
    a, b, turn, taste = rng.uniform(0, .35, n_groups), rng.uniform(0, .5, n_groups), rng.uniform(0, 2 * np.pi, n_groups), rng.lognormal(0, .25, (n_groups, stores))
    like = {g: int(rng.integers(0, GROUPS - 1)) for g in range(GROUPS, n_groups)}                         # a new group is a bit like one that is there: its season, the stores that sell it, and its materials
    for g, k in like.items():
        a[g], b[g], turn[g], taste[g] = a[k] * rng.uniform(.7, 1.3), b[k] * rng.uniform(.7, 1.3), turn[k] + rng.normal(0, .3), taste[k] * rng.lognormal(0, .12, stores)
    week = t % W
    season = 1 + a[:, None] * np.sin(2 * np.pi * week / W + turn[:, None]) + b[:, None] * np.exp(-((week - 50) / 2.5) ** 2)
    sales = np.zeros((n, stores, weeks), np.float32)
    for g in range(n_groups):
        who = np.flatnonzero(group == g)
        there = (wish[who][:, :, None] < share[None]) * (appeal[who, None] * life[who])[:, None, :]       # items x stores x weeks
        whole = there.sum(axis=0)
        usual = appeal[who].sum() / len(who) * 14
        pull = np.sqrt(whole / usual) * size[:, None] * taste[g][:, None] * open_
        mean = there / np.maximum(whole, 1e-9)[None] * pull[None] * (level[g] / size.sum() * np.exp(trend[g]) * season[g] * ramp[g])[None, None]
        sales[who] = rng.poisson(mean * rng.gamma(12, 1 / 12, mean.shape))

    # the forecasts of the company: a bit too high, more so further ahead, and far too high for a group that has yet to start
    real = np.stack([[sales[group == g][:, :, year == y].sum() for g in range(n_groups)] for y in range(YEARS)])
    lean, rows = rng.normal(.015, .02, n_groups), []
    for made in range(PAST + 1):
        path = np.cumsum(rng.normal(0, .055, (AHEAD, n_groups)), axis=0)
        early, wild = begins > made, rng.normal(.2, .18, n_groups)
        for h in range(1, AHEAD + 1):
            y = made + h - 1
            if y < YEARS:
                said = real[y] * np.exp(lean * h + path[h - 1] + np.where(early, wild, 0))
                rows += [(FIRST + made - 1, FIRST + y, names[g], round(said[g], -2)) for g in range(n_groups) if real[y, g] > 0 and begins[g] < made + 5]
    forecasts = pd.DataFrame(rows, columns=["made", "year", "group", "units"])

    # recipes: a group has a few materials that nearly all of its items need, and each item has some of its own. The newest items use newer ones, and one is for everything
    ordinary, base, palette = np.arange(1, MATERIALS - 6), np.zeros((n_groups, MATERIALS)), np.zeros((n_groups, MATERIALS))
    for g in range(n_groups):
        base[g, rng.choice(ordinary, 3, replace=False)] = rng.lognormal(-1, .4, 3)
        palette[g, rng.choice(ordinary, 10, replace=False)] = rng.uniform(.3, 1, 10)
        if g in like:
            k, own = like[g], MATERIALS - 6 + 3 * (g - GROUPS)
            keeps = rng.random(MATERIALS) < .7
            base[g] = base[k] * keeps
            palette[g] = np.maximum(palette[k] * keeps, palette[g] * (rng.random(MATERIALS) < .3))
            base[g, own], palette[g, own + 1:own + 3] = rng.lognormal(-1, .4), 1                          # never bought before
    modern = rng.uniform(0, 1, MATERIALS)       # 1 is a material that is used more and more
    recipes = np.zeros((n, MATERIALS))
    for i in range(n):
        recipes[i] = base[group[i]] * (rng.random(MATERIALS) < .9) * rng.lognormal(0, .2, MATERIALS)
        chance = palette[group[i]] * np.exp(1.6 * (modern - .5) * start[i] / W / 5)
        k = min(int(rng.integers(1, 5)), (chance > 0).sum())
        recipes[i, rng.choice(MATERIALS, k, replace=False, p=chance / chance.sum())] += rng.lognormal(-1.6, .5, k)
    recipes[:, 0] = rng.lognormal(-2.5, .2, n)
    loss = rng.uniform(.02, .08, n_groups)
    used = np.stack([(sales[:, :, year == y].sum(axis=(1, 2)) / (1 - loss[group])) @ recipes for y in range(YEARS)]) * rng.normal(1, .01, (YEARS, MATERIALS))
    items["group"] = [names[g] for g in group]
    return Company(sales, items, pd.DataFrame(dict(store=[f"S{k + 1}" for k in range(stores)], opens=opens)), names, forecasts, recipes, loss, {names[g]: names[k] for g, k in like.items()}, used)


if __name__ == "__main__":
    import sys
    c = make(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
    year = np.arange(YEARS * W) // W
    by = lambda who: np.array([c.sales[who][:, :, year == y].sum() for y in range(YEARS)])
    old = c.known_items()
    print(len(c.items), "items,", len(old), "of them known today,", (c.items.start.iloc[old] < c.today).sum(), "|", c.sales.nbytes // 2 ** 20, "MB")
    print("units a year      ", *(f"{x / 1e6:6.2f}" for x in by(np.arange(len(c.items)))), "million")
    alive = [((c.items.start < (y + 1) * W) & (c.items.end > y * W)).sum() for y in range(YEARS)]
    print("items on sale     ", *(f"{x:6}" for x in alive))
    print("from items of today", *(f"{x:6.0%}" for x in by(old) / by(np.arange(len(c.items)))))
    print("from today's stores", *(f"{c.sales[:, c.stores.opens < c.today][:, :, year == y].sum() / c.sales[:, :, year == y].sum():6.0%}" for y in range(YEARS)))
    listed = np.array([(c.sales[:, :, year == y].sum(axis=2) > 0).sum(axis=0) for y in range(YEARS)])
    print("items in a store  ", *(f"{x:6.0f}" for x in listed.mean(axis=1)), "| most and least growth", (listed[-1] / np.maximum(listed[4], 1)).round(1)[[np.argmax(listed[-1] / np.maximum(listed[4], 1)), np.argmin(listed[-1])]])
    f = c.forecasts[c.forecasts.made == FIRST + PAST - 1].pivot(index="year", columns="group", values="units")
    real = np.stack([[c.sales[c.items.group == g][:, :, year == y].sum() for g in f.columns] for y in range(PAST, YEARS)])
    print((f / real - 1).round(2).to_string())
