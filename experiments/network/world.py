"""Made-up companies with a whole network: suppliers in many countries, several plants, warehouses, stores and customers.

    materials       from suppliers in eight countries. Some come from two suppliers, and plants do not all use the same one
    plants          each makes mostly its own products. Some products are made in two plants, and a few mixes are made in one plant for all of them
    warehouses      get each product from the plant that makes it, or from both
    stores          get most products from their own warehouse. One family comes straight from the plant
    legs            every pair of places has its own ways: road on the same continent, sea between continents, and air on some of them only.
                    Each way on each leg takes a time of its own, is never quite on time, and has its own price

Everybody orders once a week, up to what covers the time that it takes plus some weeks. If too little is there, everybody gets a share.
If a place is nearly out of something and there is a plane, it flies.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

TODAY = pd.Timestamp("2026-06-01")                      # a Monday
START, PAST, AHEAD = 40, 104, 60                        # weeks. No file has the first ones
COUNTRIES = ("Astra", "Belmar", "Corvo", "Delta", "Estra", "Fjord", "Gala", "Hale")
CONTINENT = np.array([0, 0, 0, 1, 1, 2, 2, 2])


@dataclass
class Way:
    name: str
    days: float
    loose: float                                        # how much one trip differs from the next, as a share
    price: float                                        # for a kilo


class World:
    def __init__(self, seed, products=30, mixes=5, materials=24, suppliers=10, plants=3, warehouses=2, stores=10):
        rng = self.rng = np.random.default_rng([seed, 23])
        self.sizes = products, mixes, materials
        n = self.n = products + mixes + materials
        self.kind = np.repeat([0, 1, 2], self.sizes)
        s, p, w = suppliers, plants, warehouses
        self.suppliers, self.plants, self.warehouses, self.stores = np.split(np.arange(s + p + w + stores), [s, s + p, s + p + w])
        self.places = m = s + p + w + stores
        plant_land = rng.permutation([0, 1, 2])[:p]                                         # plants are far apart
        land = lambda c: rng.choice(np.flatnonzero(CONTINENT == c))
        market = rng.permutation(3)[:w]                                                     # the continents where it is sold
        self.country = np.array([*rng.integers(0, 8, s), *(land(c) for c in plant_land), *(land(c) for c in market), *(land(market[k % w]) for k in range(stores))])
        self.continent = CONTINENT[self.country]
        # What is made of what, and where
        self.family = np.sort(np.arange(products) % 5)
        recipe = np.zeros((n, n))
        a, b = products, products + mixes
        for i in range(products):
            own = b + (self.family[i] * 4 + np.arange(8)) % materials
            recipe[i, rng.choice(own, rng.integers(2, 4), replace=False)] = np.round(rng.uniform(.1, 2, 1), 2)
            if rng.random() < .5:
                recipe[i, a + rng.integers(0, mixes)] = np.round(rng.uniform(.05, .6), 2)
        for x in range(a, b):
            recipe[x, b + rng.choice(materials, 3, replace=False)] = np.round(rng.uniform(.1, .7, 3), 2)
        self.recipe = recipe
        self.home = plant_of = self.plants[np.concatenate([self.family % p, rng.integers(0, p, mixes)])]
        self.second = np.where(rng.random(products) < .35, self.plants[(self.family % p + 1 + rng.integers(0, p - 1, products)) % p], -1)
        self.makes = np.zeros((n, m), bool)
        self.makes[np.arange(b), plant_of] = True
        self.makes[np.flatnonzero(self.second >= 0), self.second[self.second >= 0]] = True
        # Ways, for each pair of places
        far = rng.uniform(.75, 1.3, (m, m))
        self.ways, air = {}, rng.random((m, m))
        for x in range(m):
            for y in range(m):
                same = self.continent[x] == self.continent[y]
                near = .35 if self.country[x] == self.country[y] else 1
                ways = [Way("road", 1 + 5 * far[x, y] * near, .25, .12 * far[x, y] * near)] if same else [Way("sea", 38 * far[x, y], .12, .10 * far[x, y])]
                if same and near == 1 and air[y, x] < .3:
                    ways.append(Way("rail", 1 + 11 * far[x, y], .2, .07 * far[x, y]))
                if air[x, y] < (.3 if same else .55) and 2 + 3 * far[x, y] < .7 * ways[0].days:
                    ways.append(Way("air", 2 + 3 * far[x, y], .3, 1.6 * far[x, y]))
                self.ways[x, y] = ways
        # Who gets what from whom: rows of (item, from, to, share)
        rows, ware = [], {c: w0 for c, w0 in zip(self.continent[self.warehouses], self.warehouses)}
        self.ware = np.array([ware[c] for c in self.continent[self.stores]])
        direct = self.family == rng.integers(0, 5)
        for i in range(products):
            made = np.flatnonzero(self.makes[i])
            for to in (self.stores if direct[i] else self.warehouses):
                first = made[np.argsort([self.ways[x, to][0].days for x in made])]
                split = [1.] if len(made) == 1 or rng.random() < .5 else [q := rng.choice([.5, .6, .7, .8]), 1 - q]
                rows += [(i, x, to, q) for x, q in zip(first, split)]
            if not direct[i]:
                rows += [(i, w0, to, 1.) for to, w0 in zip(self.stores, self.ware)]
        needs = (self.makes.T.astype(float) @ recipe) > 0                                  # places x parts
        for i in range(a, b):
            rows += [(i, plant_of[i], to, 1.) for to in self.plants if needs[to, i] and to != plant_of[i]]
        for _ in range(2):                                                                  # mixes need materials where they are made
            needs = needs | ((self.makes.T.astype(float) @ recipe) > 0)
        for r in range(b, n):
            who = rng.choice(self.suppliers, rng.integers(1, 4), replace=False)
            for to in self.plants:
                if needs[to, r]:
                    mine = rng.permutation(who)[:1 if len(who) == 1 or rng.random() < .6 else 2]
                    q = rng.choice([.5, .6, .7, .8]) if len(mine) == 2 else 1.
                    rows += [(r, x, to, z) for x, z in zip(mine, (q, 1 - q))]
        self.links(rows)
        # Customers
        weeks = self.weeks = START + PAST + AHEAD
        self.now = START + PAST
        day = (TODAY + pd.to_timedelta(7 * (np.arange(weeks) - self.now), unit="D")).dayofyear.to_numpy() / 365.25
        season = (1 + rng.uniform(.05, .35, (5, 1)) * np.sin(2 * np.pi * (day + rng.uniform(size=(5, 1)))))[self.family]
        self.shape = season
        sells = np.exp(rng.normal(3, .7, products))
        rate = sells[:, None] * np.exp(rng.normal(0, .5, stores)) * np.exp(rng.normal(0, .2, (products, stores)))
        drift = np.exp(np.cumsum(rng.normal(0, .02, (products, stores, weeks)), axis=2) + np.cumsum(rng.normal(0, .015, (products, 1, weeks)), axis=2))
        self.wanted = np.zeros((n, m, weeks))
        self.wanted[:products, self.stores] = rng.poisson(rate[:, :, None] * drift * season[:, None])
        self.weight = np.round(np.exp(rng.normal(-.3, .6, n)), 2)                           # kilos a piece
        self.make = np.round(np.where(self.makes, 2 * rng.uniform(.8, 1.25, (n, m)), np.nan), 2)                                # what making one costs in each plant
        self.make[:a] += np.round(rng.uniform(.3, 1.2, (a, 1)), 2)
        self.price = {(r, x): np.round(np.exp(rng.normal(-.7, .5)) * rng.uniform(.9, 1.15), 2) for r in range(b, n) for x in self.suppliers}
        self.cover = np.zeros((n, m))                                                       # weeks of stock on top of the time that it takes
        for places, low, high in ((self.stores, 1.5, 3), (self.warehouses, 2, 4), (self.plants, 1.5, 4)):
            self.cover[:, places] = rng.uniform(low, high, (n, len(places)))
        self.wait = rng.uniform(2, 12, m) * np.isin(np.arange(m), self.suppliers) + 1         # days before a supplier or a place ships
        self.rate = self.rates(self.wanted.mean(axis=2))
        made = (self.rate * self.makes).sum(axis=0)
        self.limit = np.where(made > 0, np.ceil(made * rng.uniform(1.4, 2, m) / 10) * 10, np.inf)                               # what a plant can make in a week
        busy = rng.normal(0, 1, (m, m, weeks))
        for t in range(1, weeks):
            busy[:, :, t] = .85 * busy[:, :, t - 1] + np.sqrt(1 - .85 ** 2) * busy[:, :, t]   # a leg that is slow now is slow next week
        self.busy = busy
        self.luck = rng.normal(0, 1, (997, 4, weeks)), rng.uniform(0, 7, (997, weeks))              # a link has the same luck, however the split is

    def rates(self, wanted):
        """What is needed of everything everywhere in a week, if customers want this: from the stores back to the suppliers."""
        need = wanted.copy()
        for _ in range(7):                                                                  # one step back in the network each time
            new = wanted + self.recipe.T @ (need * self.makes)
            np.add.at(new, (self.item, self.source), need[self.item, self.to] * self.share)
            need = new
        return need

    def links(self, rows):
        rows = sorted(set(rows))
        self.item, self.source, self.to = (np.array([r[k] for r in rows]) for k in range(3))
        self.share = np.array([r[3] for r in rows], float)
        # The usual way of a link is the cheapest one
        self.usual = np.array([int(np.argmin([w.price for w in self.ways[x, y]])) for x, y in zip(self.source, self.to)])
        self.fast = np.array([next((k for k, w in enumerate(self.ways[x, y]) if w.name == "air"), -1) for x, y in zip(self.source, self.to)])
        self.days = np.array([self.ways[x, y][k].days for x, y, k in zip(self.source, self.to, self.usual)])


class Play:
    """Week by week. The same world can be played with another split, from some week on."""

    def __init__(self, world):
        w = self.w = world
        self.stock = np.round(w.rate * (w.cover + 1)) * ~np.isin(np.arange(w.places), w.suppliers)
        self.coming, self.making = np.zeros((w.n, w.places, w.weeks + 60)), np.zeros((w.n, w.places, w.weeks + 60))
        for i, x, y, share, days in zip(w.item, w.source, w.to, w.share, w.days):           # it has been going on for a while
            self.coming[i, y, 1:int((days + w.wait[x]) // 7) + 2] += np.round(w.rate[i, y] * share)
        self.making[:, :, 1] = np.round(w.rate * w.makes)
        self.asked = np.zeros((w.n, w.places, w.weeks))                                     # what was wanted from each place
        self.sold, self.stocks, self.made = (np.zeros((w.n, w.places, w.weeks)) for _ in range(3))
        self.sent, self.cost, self.closed = [], np.zeros(w.weeks), {}

    def run(self, begin, end):
        for t in range(begin, end):
            self.week(t)
        return self

    def demand(self, t):
        """What each place counts on for a week: the average of the last eight weeks."""
        return (self.asked[:, :, max(t - 8, 0):t].sum(axis=2) + self.w.rate * max(8 - t, 0)) / 8

    def week(self, t):
        w = self.w
        self.stock += self.coming[:, :, t] + self.making[:, :, t]
        self.asked[:, :, t] += w.wanted[:, :, t]
        sold = np.minimum(self.stock, w.wanted[:, :, t])
        self.stock = self.stock - sold
        self.sold[:, :, t] = sold
        for places in (w.stores, w.warehouses):
            self.order(t, np.isin(w.to, places))
        for kind in (0, 1):
            self.produce(t, kind)
            if kind == 0:
                self.order(t, np.isin(w.to, w.plants) & (w.kind[w.item] == 1))
        self.order(t, np.isin(w.to, w.plants) & (w.kind[w.item] == 2))
        self.stocks[:, :, t] = self.stock

    def position(self, t):
        return self.stock + self.coming[:, :, t + 1:].sum(axis=2) + self.making[:, :, t + 1:].sum(axis=2)

    def order(self, t, on):
        """Every place orders up to what covers the way and some weeks more, from each of its sources a share."""
        w, on = self.w, np.flatnonzero(on)
        i, x, y = w.item[on], w.source[on], w.to[on]
        usual = self.demand(t + 1)
        lead = np.zeros(self.stock.shape)
        np.maximum.at(lead, (i, y), np.where(w.share[on] > 0, (w.days[on] + w.wait[x]) / 7 + 1, 0))
        want = np.maximum(usual * (lead + w.cover) - self.position(t), 0)
        ask = np.round(want[i, y] * w.share[on])
        total = np.zeros(self.stock.shape)
        np.add.at(total, (i, x), ask)
        self.asked[:, :, t] += total * ~np.isin(np.arange(w.places), w.suppliers)
        there = np.where(np.isin(np.arange(w.places), w.suppliers), np.inf, self.stock)
        for place in self.closed.get(t, ()):
            there[:, place] = 0
        share = np.minimum(1, there / np.maximum(total, 1e-9))
        go = np.floor(ask * share[i, x])
        out = np.zeros(self.stock.shape)
        np.add.at(out, (i, x), go)
        self.stock = np.where(np.isfinite(there), np.maximum(self.stock - out, 0), self.stock)
        hurry = (w.fast[on] >= 0) & (self.stock[i, y] < .5 * usual[i, y])
        way = np.where(hurry, w.fast[on], w.usual[on])
        for l, k, amount in zip(on[go > 0], way[go > 0], go[go > 0]):
            a, b = w.source[l], w.to[l]
            z = (w.item[l] * 131 + a * 17 + b * 5) % 997
            road = w.ways[a, b][k]
            left = t * 7 + int(w.luck[1][z, t]) % 5 + int(w.wait[a] * (.7 + .6 * w.luck[1][z, t] / 7))
            days = max(1, round(road.days * np.exp(road.loose * (.6 * w.luck[0][z, k, t] + .8 * w.busy[a, b, t]))))
            self.sent.append((w.item[l], a, b, road.name, t * 7 + int(w.luck[1][z, t]) % 5, left, left + days, amount, round(amount * w.weight[w.item[l]] * road.price, 2)))
            self.coming[w.item[l], b, (left + days) // 7 + 1] += amount
            self.cost[t] += amount * (w.weight[w.item[l]] * road.price + (w.price.get((w.item[l], a), 0)))

    def produce(self, t, kind):
        """Every plant makes what is needed, as far as the materials and its machines allow."""
        w, mine = self.w, self.w.makes & (self.w.kind == kind)[:, None]
        usual = self.demand(t + 1)
        want = np.where(mine, np.maximum(usual * (2 + w.cover) - self.position(t), 0), 0)
        for place in self.closed.get(t, ()):
            want[:, place] = 0
        want *= np.minimum(1, (w.limit - self.made[:, :, t].sum(axis=0)) / np.maximum(want.sum(axis=0), 1e-9))
        need = w.recipe.T @ want                                                            # parts x places
        self.asked[:, :, t] += need
        share = np.minimum(1, np.where(need > 0, self.stock / np.maximum(need, 1e-9), 1))
        runs = np.stack([np.where(w.recipe[i][:, None] > 0, share, 1).min(axis=0) for i in range(w.n)])
        want = np.floor(want * runs)
        self.stock = np.maximum(self.stock - w.recipe.T @ want, 0)
        self.made[:, :, t] += want
        self.making[:, :, t + 1] += want
        self.cost[t] += np.nansum(want * np.nan_to_num(w.make))


def until_today(world):
    return Play(world).run(0, world.now)


def names(world):
    a, b, c = world.sizes
    return np.array([f"P{101 + i}" for i in range(a)] + [f"M{i + 1}" for i in range(b)] + [f"R{201 + i}" for i in range(c)])


def files(world, play, now=None, hide=True, rng=None):
    """What the company hands over. Nothing says which places are plants or stores, who supplies whom, or how long anything takes."""
    w, now, item = world, world.now if now is None else now, names(world)
    rng = np.random.default_rng(5) if rng is None else rng
    code = np.array([f"L{k:02d}" for k in rng.permutation(np.arange(w.places)) + 1])
    when = lambda d: TODAY + pd.to_timedelta(np.asarray(d, float) - w.now * 7, unit="D")
    first, weeks = now - PAST, when(np.arange(now - PAST, now) * 7)
    s = pd.DataFrame([r for r in play.sent if first * 7 <= r[4] < now * 7], columns=["i", "a", "b", "by", "ordered", "left", "arrived", "pieces", "freight"])
    today = pd.Timestamp(when(now * 7))
    out = {"shipments": pd.DataFrame({"number": np.arange(len(s)) + 500001, "item": item[s.i], "from": code[s.a], "to": code[s.b], "by": s.by, "ordered": when(s.ordered), "left": when(s.left), "arrived": when(s.arrived),
                                      "pieces": s.pieces, "freight": s.freight})}
    for c in ("left", "arrived"):
        out["shipments"][c] = out["shipments"][c].where(out["shipments"][c] < today)
    def long(x, name, keep):
        i, p = np.nonzero(keep)
        x = x[i, p, first:now]
        return pd.DataFrame({"week": np.tile(weeks, len(i)), "place": np.repeat(code[p], PAST), "item": np.repeat(item[i], PAST), name: np.round(x.ravel(), 1)})
    out["sales"] = long(play.sold, "sold", w.wanted.sum(axis=2) > 0)
    out["stock"] = long(play.stocks, "stock", play.stocks[:, :, first:now].sum(axis=2) > 0)
    out["production"] = long(play.made, "made", w.makes)
    i, j = np.nonzero(w.recipe)
    out["recipes"] = pd.DataFrame({"product": item[i], "part": item[j], "amount": w.recipe[i, j]})
    out["places"] = pd.DataFrame({"place": code, "country": np.array(COUNTRIES)[w.country]}).sort_values("place").reset_index(drop=True)
    i, p = np.nonzero(w.makes)
    out["costs"] = pd.DataFrame({"place": code[p], "item": item[i], "cost": w.make[i, p]})
    out["prices"] = pd.DataFrame([(item[r], code[x], q) for (r, x), q in w.price.items() if ((w.item == r) & (w.source == x)).any()], columns=["item", "place", "price"])
    return (hidden(out, rng) if hide else out), code


def hidden(out, rng):
    """The same files, with names that say nothing."""
    hidden = {}
    for k, name in enumerate(rng.permutation(list(out))):
        t = out[name][list(rng.permutation(list(out[name])))]
        hidden[f"file {k + 1}"] = t.rename(columns={c: f"{'abcdefghij'[k]}{j + 1}" for j, c in enumerate(t)})
    return hidden


def spoken(world, play):
    """The same files with names that a person can read, such as “Gala store 2”. The brains cannot read them, so for them it is all the same."""
    out, code = files(world, play, hide=False)
    role = np.repeat(["supplier", "plant", "warehouse", "store"], [len(x) for x in (world.suppliers, world.plants, world.warehouses, world.stores)])
    first = pd.Series([f"{COUNTRIES[c]} {r}" for c, r in zip(world.country, role)])
    called = dict(zip(code, first.where(~first.duplicated(keep=False), first + " " + (first.groupby(first).cumcount() + 1).astype(str))))
    return {name: t.assign(**{c: t[c].map(called) for c in ("from", "to", "place") if c in t}) for name, t in out.items()}


if __name__ == "__main__":
    import time
    for seed in (1, 2, 3):
        s = time.time()
        w = World(seed)
        p = until_today(w)
        span = slice(START, w.now)
        f, _ = files(w, p, hide=False)
        ship = f["shipments"]
        print(f"{seed}: {time.time() - s:.1f} s, {len(w.item)} links, {len(ship):,} shipments, customers got {p.sold[:, :, span].sum() / w.wanted[:, :, span].sum():.1%}, two plants {(w.makes.sum(axis=1) > 1).sum()}, by", ship.by.value_counts(normalize=True).round(3).to_dict(),
              "made of limit", (p.made[:, w.plants][:, :, span].sum(axis=0).mean(axis=1) / w.limit[w.plants]).round(2), "stock", [round(float(p.stocks[:, g][w.kind == k][:, :, span].sum() / max(p.asked[:, g][w.kind == k][:, :, span].sum(), 1)), 1) for g, k in ((w.stores, 0), (w.warehouses, 0), (w.plants, 0), (w.plants, 1), (w.plants, 2))])
