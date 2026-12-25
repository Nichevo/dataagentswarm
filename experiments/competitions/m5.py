"""M5, daily sales of 3,049 products in 10 shops of Walmart: the next 28 days. The forecast is the plain average of two that were made in a different way:
one model that learned from all products at once, and the brains of ../any-data, who read the files of each shop without being told what is in them.
The recipe was fixed on three earlier months, and used once on the last 28 days.

    python m5.py model 1913              one model for all products, from the end of day 1913. About 8 minutes with 4 cores
    python m5.py brains 1913 CA_1        the brains on the files of one shop. 1 to 3 minutes for each of the 10 shops
    python m5.py score 1913              the score of both, and of their average. The earlier months end at 1857, 1885 and 1913, the last one at 1941
"""
import os
import pickle
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from download import FILES

FOLDER, AHEAD, THREADS = FILES / "m5", 28, int(os.environ.get("THREADS", 4))
LEVELS = [[], ["state_id"], ["store_id"], ["cat_id"], ["dept_id"], ["state_id", "cat_id"], ["state_id", "dept_id"], ["store_id", "cat_id"], ["store_id", "dept_id"],
          ["item_id"], ["item_id", "state_id"], ["item_id", "store_id"]]


def read():
    """The products, their sales on each day (products x days, the last 28 days included), their price in each week, and the calendar."""
    sales, calendar = pd.read_csv(FOLDER / "sales_train_evaluation.csv"), pd.read_csv(FOLDER / "calendar.csv")
    things, y = sales.iloc[:, 1:6], sales.iloc[:, 6:].to_numpy(np.float32)
    every = pd.read_parquet(FOLDER / "all_days.parquet")
    every = every.set_index([every.dept_id + "_" + every.item_id, "store_id"]).target.loc[pd.MultiIndex.from_frame(things[["item_id", "store_id"]])]
    y = np.hstack([y, np.stack([np.asarray(x[-AHEAD:], np.float32) for x in every])])
    price = pd.read_csv(FOLDER / "sell_prices.csv").pivot(index=["item_id", "store_id"], columns="wm_yr_wk", values="sell_price")
    price = price.reindex(columns=calendar.wm_yr_wk.unique()).loc[pd.MultiIndex.from_frame(things[["item_id", "store_id"]])]
    return things, y, price.to_numpy(np.float32), calendar


def groups(things, by):
    return things.groupby(by, sort=False).ngroup().to_numpy() if by else np.zeros(len(things), int)


def add_up(x, group):
    out = np.zeros((group.max() + 1, x.shape[1]))
    np.add.at(out, group, x)
    return out


class Score:
    """The score of the competition (WRMSSE): twelve levels, from the total to one product in one shop. Large products count more, and jumpy ones are allowed to miss more."""

    def __init__(self, things, y, price, calendar):
        week, days = pd.factorize(calendar.wm_yr_wk)[0], y.shape[1]
        money = (y[:, -AHEAD:] * np.nan_to_num(price[:, week[days - AHEAD:days]])).sum(1)
        self.levels = []
        for by in LEVELS:
            group = groups(things, by)
            total = add_up(y, group)
            jumps, begun = np.diff(total, axis=1) ** 2, np.cumsum(total > 0, axis=1)[:, :-1] > 0
            weight = np.bincount(group, money)
            self.levels.append((group, (jumps * begun).sum(1) / np.maximum(begun.sum(1), 1), weight / weight.sum()))

    def __call__(self, forecast, real):
        return np.array([(w * np.sqrt(((add_up(forecast, g) - add_up(real, g)) ** 2).mean(1) / s)).sum() for g, s, w in self.levels])


