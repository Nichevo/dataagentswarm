"""Sharing a number from above out, on real sales files: the total of each region is known, and what did each shop sell of each item?

    python download.py vn1 m5 stores
    python from_above.py             all six files, about eight minutes

It is tried on four stretches of the past, for 12 weeks with a total for every four weeks, and for a whole year with one total. The total is the real one, so whatever
is off comes from the sharing out. The way to do it, and a way of its own for a region, is always picked on the other three stretches. What the brains would have
forecast by themselves is left out here, so this is about the logic only. The last line is for files that do not go back far.
"""
import sys

import numpy as np
import pandas as pd

import m5
import vn1
from stores import BRAINS, TESTS, load

sys.path.insert(0, str(BRAINS))
from allocating import EVENLY, Ways, added_up, choose, comparable, earlier_days, marks_of, off_by, share_out  # noqa: E402

BLOCK, QUARTER, YEAR = 4, 13, 52                            # weeks. What is off is counted per block
WEEK = pd.Timedelta(days=7)


def by_week(rows, target):
    """One column for each series, one row for each week. What is missing was not sold."""
    y = rows.assign(week=rows.timestamp - pd.to_timedelta((rows.timestamp - rows.timestamp.max()).dt.days % 7, "D")).pivot_table(index="week", columns="who", values=target, aggfunc="sum", fill_value=0)
    return y.iloc[1:].clip(lower=0)                         # the first week is often cut short


def from_stores(name, *lists):
    facts, rows = load(TESTS[name])
    return by_week(rows, TESTS[name].target), facts[list(lists)].astype(str)


def shops_of_m5():
    sales = pd.read_csv(m5.FOLDER / "sales_train_evaluation.csv")
    days, facts = sales.iloc[:, 6:].to_numpy(np.float32).T, sales.iloc[:, :6].astype(str)
    weeks = len(days) // 7
    days = days[-weeks * 7:].reshape(weeks, 7, -1).sum(axis=1)
    return pd.DataFrame(days.astype(float), pd.date_range("2011-01-29", periods=sales.shape[1] - 6)[-weeks * 7::7]), facts[["state_id", "store_id", "dept_id"]]


def web_shops():
    sales = vn1.read("Sales")
    facts = sales.index.to_frame(index=False).astype(str)
    return pd.DataFrame(sales.to_numpy(float).T, pd.DatetimeIndex(sales.columns)), facts.assign(place=facts.Client + " " + facts.Warehouse)[["Client", "place"]]


FROM = {                                                    # how to read each file. The first of its lists is the region that the total is about
    "food and household products in 10 supermarkets": shops_of_m5,
    "product families in 54 supermarkets": lambda: from_stores("supermarkets", "state", "store_nbr", "family"),
    "departments in 45 large stores": lambda: from_stores("departments", "Type", "Store", "Dept"),
    "fashion styles in 5 countries": lambda: from_stores("fashion", "country", "category"),
    "whole drug stores": lambda: from_stores("drug stores", "StoreType", "Assortment"),
    "products of many web shops": web_shops,
}


def lists_of(facts):
    """Every way to share a pattern, and the region that each series is in."""
    codes = {c: pd.factorize(facts[c])[0] for c in facts}
    return {"everything": np.zeros(len(facts), int), **codes, "each one": np.arange(len(facts))}, next(iter(codes.values()))


def played(y, day, ahead, period, groupings, region):
    """All the ways to share out from this day on, the real totals, and what was really sold."""
    known, real = y[y.index < day], y[y.index >= day].iloc[:ahead].to_numpy()
    when = np.arange(len(real)) // period
    return Ways(known, 7, y.index[len(known):len(known) + len(real)], groupings), [(when, region, added_up(real, when, region, (when.max() + 1, region.max() + 1)))], real


def tried(y, facts, ahead, period):
    """The marks of each way on every stretch, and what each region was off."""
    marks, apart, (groupings, region) = {}, {}, lists_of(facts)
    for day in earlier_days(y.index[0], y.index[-1] + WEEK, ahead * 7):
        ways, limits, real = played(y, day, ahead, period, groupings, region)
        block = np.arange(len(real)) // BLOCK
        for way in ways.names():
            said = share_out(ways.ask(way), limits)
            marks.setdefault(way, []).append(marks_of(said, real, block))
            apart.setdefault(way, []).append([np.bincount(region, x) for x in off_by(said, real, block)[:2]])
    return comparable(marks), {k: np.array(m) for k, m in comparable(apart).items()}


def a_year_ahead(y, facts, weeks):
    """How far off the next year really was, if only so many weeks before it are known. Everything is chosen on those weeks. The average of up to four starts."""
    off, (groupings, region) = [], lists_of(facts)
    for start in range(len(y) - YEAR, max(len(y) - YEAR - 4 * QUARTER, weeks - 1), -QUARTER):
        known = y.iloc[start - weeks:start]
        way, own, _ = choose(*tried(known, facts, YEAR, YEAR))
        ways, limits, real = played(y.iloc[start - weeks:], y.index[start], YEAR, YEAR, groupings, region)
        asked = {k: ways.ask(k) for k in {way, *own}}
        said = share_out(np.stack([asked[own[g] if own else way][:, i] for i, g in enumerate(region)], axis=1), limits)
        off.append(marks_of(said, real, np.arange(YEAR) // BLOCK)[0])
    return np.mean(off) if off else np.nan


if __name__ == "__main__":
    for name in sys.argv[1:] or FROM:
        y, facts = FROM[name]()
        y = y.set_axis(range(y.shape[1]), axis=1)
        print(f"\n{name}: {y.shape[1]:,} series, {len(y)} weeks, the total is known for each {facts.columns[0]}", flush=True)
        for ahead, period, says in (12, BLOCK, "12 weeks, a total for every four"), (YEAR, YEAR, "a year, with one total"):
            marks, apart = tried(y, facts, ahead, period)
            way, own, off = choose(marks, apart)
            print(f"  {says:34} the brains {off:6.1%} off, evenly {np.mean([m[0] for m in marks[EVENLY]]):6.1%} | {way}" + (f", and {sum(w != way for w in own)} of {len(own)} with a way of their own" if any(w != way for w in own) else ""), flush=True)
        few = {weeks: a_year_ahead(y, facts, weeks) for weeks in (65, 78, 104, 130)}
        print("  the next year, if this many weeks are known:  " + ",  ".join(f"{k}: {v:.1%}" for k, v in few.items() if v == v), flush=True)
