"""Made-up companies in which a sales forecast goes all the way down to raw materials, by rules that no file explains.

    stores and warehouse     the DRP system of ../drp/systems.py: what each store needs, and what the warehouse asks the factory for
    finished items           a production plan: batches, fixed weeks, sometimes a limit to what a line can make in a week
    part-made                mixes that go into several items
    bought                   raw materials and packaging, with long lead times, smallest orders and suppliers that are late

The last three are an MRP (material requirements planning). Every week it takes what the level above will start, multiplies it by the
recipe, takes off what is in stock and on order, rounds up to a batch, and moves it forward by the time that it takes. The five companies
of the DRP tests each do that in a way of their own, see STYLES.

Real life does not follow the plan here either. Production uses more or less than the recipe says, batches fail in part, suppliers are
late, and if a raw material runs out, less is made.
"""
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "drp"))
from systems import FAMILIES, SYSTEMS, Company, System, dates, leaves, run               # noqa: E402

LEVELS = ("finished", "mixed", "bought")


@dataclass
class Style:
    finished: System
    mixed: System
    bought: System
    limit: float = 0.                                   # what a line can make in a week, against what it makes on average. 0 is no limit
    says: tuple = ()                                    # which settings are in the list of parts: "days", "batch", "least", "safety"


exactly = System("exactly", "safety", exact=True)
STYLES = {
    "cases": Style(System("", "safety"), System("", "safety"), System("", "safety", least=True), says=("days", "batch", "least", "safety")),
    "cover": Style(System("", "ahead", (1., 1., 1.), trucks=(1, 2, 2), fixed=1), exactly, System("", "ahead", (2., 4., 6.), least=True), says=("days",)),
    "min max": Style(System("", "average", (1., 1., 1.), fill=2.5), System("", "safety"), System("", "average", (2., 2., 2.), fill=2.), says=("days", "batch")),
    "orders": Style(System("", "safety"), exactly, System("", "highest", (2., 2., 2.), least=True), limit=1.6, says=("days", "batch")),
    "months": Style(System("", "ahead", (.5, .5, .5), exact=True, months=True), exactly, System("", "ahead", (1., 1., 1.), exact=True, least=True, months=True), says=("least",)),
}


def within_limit(arrive, size, line, limit, first, order):
    """What does not fit in a week is made in the weeks before it, one batch after the other. What does not fit there either is late. `order` says which items are moved first."""
    arrive = arrive.copy()
    for k in np.flatnonzero(limit > 0):
        mine = order[line[order] == k]
        total = arrive[mine].sum(axis=0)
        for step, weeks in ((-1, range(arrive.shape[1] - 1, 0, -1)), (1, range(arrive.shape[1] - 1))):
            for w in weeks:
                for i in mine:
                    over = total[w] - limit[k]
                    if over <= 1e-6:
                        break
                    if arrive[i, w] > 0 and (step > 0 or w > first[i]):
                        moved = min(np.ceil(over / size[i] - 1e-9) * size[i], arrive[i, w])
                        arrive[i, w] -= moved
                        arrive[i, w + step] += moved
                        total[w] -= moved
                        total[w + step] += moved
    return arrive


