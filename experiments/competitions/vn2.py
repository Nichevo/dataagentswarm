"""VN2, weekly orders for 599 products in shops: stock costs 0.20 a week for each piece, a sale that is missed costs 1, and an order arrives after two weeks.
The recipe was fixed on the weeks before the competition, and the competition was played once.

    python vn2.py                                                             practice on the weeks before the competition
    python files/vn2/vn2-inventory-competition/vn2_play.py vn2.py             the competition itself, with the script of its organiser
"""
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).parent))
from download import ARCHIVES, FILES                            # noqa: E402
from learning import Seen, examples, learn, tell                # noqa: E402

DATA, KEYS = FILES / "vn2" / ARCHIVES["vn2"] / "Data", ["Store", "Product"]
MODELS = [dict(objective="tweedie", tweedie_variance_power=1.2), dict(objective="poisson"), dict(objective="l1")]
STOCK, MISSED = .2, 1.                                          # what a piece costs: a week in stock, and a sale that was missed
AHEAD = 3                                                       # an order that is placed now has to last until the end of the third week
SERVE = .72                                                     # orders are large enough in this share of the futures. Found by practice. The textbook says 1 / 1.2 = .83
FUTURES = 400
PAST, EVERY = 60, 8                                             # weeks. The errors of the last 60 forecasts are kept, and for those the models learned again every 8 weeks


def usual(sales, dates, t, last=13):
    """The benchmark of the competition: the average of the last 13 weeks without the season, times the season."""
    weeks = dates.isocalendar().week.to_numpy().astype(int)[:t + 1]
    season = pd.Series(np.nanmean(sales[:t + 1], 1)).groupby(weeks).mean()
    season /= season.mean()
    base = np.nanmean(sales[t + 1 - last:t + 1] / season.reindex(weeks[-last:]).to_numpy()[:, None], 0)
    ahead = [(dates[0] + pd.Timedelta(weeks=int(t + h))).isocalendar()[1] for h in range(1, 5)]
    return np.nan_to_num(base)[None] * np.array([season.get(w, 1.) for w in ahead])[:, None]


class Forecasts:
    """The average of three models and the benchmark, for the next four weeks. `sales` is weeks x products, and NaN if the shelf was empty."""

    def __init__(self, sales, products, dates):
        self.sales, self.dates, self.models, self.known = sales, dates, {}, {}
        groups = {"all": np.zeros(len(products), int), **{k: pd.factorize(products[k])[0] for k in ("Store", "Product", "Department", "Division", "ProductGroup")}}
        self.seen = Seen(sales, groups, lambda t: (dates[0] + pd.Timedelta(weeks=int(t))).isocalendar()[1])

    def make(self, t, learned):
        """The forecast at the end of week t, with models that learned from what was known at the end of week `learned`."""
        if learned not in self.models:
            rows = examples(self.seen, learned, 4, every=1, back=130, rows=700_000)
            self.models[learned] = [learn(rows, rounds=200, num_leaves=31, **m) for m in MODELS]
        self.known[t] = np.mean([tell(m, self.seen, t, 4) for m in self.models[learned]] + [usual(self.sales, self.dates, t)], 0)
        return self.known[t]


class Orders:
    """Draws what may come from what came of forecasts like this one, plays the stock forward in each of these futures, and takes the smallest order that is enough in SERVE of them."""

    def __init__(self, forecasts, sales):
        self.forecasts, self.sales, self.kept = forecasts, sales, {}

    def like(self, t):
        """What a product looks like at t: how much is expected, how often nothing is sold, and how much its sales jump."""
        f, x = np.maximum(self.forecasts[t][:AHEAD].sum(0), 1e-3), self.sales[max(t - 25, 0):t + 1]
        jump = np.nanstd(x, 0) / np.maximum(np.nanmean(x, 0), .1)
        return f, np.nan_to_num(np.stack([np.log(f), np.nanmean(x > 0, 0), .5 * np.log(np.maximum(jump, .1))]))

    def futures(self, t):
        """What may be sold in each of the next weeks: futures x weeks x products."""
        if t not in self.kept:
            came, looked, size = [], [], []
            for u in range(max(t - AHEAD - PAST, min(self.forecasts)), t - AHEAD + 1):
                f, x = self.like(u)
                real = self.sales[u + 1:u + 1 + AHEAD]
                fine = ~np.isnan(real).any(0) & (f > .02)
                came.append(real[:, fine]), looked.append(x[:, fine]), size.append(self.forecasts[u][:AHEAD].sum(0)[fine])
            came, looked, size = np.concatenate(came, 1), np.concatenate(looked, 1), np.concatenate(size)
            f, mine = self.like(t)
            _, near = cKDTree(looked.T).query(mine.T, k=FUTURES)
            self.kept[t] = np.maximum(came[:, near] * (f[:, None] / np.maximum(size[near], 1e-3))[None], 0).transpose(2, 0, 1)
        return self.kept[t]

    def order(self, t, stock, on_the_way, serve=SERVE):
        may_come, left = self.futures(t), stock[None]
        for h in range(AHEAD - 1):
            left = np.maximum(left + on_the_way[h] - may_come[:, h], 0)
        return np.maximum(np.ceil(np.quantile(may_come[:, AHEAD - 1] - left, serve, axis=0) - .5), 0)


