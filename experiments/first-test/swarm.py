"""First test of the DataAgentSwarm idea.

Makes up weekly sales for 60 items in 20 stores, hides some data problems in
them, then lets four worker processes claim small jobs from a shared board (a
SQLite file) until every method has been tried on every slice. One worker is
killed on purpose to check that the others pick up its job.

    python swarm.py --seed 1                 about a minute on 4 cores
    python swarm.py --seed 7 --arima         about 5.5 minutes
    python swarm.py --items 1000 --fast --no-crash      a full-size run: 20 stores by 1,000 items
"""
import argparse
import multiprocessing as mp
import os
import pickle
import sqlite3
import time
import warnings
from pathlib import Path

# One thread per worker, so four workers use four cores. Must be set before numpy loads.
for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMBA_NUM_THREADS"):
    os.environ[name] = "1"

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

WEEKS = 156          # weeks of history the brains may see
HORIZON = 13         # weeks forecast each time; the 13 after WEEKS are the locked exam
CHOOSE = (WEEKS - 39, WEEKS - 26)   # forecast start weeks used to choose methods
REVIEW = WEEKS - 13                 # start of the unseen weeks used only by the reviewer
STORES, ITEMS, FAMILIES = 20, 60, 6
SLICES = 20          # equal slices of items, most valuable first, for the one-item-at-a-time methods
LEASE = 20           # seconds before a silent worker's job is handed to someone else (longer for bigger data)
WORKERS = 4

STATISTICAL = ["SeasonalNaive", "WindowAverage", "SES", "CrostonSBA", "TSB",
               "SeasWindowAvg", "Theta", "SeasTheta", "MSTL", "AutoETS"]
FAST = ["SeasonalNaive", "WindowAverage", "SES", "TSB", "SeasWindowAvg"]
ALSO_ON_RAW = ["SeasonalNaive", "SES", "SeasWindowAvg"]


def make_sales(seed, items=ITEMS):
    """Made-up weekly sales with stockouts, a unit mix-up, lasting drops and new items hidden inside."""
    rng = np.random.default_rng(seed)
    weeks = WEEKS + HORIZON
    t = np.arange(weeks)

    swing = rng.uniform(.1, .6, FAMILIES)
    peak = rng.uniform(0, 52, FAMILIES)
    promo = np.zeros((FAMILIES, weeks), bool)
    for f in range(FAMILIES):
        for year in range(4):
            promo[f, (year * 52 + rng.choice(52, 4, replace=False)).clip(0, weeks - 1)] = True

    item_level = np.exp(rng.normal(2.2, 1.3, items))
    price = np.exp(rng.normal(2.2, .6, items))
    store_size = np.exp(rng.normal(0, .4, STORES))
    trend = rng.normal(0, .0018, items)
    new_items = set(rng.choice(items, 4, replace=False))
    dropped_stores = set(rng.choice(STORES, 2, replace=False))
    mixup_store = int(rng.choice([s for s in range(STORES) if s not in dropped_stores]))

    frames, truth = [], []
    for s in range(STORES):
        for i in range(items):
            f, uid = i % FAMILIES, f"S{s:02d}_I{i:02d}"
            level = item_level[i] * store_size[s] * np.exp(rng.normal(0, .35))
            expected = (level * (1 + swing[f] * np.sin(2 * np.pi * (t - peak[f]) / 52))
                        * np.exp(trend[i] * t) * np.where(promo[f], 1.6, 1))
            if s in dropped_stores:
                expected = expected * np.where(t >= 112, .65, 1)
            start = 100 if i in new_items else 0
            sales = rng.negative_binomial(8, 8 / (8 + expected)).astype(float)
            recorded, stockout = sales.copy(), None
            if level > 5 and rng.random() < .2:
                first = int(rng.integers(start + 10, WEEKS - 6))
                length = int(rng.integers(3, 7))
                recorded[first:first + length] = 0
                stockout = (first, length)
            if s == mixup_store:
                recorded[130:133] *= 12          # units typed in where cases of 12 were expected
            truth.append((uid, stockout, s == mixup_store))
            frames.append(pd.DataFrame(dict(
                uid=uid, store=s, item=i, fam=f, t=t[start:], y=recorded[start:], true=sales[start:],
                expected=expected[start:], promo=promo[f, start:].astype(int), price=price[i])))
    return pd.concat(frames, ignore_index=True), pd.DataFrame(truth, columns=["uid", "stockout", "mixup"])


