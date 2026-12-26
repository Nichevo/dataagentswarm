"""Five made-up companies, each with a DRP system that is put together in its own way.

DRP stands for distribution requirements planning. Every week it takes the sales forecast and the stock of
each store, works out what must arrive and when, moves that forward by the time the truck needs, and adds
it all up as the forecast for the warehouse. The companies differ in how each of those steps is done:

    cases      a fixed safety stock for each item and store, shipped in whole cases
    cover      so many weeks of coming forecast, by class of item. Far stores get a truck every second week, and what
               leaves this week was fixed last week. One column says what each row is, and the weeks are across the top
    min max    nothing until the stock is under a minimum, and then up to a maximum
    orders     looks at the forecast or the orders in hand, whichever is higher, and keeps a safety stock or two weeks,
               whichever is higher. There is a smallest shipment. The file says when things leave, not when they arrive
    months     plans by the month, and ships exactly what is needed

Each company hands over the same kinds of files: the plan, the past, the shipments that were made, and lists of
items and places. No file says how the system works, and some leave out what others have.

Real life does not follow the plan. Two trucks always take longer than the system thinks. The forecast of one family
is always too high, and that of another too low. For some weeks one family could not be made. When the warehouse runs
short of it, every store gets the same share.
"""
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

TODAY = pd.Timestamp("2026-06-01")                      # a Monday, and the first of the month. The plan starts here
FAMILIES, REGIONS = np.array(["Drinks", "Snacks", "Soap", "Paper"]), np.array(["North", "Middle", "South"])


@dataclass
class System:
    name: str
    line: str                                           # what the stock may not fall under: "safety", "ahead", "average" or "highest"
    keep: tuple = (0., 0., 0.)                          # weeks or months of forecast, for items that sell most, less, and least
    fill: float = 1.                                    # it is filled up to this many times the line
    orders: bool = False
    exact: bool = False                                 # no case or pallet sizes
    least: bool = False                                 # is there a smallest shipment?
    trucks: tuple = (1, 1, 1)                           # weeks between trucks, by region
    fixed: int = 0                                      # weeks that can no longer change
    months: bool = False
    arrivals: bool = True                               # does the plan say what arrives?
    across: bool = False                                # weeks across the top
    says: tuple = ()                                    # which settings are in the files: "safety", "case", "lead"

    @property
    def times(self):
        """History, plan, and how much further than its plan the system looks. In weeks or months."""
        return (30, 12, 4) if self.months else (78, 26, 10)


SYSTEMS = {s.name: s for s in [
    System("cases", "safety", says=("safety", "case", "lead")),
    System("cover", "ahead", (2., 3., 4.), trucks=(1, 1, 2), fixed=1, across=True, says=("case",)),
    System("min max", "average", (1.5, 1.5, 1.5), fill=2.5, says=("lead",)),
    System("orders", "highest", (2., 2., 2.), orders=True, least=True, arrivals=False, says=("case", "lead")),
    System("months", "ahead", (1., 1., 1.), exact=True, months=True),
]}


def dates(system, count, first=0):
    """The first day of each week or month, counted from today."""
    return pd.DatetimeIndex([TODAY + (pd.DateOffset(months=k) if system.months else pd.Timedelta(weeks=k)) for k in range(first, first + count)])


def coming(demand, keep):
    """The demand of the next `keep` weeks, after each week. After the last one, everything stays as it is."""
    longer = np.concatenate([demand, np.repeat(demand[:, -4:].mean(axis=1, keepdims=True), 12, axis=1)], axis=1)
    total = np.concatenate([np.zeros((len(demand), 1)), longer.cumsum(axis=1)], axis=1)
    now, rows = np.arange(demand.shape[1]) + 1, np.arange(len(demand))[:, None]
    at = now + keep[:, None]
    low = np.floor(at).astype(int)
    return total[rows, low] + (at - low) * (total[rows, low + 1] - total[rows, low]) - total[:, now]