def before_the_competition():
    """The forecasts of the last weeks before the competition, each made with what was known then."""
    keep = FILES / "vn2_past.pkl"
    if keep.exists():
        return pickle.loads(keep.read_bytes())
    sales = pd.read_csv(DATA / "Week 0 - 2024-04-08 - Sales.csv").set_index(KEYS)
    in_stock = pd.read_csv(DATA / "Week 0 - In Stock.csv").set_index(KEYS)[sales.columns]
    products = pd.read_csv(DATA / "Week 0 - Master.csv").set_index(KEYS).loc[sales.index].reset_index()
    Z, last = np.where(in_stock.to_numpy(bool).T, sales.to_numpy(float).T, np.nan), sales.shape[1] - 1
    make = Forecasts(Z, products, pd.DatetimeIndex(sales.columns))
    first = last - PAST
    for t in range(first, last + 1):
        make.make(t, first + (t - first) // EVERY * EVERY)
    keep.write_bytes(pickle.dumps(make.known))
    return make.known


KNOWN = {}


def policy(sales, in_stock, master, state):
    """What the organiser's script asks each week. It hands over what was known in that week, and nothing else."""
    if not KNOWN:
        KNOWN.update(before_the_competition())
    t, Z = sales.shape[1] - 1, np.where(in_stock.to_numpy(bool).T, sales.to_numpy(float).T, np.nan)
    if t not in KNOWN:
        KNOWN[t] = Forecasts(Z, master.reindex(sales.index).reset_index(), pd.DatetimeIndex(sales.columns)).make(t, t)
    state = state.reindex(sales.index)
    way = [state[f"In Transit W+{k}"].to_numpy(float) for k in (1, 2)]
    order = Orders({u: f for u, f in KNOWN.items() if u <= t}, Z).order(t, state["End Inventory"].to_numpy(float), way)
    return pd.Series(order.astype(int), index=sales.index)


def play(order, sales, start, weeks, warm=4):
    """Plays a rule on the past. The first weeks do not count, because the stock at the start is made up."""
    usually = np.nanmean(sales[start - 12:start + 1], 0)
    stock, way, cost = np.ceil(1.4 * usually), [np.ceil(usually)] * 2, []
    for t in range(start, start + weeks):
        new, wanted = order(t, stock, way), np.nan_to_num(sales[t + 1])
        there = stock + way[0]
        stock, way = np.maximum(there - wanted, 0), [way[1], new]
        cost.append(STOCK * stock.sum() + MISSED * np.maximum(wanted - there, 0).sum())
    return np.mean(cost[warm:])


if __name__ == "__main__":
    sales, in_stock = (pd.read_csv(DATA / f"Week 0 - {f}.csv").set_index(KEYS) for f in ("2024-04-08 - Sales", "In Stock"))
    Y = sales.to_numpy(float).T
    Z, last = np.where(in_stock[sales.columns].to_numpy(bool).T, Y, np.nan), len(Y) - 1
    orders = Orders(before_the_competition(), Z)
    for weeks in (30, 14):
        line = "   ".join(f"{serve}: {play(lambda *now: orders.order(*now, serve), Y, last - weeks, weeks):.0f}" for serve in (.65, .7, .72, .75, .8, .83))
        print(f"cost of a week, the last {weeks - 4} weeks before the competition, for each share of the futures   {line}", flush=True)