class Factory(Company):
    HUB_LEAD = 1
    FURTHER = 16                                        # a material that takes two months, for an item that is sold a month later, needs a long look ahead

    def __init__(self, name, seed, items=24, stores=6, mixes=8, raws=24, usage=True, late=True, wrong_lines=0, **more):
        self.style, self.sizes, self.real = STYLES[name], (items, mixes, raws), dict(usage=usage, late=late)
        self.dice, self.seed = np.random.default_rng([seed, list(SYSTEMS).index(name), 7]), seed
        self.wrong_lines = wrong_lines                      # so many lines of the list of recipes are missing, and in as many the amount is old
        self.weeks, self.mrp, self.moved_to = [], None, more.get("now", 0)
        self.FURTHER = 6 if SYSTEMS[name].months else self.FURTHER
        super().__init__(name, seed, items=items, stores=stores, **more)

    # How the factory is set up

    def set_up(self, periods, usual):
        """`usual` is what all stores together sell in a normal week or month, for each item."""
        dice, months, (items, mixes, raws) = self.dice, self.system.months, self.sizes
        n, a, b = items + mixes + raws, items, items + mixes
        self.level = np.repeat([0, 1, 2], self.sizes)
        recipe = np.zeros((n, n))                                                               # parent x part
        for i in range(items):
            family = self.family[i]
            recipe[i, a + (family * 2 + dice.integers(0, 2)) % mixes] = np.round(dice.uniform(.3, 1.5), 2)
            recipe[i, b + dice.choice(raws // 2, dice.integers(1, 4), replace=False)] = 1       # packaging, one of each
            recipe[i, b + raws // 2 + dice.integers(0, raws // 2)] = np.round(dice.uniform(.02, .3), 3)
        for m in range(a, b):
            recipe[m, b + raws // 2 + dice.choice(raws - raws // 2, dice.integers(2, 5), replace=False)] = np.round(dice.uniform(.05, .8, 1), 3) * np.round(dice.uniform(.3, 1.6), 2)
        self.recipe = np.round(recipe, 3)
        rate = np.concatenate([usual, np.zeros(mixes + raws)])
        for level in (0, 1):
            rate = rate + (rate * (self.level == level)) @ self.recipe
        self.used = rate > 0
        round_to = lambda x: np.maximum(1, np.round(x / 10 ** np.floor(np.log10(np.maximum(x, 1e-9)))) * 10 ** np.floor(np.log10(np.maximum(x, 1e-9))))
        lead = np.where(self.level == 0, dice.integers(1, 3, n), np.where(self.level == 1, 1, dice.integers(2, 9, n)))
        self.lead_time = np.where(self.level == 2, dice.integers(1, 3, n), 1) if months else lead
        size = round_to(rate * np.where(self.level == 2, dice.uniform(.2, .8, n), dice.uniform(.5, 1.6, n)))
        self.line = self.family
        self.limit = np.ceil(np.array([rate[:items][self.family == f].sum() for f in range(4)]) * self.style.limit / 10) * 10
        if self.style.limit:
            size[:items] = round_to(np.minimum(size[:items], self.limit[self.line] / 4))        # nobody chooses batches that fill a whole week
        self.loss = np.where(self.level == 2, 0, dice.choice([0, .02, .03, .05], n))            # the plan starts this much more than it wants to have
        rank = np.argsort(np.argsort(-rate + 1e9 * (self.level != 2))) * 3 // max((self.level == 2).sum(), 1)
        self.parts = {}
        for k, name in enumerate(LEVELS):
            system, mine = getattr(self.style, name), self.level == k
            least = np.where(dice.random(n) < .6, size * dice.integers(2, 6, n), 0.) if system.least else np.zeros(n)
            self.parts[name] = system, dict(safety=np.round(rate * dice.uniform(.3, 1.5, n) * (1 if k == 0 else .5 if k == 1 else np.sqrt(self.lead_time)) * (system.line in ("safety", "highest") and system is not exactly))[mine],
                                            keep=np.array(system.keep)[np.minimum(rank, 2)][mine], lead=self.lead_time[mine], size=size[mine], least=least[mine],
                                            every=(np.array(system.trucks)[self.family % 3] if k == 0 else np.ones(mine.sum(), int)))
        # What really happens
        self.really = np.where(self.recipe > 0, np.exp(dice.normal(0, .05, recipe.shape)) * 1.02 if self.real["usage"] else 1., 0) * self.recipe
        self.supplier = dice.integers(0, 6, n)
        slow = np.isin(self.supplier, dice.permutation(6)[:2]) & (self.level == 2) & self.real["late"] & (not months)
        self.slow = slow.astype(int) * dice.integers(1, 3, n)
        far = periods + 100
        self.booked, self.coming, self.decided = (np.zeros((n, far)) for _ in range(3))
        self.overdue, self.have, self.rate = np.zeros(n), np.round(rate * np.where(self.level == 2, 3 + self.lead_time, 2 + self.lead_time)), rate
        self.purchases = []

    def plan_parts(self, t, asked, stock, booked, decided, overdue):
        """One run of the MRP, level by level. Returns the rows of the plan for every part."""
        n, looks = len(self.level), asked.shape[1]
        out = {k: np.zeros((n, looks)) for k in ("needed", "due", "arrive", "left", "start")}
        out["due"][:] = booked[:, t:t + looks]
        out["due"][:, 0] += overdue
        for k, name in enumerate(LEVELS):
            (system, setting), mine = self.parts[name], np.flatnonzero(self.level == k)
            need = (out["start"].T @ self.recipe[:, mine]).T if k else asked.copy()
            need = np.round(need, 1)
            now = System(system.name, system.line, system.keep, system.fill, exact=system.exact, fixed=system.fixed, months=self.system.months)
            arrive, left = run(now, setting, need, stock[mine], out["due"][mine], t)
            if name == "finished" and self.limit.any():
                arrive = within_limit(arrive, setting["size"], self.line, self.limit, setting["lead"] + system.fixed, np.argsort(self.rate[mine]))
                left = stock[mine][:, None] + (out["due"][mine] - need + arrive).cumsum(axis=1)
            start = np.round(leaves(arrive, setting["lead"]) * (1 + self.loss[mine])[:, None], 1)
            start[:, :system.fixed] = decided[mine, t:t + system.fixed]
            out["needed"][mine], out["arrive"][mine], out["left"][mine], out["start"][mine] = need, arrive, left, start
        return out

    def with_forecast(self, new):
        """What the company's own systems would plan with another sales forecast, on the day that the files are from. `new` has a row for each item and store, and all the weeks that they look ahead."""
        stores, hub, m, s = self.plan["stores"], self.plan["hub"], self.mrp, self.system
        arrive, _ = run(s, self.shops, new, stores["stock"], stores["due"], self.now)
        ship = leaves(arrive, self.shops["lead"])
        ship[:, :s.fixed] = stores["ship"][:, :s.fixed]
        need = np.stack([np.bincount(self.item, x, self.sizes[0]) for x in ship.T], axis=1)
        more, _ = run(self.hub_system, self.hub, need, hub["stock"], hub["due"], self.now)
        booked, decided = np.zeros((len(self.level), m["t"] + need.shape[1])), np.zeros((len(self.level), m["t"] + need.shape[1]))
        booked[:, m["t"]:], decided[:, m["t"]:m["t"] + 4] = m["booked"], m["decided"]
        return self.plan_parts(m["t"], leaves(more, self.hub["lead"]), m["stock"], booked, decided, m["overdue"])

    # One week in real life

    def made(self, t, asked, luck, stopped):
        items, n = self.sizes[0], sum(self.sizes)
        if t == 0:
            self.set_up(len(self.wanted[0]), np.bincount(self.item, self.wanted.mean(axis=1), items))
        plan = self.plan_parts(t, asked, self.have, self.booked, self.decided, self.overdue)
        if t == len(self.wanted[0]) - self.system.times[1] + self.moved_to:
            self.mrp = plan | dict(stock=self.have.copy(), asked=asked.copy(), booked=self.booked[:, t:t + asked.shape[1]].copy(), overdue=self.overdue.copy(), decided=self.decided[:, t:t + 4].copy(), t=t)
        self.have = self.have + self.coming[:, t]
        self.overdue = self.overdue + self.booked[:, t] - self.coming[:, t]
        came, used, begun, short = self.coming[:, t].copy(), np.zeros(n), np.zeros(n), np.zeros(n)
        for k, name in enumerate(LEVELS):
            system, mine = self.parts[name][0], np.flatnonzero(self.level == k)
            self.decided[mine, t + system.fixed] = plan["start"][mine, system.fixed]
            begin = self.decided[mine, t].copy()
            if k == 2:
                begun[mine] = begin
                for p in mine[begin > 0]:
                    takes = self.lead_time[p] + (self.slow[p] if self.dice.random() < .7 else 0)
                    self.booked[p, t + self.lead_time[p]] += begin[p - mine[0]]
                    self.coming[p, t + takes] += begin[p - mine[0]]
                    self.purchases.append((p, t, t + self.lead_time[p], t + takes, begin[p - mine[0]]))
                continue
            if k == 0:
                begin = begin * ~stopped
            want = begin @ self.really[mine]
            share = np.minimum(1, np.where(want > 0, self.have / np.maximum(want, 1e-9), 1))
            short += share < .98
            runs = np.array([share[self.recipe[p] > 0].min() for p in mine])
            begin = np.floor(begin * runs * 10) / 10
            begun[mine] = begin
            take = np.minimum(begin @ (self.really[mine] * self.dice.normal(1, .02, (len(mine), n))), self.have)
            used, self.have = used + take, self.have - take
            get = begin / (1 + self.loss[mine])
            self.booked[mine, t + self.lead_time[mine]] += np.round(get, 1)
            self.coming[mine, t + self.lead_time[mine]] += np.round(get * self.dice.uniform(.96, 1.03, len(mine)), 1)
        sent = np.minimum(np.floor(self.have[:items]), np.round(asked[:, 0]))
        self.have[:items] -= sent
        used[:items] = sent
        self.weeks.append(dict(stock=self.have.copy(), came=came, used=used, started=begun, short=short))
        return sent

    # What the company hands over

    def files(self, hide=True):
        files = super().files(hide=False)
        (kept, shown, _), (items, mixes, raws), n = self.system.times, self.sizes, sum(self.sizes)
        rng, keep = np.random.default_rng([self.seed, 5]), np.flatnonzero(self.used)
        self.codes = np.array([f"{1000 + 7 * i}" for i in range(items)] + [f"M{i + 1:02d}" for i in range(mixes)] + [f"R{200 + 3 * i}" for i in range(raws)])
        ahead, back = dates(self.system, shown), dates(self.system, kept, -kept)
        files["requirements"] = pd.DataFrame({"part": np.repeat(self.codes[keep], shown), "from": np.tile(ahead, len(keep)),
                                              **{c: np.round(self.mrp[c][keep][:, :shown], 1).ravel() for c in ("needed", "due", "arrive", "left", "start")}})
        parent, part = np.nonzero(self.recipe)
        files["recipes"] = pd.DataFrame({"goes into": self.codes[parent], "part": self.codes[part], "amount": self.recipe[parent, part]})
        if self.wrong_lines:
            used = np.flatnonzero((self.used[parent]) & (self.level[part] > 0))
            missing, old = np.split(np.random.default_rng([self.seed, 6]).permutation(used)[:2 * self.wrong_lines], 2)
            files["recipes"].loc[old, "amount"] = np.round(files["recipes"].loc[old, "amount"] * 1.25, 3)
            files["recipes"] = files["recipes"].drop(index=missing).reset_index(drop=True)
        first = len(self.weeks) - shown - kept
        record = {k: np.array([w[k] for w in self.weeks[first:first + kept]]) for k in ("stock", "came", "used", "started")}
        files["factory"] = pd.DataFrame({"from": np.repeat(back, len(keep)), "part": np.tile(self.codes[keep], kept), **{k: np.round(v[:, keep], 1).ravel() for k, v in record.items()}})
        starts, t0 = pd.Series(dates(self.system, kept + 80, -kept - 20), range(-kept - 20, 60)), first + kept
        orders = pd.DataFrame(self.purchases, columns=["p", "ordered", "promised", "arrived", "amount"])
        orders = orders[(orders.ordered < t0) & (orders.arrived >= t0 - kept)].reset_index(drop=True)
        when = lambda x, d: (x - t0).map(starts) + pd.to_timedelta(rng.integers(0, d, len(x)), unit="D")
        files["purchases"] = pd.DataFrame({"number": np.arange(len(orders)) + 80001, "part": self.codes[orders.p], "ordered": when(orders.ordered, 3), "promised": when(orders.promised, 1),
                                           "arrived": when(orders.arrived, 4).where(orders.arrived < t0), "amount": orders.amount})
        about = pd.DataFrame({"part": self.codes, "supplier": np.where(self.level == 2, [f"supplier {s}" for s in self.supplier], "own"), "kind": np.array(["item", "mix", "bought"])[self.level]})
        settings = {k: np.concatenate([self.parts[name][1][k] for name in LEVELS]) for k in ("safety", "size", "least")}
        for name, value in (("days", self.lead_time * 7), ("batch", settings["size"]), ("least", settings["least"]), ("safety", settings["safety"])):
            if name in self.style.says:
                about[name] = value
        files["parts"] = about.iloc[keep].reset_index(drop=True)
        return hidden(files, rng) if hide else files


def hidden(files, rng):
    """Every file and every column gets a name that says nothing. The codes of items, stores and parts stay, as they are the only link."""
    out = {}
    for k, name in enumerate(rng.permutation(list(files))):
        t = files[name]
        order = [c for c in t if c[:2] == "20"] or list(rng.permutation(list(t)))
        order = [c for c in t if c not in order] + order
        out[f"file {k + 1}"] = t[order].rename(columns={c: c if c[:2] == "20" else f"{'abcdefghijklm'[k]}{i + 1}" for i, c in enumerate(order)})
    return out


if __name__ == "__main__":
    import time
    for name in STYLES:
        t = time.time()
        f = Factory(name, 1)
        x = f.files()
        w, kept = f.weeks, f.system.times[0]
        late = [np.mean([(a["stock"][f.level == k] <= 0).mean() for a in w[-60:]]) for k in range(3)]
        stores = np.mean([(a["stock"] <= 0).mean() for a in f.past[:kept]])
        print(f"{name:8} {time.time() - t:4.1f} s, empty: stores {stores:.1%}, finished, mixed, bought", [f"{v:.1%}" for v in late], {k: len(v) for k, v in x.items()})
