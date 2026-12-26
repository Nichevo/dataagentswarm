"""Made-up importers whose goods come by sea, by air, and sometimes by train.

Sea is slow and cheap, air is fast and dear, and neither is ever on time. A ship leaves once a week, takes a month or two, and now and
then a port is so busy that everything through it is weeks late, for months. A plane takes days, and sometimes waits for customs. So two
shipments that are on their way together are often late together.

The company orders every second week. It has a list that says how long each way takes, and nobody keeps that up to date. If an item looks
like running out before the next ship, something is flown in.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

TODAY = pd.Timestamp("2026-06-01")                      # a Monday
PAST, AHEAD, EVERY = 130, 60, 2                         # weeks. An order every second week
KEPT = 104                                              # weeks in the file
START = 26                                              # the first weeks only bring the company up to speed. No file has them


@dataclass
class Way:
    name: str
    wait: float                                         # days before it leaves
    trip: float                                         # days on the way
    loose: float                                        # how much a trip differs from the next one, as a share
    busy: tuple                                         # how often a week begins a bad time, how many weeks that lasts, and how many days it adds
    freight: float                                      # for one piece, as a share of its price
    leaves: int = 1                                     # days between departures


class Importer:
    def __init__(self, seed, items=40, suppliers=4):
        rng = np.random.default_rng([seed, 11])
        weeks = START + PAST + AHEAD
        self.items, self.weeks, self.now = items, weeks, START + PAST
        self.supplier = np.arange(items) % suppliers
        sea = Way("sea", rng.uniform(6, 14), rng.uniform(35, 60), rng.uniform(.04, .1), (.02, 14, 16), rng.uniform(.04, .1), 7)
        air = Way("air", rng.uniform(1, 4), rng.uniform(2.5, 6), rng.uniform(.15, .3), (.03, 5, 5), rng.uniform(.25, .7))
        train = Way("train", rng.uniform(3, 8), rng.uniform(18, 26), rng.uniform(.06, .12), (.02, 10, 9), rng.uniform(.12, .2), 7)
        self.ways = [sea, air] + [train] * (seed % 3 == 0)
        far = np.exp(rng.normal(0, .15, (suppliers, len(self.ways))))                       # how far each supplier is, by each way
        # How many days each shipment will take: suppliers x ways x days on which it is ordered, and a piece of luck for each item
        days = weeks * 7
        self.takes_wait, self.takes_trip = (np.zeros((items, len(self.ways), days)) for _ in range(2))
        for w, way in enumerate(self.ways):
            extra = np.zeros((suppliers, days + 200))
            for s in range(suppliers):
                often, long, much = way.busy
                for begin in np.flatnonzero(rng.random(weeks) < often):
                    last = max(int(rng.gamma(4, long / 4)), 2) * 7
                    rise = np.minimum(1, np.minimum(np.arange(1, last + 1) / 14, np.arange(last, 0, -1) / 14))
                    at = slice(begin * 7, min(begin * 7 + last, extra.shape[1]))
                    extra[s, at] = np.maximum(extra[s, at], (much * rng.uniform(.5, 1.5) * rise)[:at.stop - at.start])
            offset, s = rng.integers(0, 7, suppliers), self.supplier
            ready = np.arange(days) + np.ceil(rng.gamma(9, way.wait / 9, (items, days)))
            out = np.ceil((ready - offset[s][:, None]) / way.leaves) * way.leaves + offset[s][:, None]
            self.takes_wait[:, w] = out - np.arange(days)
            trip = way.trip * far[s, w][:, None] * np.exp(rng.normal(0, way.loose, (items, days)))
            self.takes_trip[:, w] = np.maximum(np.round(trip + extra[s[:, None], np.minimum(out.astype(int), extra.shape[1] - 1)]), 1)
        # What the list says: the usual time in a good year, rounded to weeks
        self.listed = np.array([[max(np.round((way.wait + way.leaves / 2 + way.trip * far[s, w]) * rng.uniform(.85, 1.02) / 7), 1) for w, way in enumerate(self.ways)] for s in range(suppliers)])[self.supplier]
        # What customers want
        self.rate = np.exp(rng.normal(3.4, .9, items))
        family = rng.integers(0, 4, items)
        self.family = family
        week = (TODAY + pd.to_timedelta(7 * (np.arange(weeks) - self.now), unit="D")).dayofyear.to_numpy() / 365.25
        self.shape = (1 + rng.uniform(.05, .4, (4, 1)) * np.sin(2 * np.pi * (week + rng.uniform(size=(4, 1)))))[family]
        drift = np.exp(np.cumsum(rng.normal(0, .025, (items, weeks)), axis=1))
        self.wanted = rng.poisson(self.rate[:, None] * drift * self.shape).astype(float)
        # Money, for one piece
        self.price = np.round(np.exp(rng.normal(2.5, .8, items)), 2)
        self.margin = np.round(self.price * rng.uniform(.25, .7, items), 2)
        self.freight = np.stack([np.round(self.price * way.freight * rng.uniform(.8, 1.25, items), 2) for way in self.ways], axis=1)
        self.keep = np.round(self.price * .25 / 52, 4)                                     # a year of keeping something costs a quarter of its price
        self.case = np.maximum(np.round(self.rate / 4 / 5) * 5, 1)

    def forecast(self, t, weeks):
        """What the company expects at the start of week t: the average of the last eight weeks, with the time of year."""
        level = self.wanted[:, max(t - 8, 0):t].sum(axis=1) / self.shape[:, max(t - 8, 0):t].sum(axis=1) if t else self.rate
        shape = self.shape[:, t:t + weeks]
        return level[:, None] * np.concatenate([shape, np.repeat(shape[:, -1:], weeks - shape.shape[1], axis=1)], axis=1)

    def begin(self):
        return Books(self, np.round(self.rate * (self.listed[:, 0] + 5)))

    def usual(self, books, t):
        """What the planners of the company do: pieces for each item and way."""
        ways, lead = len(self.ways), self.listed
        say = self.forecast(t, 40)
        until = say.cumsum(axis=1)
        out = np.zeros((self.items, ways))
        out[:, 0] = np.maximum(until[np.arange(self.items), (lead[:, 0] + EVERY + 3).astype(int) - 1] - books.stock - books.open(t), 0)
        fast = lead[:, 1].astype(int)
        due = books.due(t, 40).cumsum(axis=1)
        low = (books.stock[:, None] + due - until)[:, :10]
        low[np.arange(10)[None] < fast[:, None]] = np.inf                                   # nothing can be done about those any more
        out[:, 1] = np.maximum(-low.min(axis=1), 0)
        if ways > 2:
            out[:, 2] = np.where((self.rng_items() == 0) & (out[:, 0] > 0), out[:, 0], 0)   # a few items always come by train
            out[:, 0] = np.where(out[:, 2] > 0, 0, out[:, 0])
        return out

    def rng_items(self):
        return np.arange(self.items) % 5

    def files(self, books, now=None, hide_way=False):
        """What the company hands over on the first day of week `now`."""
        now = self.now if now is None else now
        day, when = now * 7, lambda x: (TODAY + pd.to_timedelta(x - self.now * 7, unit="D"))
        b = books.shipments(day)
        b = b[b.ordered >= day - KEPT * 7]
        t = pd.DataFrame({"number": b.index + 70001, "item": b.item.map(lambda i: f"P{100 + i}"), "supplier": self.supplier[b.item] + 1, "shipped by": [self.ways[w].name for w in b.way],
                          "ordered": when(b.ordered), "planned": when(b.planned), "left": when(b.left).where(b.left < day), "arrived": when(b.arrived).where(b.arrived < day), "pieces": b.amount})
        t["supplier"] = "supplier " + t.supplier.astype(str)
        return t.drop(columns="shipped by") if hide_way else t


class Books:
    """What is in stock, on order and on its way. The same shipment takes equally long, whoever ordered it."""

    def __init__(self, company, stock):
        self.c, self.stock, self.rows = company, stock.astype(float), []
        self.arrives = np.zeros((company.items, company.weeks + 80))
        self.served, self.missed = (np.zeros((company.items, company.weeks)) for _ in range(2))
        self.stocks, self.flown = np.zeros((company.items, company.weeks)), np.zeros((company.items, company.weeks, len(company.ways)))

    def order(self, t, amounts):
        """Pieces for each item and way, rounded up to whole cases."""
        c, day = self.c, t * 7
        amounts = np.ceil(amounts / c.case[:, None] - 1e-9) * c.case[:, None]
        for i, w in zip(*np.nonzero(amounts > 0)):
            left = day + c.takes_wait[i, w, day]
            came = left + c.takes_trip[i, w, day]
            self.rows.append((i, w, day, day + c.listed[i, w] * 7, left, came, amounts[i, w]))
            self.arrives[i, int(came // 7) + 1] += amounts[i, w]                             # can be sold from the next Monday on
            self.flown[i, t, w] += amounts[i, w]

    def shipments(self, day):
        b = pd.DataFrame(self.rows, columns=["item", "way", "ordered", "planned", "left", "arrived", "amount"])
        return b[b.ordered < day]

    def open(self, t):
        return self.arrives[:, t + 1:].sum(axis=1)

    def due(self, t, weeks):
        """What is on order, in the week in which the list says that it comes. What is late should come any day."""
        out = np.zeros((self.c.items, weeks))
        for i, w, day, planned, left, came, amount in self.rows[-3000:]:
            if day < t * 7 <= came:
                out[i, int(np.clip(planned // 7 + 1 - t, 0, weeks - 1))] += amount
        return out

    def unload(self, t):
        self.stock = self.stock + self.arrives[:, t]

    def sell(self, t):
        sold = np.minimum(self.stock, self.c.wanted[:, t])
        self.stock = self.stock - sold
        self.served[:, t], self.missed[:, t], self.stocks[:, t] = sold, self.c.wanted[:, t] - sold, self.stock

    def copy(self):
        new = Books(self.c, self.stock)
        new.rows, new.arrives, new.served, new.missed, new.stocks, new.flown = list(self.rows), self.arrives.copy(), self.served.copy(), self.missed.copy(), self.stocks.copy(), self.flown.copy()
        return new


def until_today(company):
    books = company.begin()
    for t in range(company.now):
        books.unload(t)
        if t % EVERY == 0:
            books.order(t, company.usual(books, t))
        books.sell(t)
    return books


if __name__ == "__main__":
    for seed in (1, 2, 3):
        c = Importer(seed)
        b = until_today(c)
        t = c.files(b)
        late = (t.arrived - t.planned).dt.days
        took = (t.arrived - t.ordered).dt.days
        kept = slice(START, c.now)
        print(seed, len(t), "open", int(t.arrived.isna().sum()), "served", round(b.served[:, kept].sum() / c.wanted[:, kept].sum(), 3), "flown", round(b.flown[:, kept, 1].sum() / b.flown[:, kept].sum(), 3))
        print(took.groupby(t["shipped by"]).describe().round(0).to_string(), "\n later than planned", late.groupby(t["shipped by"]).median().to_dict())