class Daily:
    """Everything that is known at the end of day `end`, for the last `keep` days."""

    def __init__(self, things, y, price, calendar, end, keep=1150):
        self.start, self.week = max(end - keep, 0), pd.factorize(calendar.wm_yr_wk)[0]
        self.Y = Y = y[:, self.start:end].T.astype(float)
        self.days, self.series = Y.shape
        up = lambda x: np.vstack([np.zeros((1, x.shape[1])), np.cumsum(x, 0)])
        self.sums, self.some, self.by_weekday = up(Y), up((Y > 0).astype(float)), self.every_seventh(Y)
        last, self.last = np.full(self.series, -10 ** 4), np.empty((self.days, self.series), np.int32)
        for k in range(self.days):
            last = np.where(Y[k] > 0, k, last)
            self.last[k] = last
        ever = np.cumsum(y[:, :end] > 0, axis=1) > 0
        self.first = np.where(ever.any(1), ever.argmax(1), end) - self.start
        self.groups = {}
        for name, by in dict(shelf=["store_id", "dept_id"], item=["item_id"], store=["store_id"], area=["state_id", "cat_id"]).items():
            code = groups(things, by)
            total = add_up(Y.T, code).T
            self.groups[name] = code, up(total), self.every_seventh(total)
        prices = pd.DataFrame(price.T)
        self.price, self.usually, self.highest = price.T, prices.rolling(52, min_periods=1).mean().to_numpy(np.float32), prices.expanding().max().to_numpy(np.float32)
        self.elsewhere = prices.T.groupby(self.groups["item"][0]).transform("mean").T.to_numpy(np.float32)
        date, code = pd.to_datetime(calendar.date), lambda c: pd.factorize(calendar[c].fillna("none"))[0]
        self.calendar = dict(dow=calendar.wday.to_numpy(), dom=date.dt.day.to_numpy(), month=calendar.month.to_numpy(), doy=date.dt.dayofyear.to_numpy(),
                             event=code("event_name_1"), kind=code("event_type_1"), event2=code("event_name_2"))
        self.snap, self.state = calendar[["snap_CA", "snap_TX", "snap_WI"]].to_numpy(), things.state_id.map(dict(CA=0, TX=1, WI=2)).to_numpy()
        self.names = {c: pd.factorize(things[c])[0] for c in ("item_id", "dept_id", "cat_id", "store_id")}

    @staticmethod
    def every_seventh(x):
        out = np.zeros((len(x) + 7, x.shape[1]))
        for k in range(len(x)):
            out[k + 7] = out[k] + x[k]
        return out

    def at(self, t, i, h):
        """What was known at the end of day t about series i, for h days ahead. All three are lists of the same length."""
        mean = lambda w, c=self.sums: (c[t + 1, i] - c[np.maximum(t + 1 - w, 0), i]) / np.minimum(w, t + 1)
        same = t + h - 7 * ((h + 6) // 7) + 7                                              # the last day that was the same day of the week
        weekday = lambda k: (self.by_weekday[same, i] - self.by_weekday[np.maximum(same - 7 * k, same % 7), i]) / np.minimum(k, same // 7)
        near = lambda c, j: (c[np.minimum(t + h - 360, len(c) - 1), j] - c[t + h - 367, j]) / 7                       # a week around the same day of last year
        before = lambda c, j: (c[t - 363, j] - c[t - 391, j]) / 28
        out = {f"m{w}": mean(w) for w in (7, 14, 28, 56, 112, 364)} | {f"d{k}": weekday(k) for k in (4, 8, 26, 1)}
        out |= {"some28": mean(28, self.some), "some112": mean(112, self.some), "since": np.minimum(t - self.last[t, i], 400), "age": np.minimum(t - self.first[i], 1200), "h": h}
        out |= {"year": near(self.sums, i), "year_base": before(self.sums, i)}
        for name, (code, sums, by_weekday) in self.groups.items():
            j = code[i]
            total = lambda w: np.maximum((sums[t + 1, j] - sums[t + 1 - w, j]) / w, 1e-3)
            out |= {f"{name}_7": total(7) / total(28), f"{name}_112": total(28) / total(112), f"{name}_364": total(28) / total(364),
                    f"{name}_dow": (by_weekday[same, j] - by_weekday[same - 56, j]) / 8 / total(56), f"{name}_year": near(sums, j) / np.maximum(before(sums, j), 1e-3)}
        day = self.start + t + h
        w, now = self.week[day], self.week[self.start + t]
        p = self.price[w, i]
        out |= {"price": p, "price_usual": p / self.usually[w, i], "price_max": p / self.highest[w, i], "price_all": p / self.elsewhere[w, i],
                "price_last": p / self.price[np.maximum(w - 1, 0), i], "price_now": p / self.price[now, i]}
        out |= {name: c[day] for name, c in self.calendar.items()}
        out |= {"event_next": self.calendar["event"][np.minimum(day + 1, len(self.week) - 1)], "event_before": self.calendar["event"][day - 1], "snap": self.snap[day, self.state[i]]}
        out |= {name: c[i] for name, c in self.names.items()}
        return np.stack([np.asarray(v, np.float32) for v in out.values()], 1), list(out)

    def examples(self, rows=3_000_000, back=730):
        """Days of the last two years on which a forecast could have been made, with what came. Days before a product was sold there do not count."""
        rng, n = np.random.default_rng(0), int(rows * 1.3)
        i, h = rng.integers(0, self.series, n), rng.integers(1, AHEAD + 1, n)
        t = self.days - 1 - h - rng.integers(0, back, n)
        fine = (t >= 396) & (t > self.first[i]) & ~np.isnan(self.price[self.week[self.start + t + h], i])
        t, i, h = t[fine][:rows], i[fine][:rows], h[fine][:rows]
        return *self.at(t, i, h), self.Y[t + h, i]


def model(end):
    """One model for all products."""
    things, y, price, calendar = read()
    daily = Daily(things, y, price, calendar, end)
    X, names, came = daily.examples()
    learned = lgb.train(dict(objective="tweedie", tweedie_variance_power=1.1, learning_rate=.05, num_leaves=127, min_data_in_leaf=100, feature_fraction=.5, bagging_fraction=.6,
                             bagging_freq=1, lambda_l2=.1, verbose=-1, num_threads=THREADS, max_bin=127, seed=0),
                        lgb.Dataset(X, came, feature_name=names, categorical_feature=["item_id", "dept_id", "cat_id", "store_id", "event", "kind", "event2", "event_next", "event_before"]), 600)
    who = np.arange(daily.series)
    out = [np.maximum(learned.predict(daily.at(np.full(len(who), daily.days - 1), who, np.full(len(who), h))[0], num_threads=THREADS), 0) for h in range(1, AHEAD + 1)]
    np.save(FILES / f"m5_model_{end}.npy", np.stack(out, 1))


def brains(end, store):
    """The brains on the three raw files of one shop, as they were at the end of day `end`. The calendar and the prices go on for 28 days more, as they did for the teams."""
    sys.path.insert(0, str(Path(__file__).parents[1] / "any-data"))
    from answering import Forecaster
    from connecting import Data, connect
    from reading import read as understand
    calendar = pd.read_csv(FOLDER / "calendar.csv").iloc[:end + AHEAD]
    sales, prices = pd.read_csv(FOLDER / "sales_train_evaluation.csv"), pd.read_csv(FOLDER / "sell_prices.csv")
    files = {"calendar": calendar, "sales": sales[sales.store_id == store].reset_index(drop=True).drop(columns=[f"d_{k}" for k in range(end + 1, 1942)]),
             "prices": prices[(prices.store_id == store) & (prices.wm_yr_wk <= calendar.wm_yr_wk.max())].reset_index(drop=True)}
    tables, today = understand(files)
    data = Data(tables, today)
    number = next(n for n in data.numbers("amount", "level") if n.table == "sales")
    forecaster = Forecaster(data, connect(data), ahead=AHEAD)
    out = forecaster.answer(data, number)
    out.columns = out.columns.get_level_values(number.things.index("item_id"))
    print(f"{store}: {forecaster.picks[number]}, expects to miss by {100 * forecaster.promised[number]:.1f}%")
    out.to_pickle(FILES / f"m5_brains_{end}_{store}.pkl")


def results(end):
    things, y, price, calendar = read()
    score, real, model = Score(things, y[:, :end], price, calendar), y[:, end:end + AHEAD], FILES / f"m5_model_{end}.npy"
    many = np.zeros(real.shape)
    for store, who in things.groupby("store_id").groups.items():
        many[who] = pickle.loads((FILES / f"m5_brains_{end}_{store}.pkl").read_bytes()).reindex(columns=things.item_id[who]).fillna(0).to_numpy().T
    ways = {"the last day again and again": np.repeat(y[:, end - 1:end], AHEAD, 1), "the last week again and again": np.tile(y[:, end - 7:end], AHEAD // 7), "the brains": many}
    if model.exists():                          # the separate model, if it was made
        one = np.load(model)
        ways |= {"one model for all products": one, "the average of both": (one + many) / 2}
    for name, f in ways.items():
        s = score(f, real)
        print(f"{name:32}{s.mean():.4f}   total {f.sum() / real.sum():.3f}   levels {' '.join(f'{v:.3f}' for v in s)}")


if __name__ == "__main__":
    dict(model=model, brains=brains, score=results)[sys.argv[1]](int(sys.argv[2]), *sys.argv[3:])