def repair(d):
    """Data doctor: flag store-wide jumps and long runs of zeros, then draw a line across the gap."""
    d = d.sort_values(["uid", "t"]).copy()
    usual = d.groupby("uid").y.transform(lambda x: x.rolling(13, center=True, min_periods=5).median())
    big = d.y > 5 * usual.clip(lower=1)
    jump = big.groupby([d.store, d.t]).transform("mean") > .4

    zero = d.y == 0
    run = (zero != zero.groupby(d.uid).shift()).cumsum()
    run_length = zero.groupby([d.uid, run]).transform("sum")
    zero_share = zero.groupby(d.uid).transform("mean")
    stockout = zero & (run_length >= 3) & (zero_share < .1)

    d["flag"] = np.where(jump, "jump", np.where(stockout, "stockout", ""))
    kept = d.y.where(d.flag == "")
    d["clean"] = kept.groupby(d.uid).transform(lambda x: x.interpolate(limit_direction="both"))
    return d


def forecast_each(method, d, column, start):
    """One statistical method, fitted to each item and store on its own."""
    from statsforecast import StatsForecast
    from statsforecast import models as m
    model = {
        "SeasonalNaive": lambda: m.SeasonalNaive(52),
        "WindowAverage": lambda: m.WindowAverage(13),
        "SES": lambda: m.SimpleExponentialSmoothingOptimized(),
        "CrostonSBA": lambda: m.CrostonSBA(),
        "TSB": lambda: m.TSB(.1, .1),
        "SeasWindowAvg": lambda: m.SeasonalWindowAverage(52, 2),
        "Theta": lambda: m.OptimizedTheta(1),
        "SeasTheta": lambda: m.OptimizedTheta(52),
        "MSTL": lambda: m.MSTL([52], trend_forecaster=m.AutoETS(1, model="ZZN")),
        "AutoETS": lambda: m.AutoETS(1, model="ZZN"),
        "AutoARIMA": lambda: m.AutoARIMA(season_length=1),
    }[method]()
    history = d[d.t < start][["uid", "t", column]].set_axis(["unique_id", "ds", "y"], axis=1)
    engine = StatsForecast(models=[model], freq=1, n_jobs=1, fallback_model=m.WindowAverage(13))
    return engine.forecast(df=history, h=HORIZON).iloc[:, [0, 1, 2]].set_axis(["uid", "t", "f"], axis=1)


def forecast_together(d, column, start):
    """One LightGBM model for every item in the slice, scaled by each item's own recent level."""
    import lightgbm as lgb
    d = d.sort_values(["uid", "t"])
    y = d[column].where(d.t < start)
    by_item = y.groupby(d.uid)
    level = by_item.transform(lambda x: x.shift(HORIZON).rolling(26, min_periods=4).mean()).clip(lower=.05)

    x = pd.DataFrame(dict(store=d.store, item=d["item"], fam=d.fam, promo=d.promo, woy=d.t % 52, price=d.price))
    for lag in (13, 14, 26, 51, 52, 53):
        x[f"l{lag}"] = by_item.shift(lag) / level
    x["m4"] = by_item.transform(lambda v: v.shift(HORIZON).rolling(4, min_periods=1).mean()) / level
    x["m13"] = by_item.transform(lambda v: v.shift(HORIZON).rolling(13, min_periods=2).mean()) / level
    x["lv"] = level
    x["l52m"] = (x.l51 + x.l52 + x.l53) / 3
    x["p52"] = d.groupby("uid").promo.shift(52)

    train = (d.t < start) & level.notna() & by_item.shift(HORIZON).notna()
    ahead = (d.t >= start) & (d.t < start + HORIZON)
    settings = dict(objective="tweedie", learning_rate=.05, num_leaves=31, min_data_in_leaf=60,
                    feature_fraction=.8, verbose=-1, num_threads=1, seed=1, deterministic=True)
    model = lgb.train(settings, lgb.Dataset(x[train], (y / level)[train], weight=level[train]), 250)
    return pd.DataFrame(dict(uid=d.uid[ahead], t=d.t[ahead],
                             f=(model.predict(x[ahead]) * level[ahead]).clip(lower=0)))


def open_board(path):
    board = sqlite3.connect(path, timeout=60, isolation_level=None)
    board.execute("pragma journal_mode=wal")
    return board