def run(system, setting, demand, stock, on_the_way, now=0):
    """One run of the system. Returns what must arrive in each week, and what is left at the end of it, for each item and place."""
    rows, weeks = np.arange(len(demand)), demand.shape[1]
    ahead, safety = coming(demand, setting["keep"]), np.repeat(setting["safety"][:, None], weeks, axis=1)
    average = np.repeat((setting["keep"] * demand[:, :system.times[1]].mean(axis=1))[:, None], weeks, axis=1)
    line = {"safety": safety, "ahead": ahead, "average": average, "highest": np.maximum(safety, ahead)}[system.line]
    arrive, left, have = np.zeros(demand.shape), np.zeros(demand.shape), stock.astype(float)
    change = on_the_way - demand
    until = np.concatenate([np.zeros((len(demand), 1)), change.cumsum(axis=1)], axis=1)
    for w in range(weeks):
        have = have + change[:, w]
        truck = (w >= setting["lead"] + system.fixed) & ((now + w) % setting["every"] == 0)
        last = np.minimum(w + setting["every"] - 1, weeks - 1)              # it has to last until the next truck
        lowest = have + until[rows, last + 1] - until[:, w + 1]
        need = np.where(truck & (lowest < line[rows, last]), system.fill * line[rows, last] - lowest, 0)
        whole = need if system.exact else np.ceil(need / setting["size"] - 1e-9) * setting["size"]
        arrive[:, w] = np.where(need > 0, np.maximum(whole, setting["least"]), 0)
        have = have + arrive[:, w]
        left[:, w] = have
    return arrive, left


def leaves(arrive, lead):
    """When it must leave, to be there in time."""
    at = np.arange(arrive.shape[1]) + lead[:, None]
    return np.where(at < arrive.shape[1], np.take_along_axis(arrive, np.minimum(at, arrive.shape[1] - 1), axis=1), 0)


