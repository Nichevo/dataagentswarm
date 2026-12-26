"""Does the swarm understand a file of parcels: how far each one is, which will never come, and when the others will be there?

    python tests/test_parcels.py --seeds 1 2 3                  # made-up parcels, about 15 seconds each
    python tests/test_parcels.py --real FOLDER                  # the five files of the shop Olist, 99,000 real parcels in Brazil, which are public but not ours to hand on

The made-up files have everything that went wrong on the real ones: codes that look like a huge number, a column that says how far a parcel is, orders that were cancelled and stayed open,
a list of customers with one line for each order, dates that are missing in between, and towns with nearly the same name. For the real ones, the files are cut off on an earlier day.
"""
import argparse
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from made_up import whole

from swarm.tools.trips import arrivals

TODAY, DAY = pd.Timestamp("2026-06-14"), pd.Timedelta(days=1)
DATES, FAR = ["ordered", "handed_over", "arrived"], {"North": 4, "South": 7, "East": 11, "West": 18}
REAL = ["order_purchase_timestamp", "order_delivered_carrier_date", "order_delivered_customer_date"]


def made_up(seed, many=6000):
    """The orders as they really go on, the list of customers, and how many days each parcel was late to be written down."""
    rng = np.random.default_rng(seed)
    code = lambda k: "".join(rng.choice(list("0123456789abcdef"), 20)) if k % 50 else f"{k % 9 + 1}e2147483648{k:09x}"                 # the last kind stops pandas
    state = rng.choice(list(FAR), many, p=[.5, .25, .15, .1])
    start = pd.DatetimeIndex(TODAY - DAY * np.sort(rng.integers(-60, 700, many))[::-1])
    month = pd.Series(rng.normal(0, .12, 40).cumsum() * .5)[((start - start.min()).days // 30)].to_numpy()             # some months everything is slow
    first = rng.integers(1, 5, many)
    took = first + np.maximum(np.round(np.array([FAR[s] for s in state]) * np.exp(month + rng.normal(0, .35, many))), 1)
    t = pd.DataFrame(dict(order=[code(k) for k in range(many)], customer=[code(k + 7) for k in range(many)], ordered=start, handed_over=start + first * DAY, arrived=start + took * DAY, promised=start + 30 * DAY))
    never = rng.random(many)
    t.loc[never < .03, ["handed_over", "arrived"]] = pd.NaT
    t.loc[(never > .03) & (never < .04), "arrived"] = pd.NaT                                                            # lost on the way
    t["cancelled"] = never < .03
    town = {s: [f"{a}{b}" for a in (s[:2] + "al", s[:2] + "or", s[:2] + "en") for b in ("ville", "vile", "ton", "tan", "bury", "berg", "burg", "ham")] for s in FAR}
    return t, pd.DataFrame(dict(customer=t.customer, town=[rng.choice(town[s]) for s in state], state=state)).sample(frac=1, random_state=seed)


def until(t, dates, day):
    """The orders as they were written down at the end of a day."""
    t = t[t[dates[0]] < day + DAY].copy()
    for c in dates[1:]:
        t.loc[t[c] >= day + DAY, c] = pd.NaT
    return t


def write(folder, seed):
    t, customers = made_up(seed)
    seen, rng = until(t, DATES, TODAY).reset_index(drop=True), np.random.default_rng(seed + 1)
    seen["status"] = np.select([seen.cancelled, seen.arrived.notna(), seen.handed_over.notna()], ["cancelled", "delivered", "shipped"], "new")
    seen.loc[seen.arrived.notna() & (rng.random(len(seen)) < .01), "handed_over"] = pd.NaT                              # somebody forgot
    seen.drop(columns="cancelled").to_csv(folder / "parcels.csv", index=False, date_format="%Y-%m-%d")
    customers[customers.customer.isin(seen.customer)].to_csv(folder / "customers.csv", index=False)
    return t, seen


def one(seed):
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        (folder / "files").mkdir()
        t, seen = write(folder / "files", seed)
        run = whole(folder / "files", folder / "keep")
        kind = dict(zip(run.read("columns").column, run.read("columns").kind))
        gone, ahead, wait = (x[x.to == "arrived"] for x in (run.read("given_up"), run.read("expected"), run.read("waits")))
        really, open_ = t.arrived[:len(seen)].isna().to_numpy(), seen.arrived.isna().to_numpy()
        at, left = ahead.row.astype(int).to_numpy(), gone.row.astype(int).to_numpy()
        off = (ahead.expected.to_numpy() - t.arrived.to_numpy()[at]) / np.timedelta64(1, "D")
        story, mistakes = run.read("story"), run.read("mistakes")
        return dict(seed=seed, opened=len(run.names()) == 2, state=kind.get("status"), linked=kind.get("customer") == "thing", way=wait.method.iloc[0], given_up=really[left].mean(), of_those=(really & open_)[left].sum() / (really & open_).sum(),
                    only_open=bool(open_[at].all()), off=np.nanmean(np.abs(off)), told=int((story.kind == "gone").sum()), towns=int((mistakes.column == "town").sum()), problems=len(run.read("problems")), held_back=int((run.read("checked").fine == "no").sum()))


def real(folder):
    """The range for each arrival, and for how many come in the next week, on days that nobody chose for their result."""
    read = lambda name: pd.read_csv(next(Path(folder).glob(f"*{name}*.csv")), dtype=str)
    orders = read("orders").merge(read("customers")[["customer_id", "customer_state"]], on="customer_id").merge(
        read("order_items").drop_duplicates("order_id")[["order_id", "seller_id"]].merge(read("sellers")[["seller_id", "seller_state"]], on="seller_id"), on="order_id")
    for c in REAL + ["order_estimated_delivery_date"]:
        orders[c] = pd.to_datetime(orders[c]).dt.normalize()
    out = []
    for day in pd.date_range("2017-07-15", "2018-08-12", freq="21D"):
        seen = until(orders, REAL, day)
        rows, days = arrivals(seen, day, REAL, ["seller_state", "customer_state"])
        came = (orders.loc[seen.index[rows], REAL[-1]] - day).dt.days.to_numpy(float)
        days, came, due = days[there := ~np.isnan(came)], came[there], (seen.order_estimated_delivery_date.iloc[rows[there]] - day).dt.days.to_numpy(float)
        low, middle, high = np.quantile(days, [.1, .5, .9], axis=1)
        least, most = np.quantile((np.round(days) <= 7).sum(axis=0), [.1, .9])
        out.append(dict(day=f"{day:%Y-%m-%d}", on_their_way=len(came), holds=((np.ceil(low) <= came) & (came <= np.ceil(high))).mean(), off=np.abs(middle - came).mean(), promise_off=np.abs(np.maximum(due, 1) - came).mean(),
                        in_a_week=(came <= 7).sum(), least=least, most=most, week_holds=least <= (came <= 7).sum() <= most))
    return pd.DataFrame(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1, 2])
    parser.add_argument("--real")
    args = parser.parse_args()
    pd.set_option("display.width", 250, "display.max_columns", 30)
    if args.real:
        out = real(args.real)
        print(out.round(3).to_string(index=False))
        print(f"\nThe range that should hold 80% of the arrivals holds {out.holds.mean():.0%}. The middle is {out.off.mean():.1f} days off, and the promised day {out.promise_off.mean():.1f}. How many come in a week was inside its range {out.week_holds.sum()} times out of {len(out)}.")
        return 0
    with ProcessPoolExecutor(2) as pool:
        out = pd.DataFrame(list(pool.map(one, args.seeds)))
    print(out.round(3).to_string(index=False))
    fine = out.opened & (out.state == "state") & out.linked & (out.given_up > .9) & (out.of_those > .6) & out.only_open & (out.told == 1) & (out.towns == 0) & (out.problems == 0) & (out.held_back == 0)
    print(f"\n{fine.sum()} of {len(out)} runs went as they should. The parcels that it gave up on really never came in {out.given_up.mean():.0%} of the cases, and the expected day of the others was {out.off.mean():.1f} days off.")
    return int(not fine.all())


if __name__ == "__main__":
    sys.exit(main())