def post_jobs(board, d, methods, everything):
    """One job = one method, one slice of data, one forecast start week. Most valuable slices go first."""
    board.execute("""create table jobs(id integer primary key, method, data, slice, start, priority real,
                     status default 'open', worker, lease real, cpu real, result blob)""")
    value = d.drop_duplicates("uid").groupby("chunk").value.sum()
    share = value / value.sum()
    jobs = [(m, "clean", str(k), share[k]) for m in methods for k in share.index]
    jobs += [(m, "y", str(k), share[k]) for m in ALSO_ON_RAW for k in share.index]
    if everything:
        jobs += [("GBM_all", "clean", "all", .5)]
    jobs += [("GBM_fam", "clean", f"F{f}", .5) for f in range(FAMILIES)]
    for method, column, piece, priority in jobs:
        for start in (*CHOOSE, REVIEW, WEEKS):
            board.execute("insert into jobs(method, data, slice, start, priority) values(?,?,?,?,?)",
                          (method, column, piece, start, priority))


def work(name, folder, crash, lease):
    """A worker: claim the best open job, do it, post the result, repeat until nothing is left."""
    board = open_board(folder / "board.db")
    d = pd.read_pickle(folder / "sales.pkl")
    finished = 0
    while True:
        board.execute("begin immediate")
        job = board.execute("""select id, method, data, slice, start from jobs
                               where status='open' or (status='taken' and lease<?)
                               order by priority desc, id limit 1""", (time.time(),)).fetchone()
        if not job:
            busy = board.execute("select count(*) from jobs where status='taken'").fetchone()[0]
            board.execute("commit")
            if not busy:
                return
            time.sleep(.3)
            continue
        number, method, column, piece, start = job
        board.execute("update jobs set status='taken', worker=?, lease=? where id=?",
                      (name, time.time() + lease, number))
        board.execute("commit")
        if crash and finished == 3:
            os._exit(1)

        began = time.process_time()
        if piece == "all":
            part = d
        elif piece.startswith("F"):
            part = d[d.fam == int(piece[1:])]
        else:
            part = d[d.chunk == int(piece)]
        if method.startswith("GBM"):
            result = forecast_together(part, column, start)
        else:
            result = forecast_each(method, part, column, start)
        board.execute("update jobs set status='done', cpu=?, result=? where id=? and status!='done'",
                      (time.process_time() - began, pickle.dumps(result), number))
        finished += 1


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=1, help="which made-up dataset to use")
    parser.add_argument("--arima", action="store_true", help="also run AutoARIMA, which is very slow")
    parser.add_argument("--fast", action="store_true", help="only the quick methods and one model per family")
    parser.add_argument("--items", type=int, default=ITEMS, help="how many items to make up, in 20 stores")
    parser.add_argument("--no-crash", action="store_true", help="do not kill a worker on purpose")
    parser.add_argument("--runs", type=Path, default=Path("runs"), help="where to keep the results")
    args = parser.parse_args()

    folder = args.runs / (f"seed-{args.seed}" if args.items == ITEMS else f"seed-{args.seed}-items-{args.items}")
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("board.db*"):
        old.unlink()

    d, truth = make_sales(args.seed, args.items)
    d.loc[d.t >= WEEKS, "y"] = np.nan        # lock the exam weeks away before anyone looks
    began = time.time()
    d = repair(d)
    print(f"{d.uid.nunique():,} item and store pairs repaired in {time.time() - began:.0f} seconds")
    recent = d[(d.t >= WEEKS - 52) & (d.t < WEEKS)]
    value = (recent.clean * recent.price).groupby(recent.uid).sum().sort_values(ascending=False)
    d["value"] = d.uid.map(value)
    d["chunk"] = d.uid.map({uid: k * SLICES // len(value) for k, uid in enumerate(value.index)})
    d.loc[d.t >= WEEKS, "clean"] = np.nan    # the repair also draws lines past the end, so blank those
    d.to_pickle(folder / "sales.pkl")
    truth.to_pickle(folder / "truth.pkl")

    board = open_board(folder / "board.db")
    methods = FAST if args.fast else STATISTICAL + (["AutoARIMA"] if args.arima else [])
    post_jobs(board, d, methods, everything=not args.fast)
    lease = LEASE * max(1, args.items // ITEMS)
    began = time.time()
    crew = [mp.Process(target=work, args=(f"worker-{k + 1}", folder, k == WORKERS - 1 and not args.no_crash, lease)) for k in range(WORKERS)]
    for p in crew:
        p.start()
    for p in crew:
        p.join()

    print(f"finished in {time.time() - began:.0f} seconds")
    print(pd.read_sql("select status, count(*) jobs, round(sum(cpu), 1) cpu_seconds from jobs group by 1",
                      board).to_string(index=False))
    print(pd.read_sql("select method, data, round(sum(cpu), 1) cpu_seconds from jobs group by 1, 2 order by 3",
                      board).to_string(index=False))


if __name__ == "__main__":
    main()