class Company:
    """Plays the weeks one by one, with a new plan at the start of each. Then goes on after today, to see what really happens.

    The settings of the stores can be changed, to see what would have happened to the same customers: `safety`, `size`, `often` and
    `forecast` are factors, `truck` is the number of weeks that it takes longer, and `line` is another safety stock for each item and store.
    `without` takes causes of trouble away: "short" (the warehouse always has enough), "late", "lean" (no forecast is always too high or
    too low) and "error" (the forecast knows how much will be sold).

    Time can move on. `now` is the week that the files are from, counted from TODAY, so -4 is what was handed over four weeks earlier.
    `changes` lists what is different from some week on: (week, what, who, value). What can be the "forecast" of a family (times value) or
    of a family in a region, the "sales" of an item or a family (times value), how "late" trucks to a store are (weeks), or for all stores
    the "safety" (times value), the "line" (pieces for each item and store) or how many weeks longer a "truck" takes (value for each item and store, or one).
    """

    HUB_LEAD = 4                                        # weeks from the factory to the warehouse
    FURTHER = 0                                         # weeks or months that the system looks ahead, on top of the usual ones

    def __init__(self, name, seed, items=40, stores=9, safety=1., truck=0, size=1., often=1, forecast=1., line=None, without=(), now=0, changes=()):
        self.system = system = SYSTEMS[name]
        self.rng = rng = np.random.default_rng([seed, list(SYSTEMS).index(name)])
        kept, shown, beyond = system.times[0], system.times[1], system.times[2] + self.FURTHER
        past = kept + (6 if system.months else 26)                                                  # the first weeks only bring the company up to speed. No file has them
        periods, looks = past + shown, shown + beyond
        self.item, self.store = item, store = np.repeat(np.arange(items), stores), np.tile(np.arange(stores), items)
        self.family, self.region = rng.permutation(np.arange(items) % 4), rng.permutation(np.arange(stores) % 3)
        sells = np.exp(rng.normal(3, .8, items)) * (4 if system.months else 1)
        self.abc = np.argsort(np.argsort(-sells)) * 3 // items                                      # 0 sells most

        # What customers want
        day = dates(system, periods + looks, -past).dayofyear.to_numpy() / 365.25
        season = (1 + rng.uniform(.1, .35, (4, 1)) * np.sin(2 * np.pi * (day + rng.uniform(size=(4, 1)))))[self.family[item]]
        usual = sells[item] * np.exp(rng.normal(0, .5, stores))[store] * np.exp(rng.normal(0, .3, len(item)))
        drift = np.exp(np.cumsum(rng.normal(0, .04 if system.months else .02, (len(item), periods)), axis=1))
        self.wanted = wanted = rng.poisson(usual[:, None] * drift * season[:, :periods]).astype(float)
        self.changes, other = changes, np.random.default_rng([seed, 1])                              # the same customers, whatever is changed
        for week, what, who, value in changes:
            if what == "sales":
                on = (item == who if isinstance(who, int) else self.family[item] == list(FAMILIES).index(who))[:, None] & (np.arange(periods) >= past + week)
                rate = usual[:, None] * drift * season[:, :periods]
                wanted[on] = (wanted + other.poisson(np.maximum(value - 1, 0) * rate) if value > 1 else other.binomial(wanted.astype(int), value))[on]

        # How the system is set, and where it is wrong
        self.high, self.low, *_ = rng.permutation(4)
        wrong = np.ones(4)
        wrong[self.high], wrong[self.low] = rng.uniform(1.25, 1.45), rng.uniform(.75, .85)
        lead = np.ones(stores, int) if system.months else 1 + self.region + rng.integers(0, 2, stores)
        self.late = np.zeros(stores, int)
        self.late[rng.permutation(stores)[:0 if system.months else 2]] = 1
        self.stop = (rng.integers(0, 4), *(-np.array([12, 9] if system.months else [32, 23])))       # one family cannot be made for a while
        self.case = rng.choice([4, 6, 8, 12, 20, 24], items)
        self.pallet = self.case * rng.choice([12, 20, 30], items)
        nothing, one = np.zeros(items), np.ones(items, int)
        self.shops = dict(safety=np.ceil(usual * rng.uniform(1, 2.5, len(item)) * lead[store] ** .5) if system.line in ("safety", "highest") else 0. * usual,
                          keep=np.array(system.keep)[self.abc[item]], lead=lead[store], every=np.array(system.trucks)[self.region[store]],
                          size=self.case[item].astype(float), least=3. * self.case[item] * system.least)
        self.shops |= dict(safety=self.shops["safety"] * safety, keep=self.shops["keep"] * safety, lead=self.shops["lead"] + truck, every=np.maximum(np.round(self.shops["every"] * often), 1).astype(int),
                           size=self.shops["size"] * size, least=self.shops["least"] * size)
        if line is not None:
            self.system = system = replace(system, line="safety", fill=1.)
            self.shops["safety"] = line
        self.hub = dict(safety=nothing, keep=nothing + (1 if system.months else 2), lead=one * (1 if system.months else self.HUB_LEAD), every=one, size=self.pallet.astype(float), least=nothing)
        self.hub_system = System("warehouse", "ahead", exact=system.exact, months=system.months)

        self.wrong, true_lead, true_late = wrong, lead, self.late.copy()
        wrong = (1 if "lean" in without or "error" in without else wrong) * forecast * np.ones(4)
        self.late = self.late * ("late" not in without)
        shelf, depot = np.round(usual * (np.maximum(self.shops["keep"], 2) + lead[store])), np.round(np.bincount(item, usual) * (2.5 if system.months else 7))
        out, booked, real = (np.zeros((len(item), periods + 60)) for _ in range(3))                  # what leaves, when it is due, and when it really arrives
        making, overdue, usually_late = np.zeros((items, periods + 60)), np.zeros(len(item)), self.late.copy()
        self.past, self.trips, self.plan = [], [], None
        seen = np.concatenate([usual[:, None] * season[:, -8:] * 0 + usual[:, None], wanted / season[:, :periods]], axis=1)
        for t in range(periods):
            # The plan
            for _, what, _, value in (c for c in changes if t - past == c[0]):
                if what == "safety":
                    self.shops |= dict(safety=self.shops["safety"] * value, keep=self.shops["keep"] * value)
                elif what == "line":
                    system, self.shops["safety"] = replace(system, line="safety", fill=1.), value
                elif what == "truck":
                    self.shops["lead"] = self.shops["lead"] + value
            level = (seen[:, t + 8:t + 14] if "error" in without else seen[:, t:t + 8]).mean(axis=1) * wrong[self.family[item]]
            self.late = usually_late.copy()
            for _, what, who, value in (c for c in changes if t - past >= c[0]):
                if what == "late":
                    self.late[who] = value
                elif what == "forecast":
                    family, region = who if isinstance(who, tuple) else (who, None)
                    level = level * np.where((FAMILIES[self.family[item]] == family) & (region is None or REGIONS[self.region[store]] == region), value, 1)
            forecast = np.round(level[:, None] * season[:, t:t + looks], 1)
            orders = np.round(forecast * np.clip(rng.normal(1.1 - .2 * np.arange(looks), .25, forecast.shape), 0, None)) * system.orders
            due = booked[:, t:t + looks].copy()
            due[:, 0] += overdue
            demand = np.maximum(forecast, orders)
            arrive, left = run(system, self.shops, demand, shelf, due, t)
            ship = leaves(arrive, self.shops["lead"])
            new = ship[:, system.fixed].copy()
            ship[:, :system.fixed] = out[:, t:t + system.fixed]
            need = np.stack([np.bincount(item, x, items) for x in ship.T], axis=1)
            supply = making[:, t:t + looks].copy()
            hub_arrive, hub_left = run(self.hub_system, self.hub, need, depot, supply, t)
            hub_ship = leaves(hub_arrive, self.hub["lead"])
            if t == past + now:
                self.now = t
                self.plan = dict(stores=dict(forecast=forecast, orders=orders, due=due, arrive=arrive, left=left, ship=ship, stock=shelf.copy()),
                                 hub=dict(forecast=need, orders=0 * need, due=supply, arrive=hub_arrive, left=hub_left, ship=hub_ship, stock=depot.copy()))

            # What really happens
            at = np.arange(len(item))
            out[at, t + system.fixed] += new
            booked[at, t + system.fixed + self.shops["lead"]] += new
            depot = depot + making[:, t]
            asked = out[:, t]
            share = 1. if "short" in without else np.minimum(1, depot / np.maximum(np.bincount(item, asked, items), 1e-9))[item]
            sent = np.floor(asked * share + 1e-9)
            booked[at, t + self.shops["lead"]] -= asked - sent
            takes = self.shops["lead"] + self.late[store]
            real[at, t + takes] += sent
            depot = depot - np.bincount(item, sent, items)
            stopped = (self.family == self.stop[0]) & (self.stop[1] <= t - past < self.stop[2])
            making[np.arange(items), t + self.hub["lead"]] += self.made(t, hub_ship, rng.uniform(.8, 1.02, items), stopped)
            self.trips += [(item[k], store[k], t - past, t - past + takes[k], asked[k], sent[k]) for k in np.flatnonzero(asked > 0)]
            overdue = overdue + booked[:, t] - real[:, t]
            shelf = shelf + real[:, t]
            sold = np.minimum(shelf, wanted[:, t])
            shelf = shelf - sold
            self.past.append(dict(sold=sold, stock=shelf.copy(), arrived=real[:, t].copy(), forecast=forecast[:, 0], sent=sent, depot=depot.copy(), short=np.less(share, 1)))
        self.lead, self.late, self.moved = true_lead, true_late, now
        self.past, self.wanted = self.past[past - kept:], wanted[:, past - kept:]
        self.trips = [x for x in self.trips if x[3] >= -kept]

    def made(self, t, asked, luck, stopped):
        """What the factory makes of what the warehouse asks for in the coming weeks. There is one with a plan of its own in ../forecast-to-materials."""
        return np.round(asked[:, 0] * luck * ~stopped)

    def files(self, hide=True):
        """What the company hands over, on the first day of the plan. Unless told not to, every name is hidden. A shipment has the same dates in every week that it is in the files."""
        s, (past, shown, _), rng, now = self.system, self.system.times, self.rng, self.moved
        items, stores = [f"{1000 + 7 * i}" for i in range(len(self.case))], [f"S{k + 1:02d}" for k in range(len(self.region))]
        ahead, back = dates(s, shown, now), dates(s, past + now, -past)
        names = ["forecast", *["orders"] * s.orders, "due", *["arrive"] * s.arrivals, "left", "ship"]
        parts = []
        for who, places in (("stores", [stores[k] for k in self.store]), ("hub", ["DC"] * len(items))):
            what = [items[i] for i in (self.item if who == "stores" else range(len(items)))]
            parts.append(pd.DataFrame({"item": np.repeat(what, shown), "place": np.repeat(places, shown), "from": np.tile(ahead, len(what)),
                                       **{c: np.round(self.plan[who][c][:, :shown], 1).ravel() for c in names}}))
        plan = pd.concat(parts, ignore_index=True)
        if s.across:
            plan = plan.melt(["item", "place", "from"], names, "row", "number").pivot(index=["item", "place", "row"], columns="from", values="number")
            plan = plan.set_axis([f"{d:%Y-%m-%d}" for d in plan.columns], axis=1).reset_index()
        record = {k: np.array([week[k] for week in self.past[:past + now]]) for k in ("sold", "stock", "forecast", "depot")}
        history = pd.DataFrame({"from": np.repeat(back, len(self.item)), "item": np.tile(np.array(items)[self.item], past + now), "place": np.tile(np.array(stores)[self.store], past + now),
                                **{k: record[k].ravel() for k in ("sold", "stock", "forecast")}})
        depot = pd.DataFrame({"from": np.repeat(back, len(items)), "item": np.tile(items, past + now), "stock": record["depot"].ravel()})
        trips = pd.DataFrame([x for x in self.trips if x[2] < 0], columns=["item", "place", "out", "in", "asked", "sent"])
        starts = pd.Series(dates(s, past + 90, -past - 30), range(-past - 30, 60))
        left = trips["out"].map(starts) + pd.to_timedelta(rng.integers(0, 3, len(trips)), unit="D")
        arrived = trips["in"].map(starts) + pd.to_timedelta(rng.integers(0, 4, len(trips)), unit="D")
        shipments = pd.DataFrame({"number": np.arange(len(trips)) + 50001, "item": np.array(items)[trips["item"]], "place": np.array(stores)[trips["place"]],
                                  "left": left, "arrived": arrived.where(trips["in"] < now), "asked": trips["asked"], "sent": trips["sent"]})[trips["out"] < now]
        about = pd.DataFrame({"item": items, "family": FAMILIES[self.family], "class": np.array(["A", "B", "C"])[self.abc]})
        if "case" in s.says:
            about["case"] = self.case
        where = pd.DataFrame({"place": stores, "region": REGIONS[self.region]})
        if "lead" in s.says:
            where["days"] = 7 * self.lead
        files = {"plan": plan, "past": history, "warehouse": depot, "shipments": shipments, "items": about, "places": where}
        if "safety" in s.says:
            files["settings"] = pd.DataFrame({"item": np.array(items)[self.item], "place": np.array(stores)[self.store], "safety": self.shops["safety"]})
        if not hide:
            return files
        self.names, out = {}, {}
        for k, (name, t) in enumerate(files.items()):
            order = [c for c in t if s.across and name == "plan" and c[:2] == "20" or c in ("item", "place", "from", "row")]
            order += [c for c in rng.permutation([c for c in t if c not in order])]
            new = {c: c if c[:2] == "20" else f"{'abcdefg'[k]}{i + 1}" for i, c in enumerate(order)}
            self.names[f"file {k + 1}"] = name, {v: c for c, v in new.items()}
            out[f"file {k + 1}"] = t[order].rename(columns=new)
        if s.across:
            rows = out["file 1"][next(c for c, was in self.names["file 1"][1].items() if was == "row")]
            codes = {r: f"K{j}" for j, r in zip(rng.permutation(10, )[:len(names)], names)}
            self.labels = {v: k for k, v in codes.items()}
            out["file 1"][rows.name] = rows.map(codes)
        return out
