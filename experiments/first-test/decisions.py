"""Tests five decisions on top of finished test swarms (run swarm.py first).

1. Where is a proper forecast worth the effort, and where will a plain average do?
2. A deciding brain makes that call for each item. Does letting others object help?
3. A buying budget that is too small for everyone: who gets the stock? Needs prices and costs.
4. The warehouse has too little of every item: how should the stores share it? Needs no prices or costs.
5. Explaining instead of forecasting: which stores fell, by how much, and does the answer hold up?

    python decisions.py --seeds 1 2 3 4 7
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from score import load, miss
from swarm import CHOOSE, REVIEW, WEEKS

MODEL, SIMPLE = "GBM_fam", "WindowAverage"
MARGIN = .02            # how much better an objection must be, both to be raised and to be upheld
COVER = 4               # weeks of stock being bought
HOLDING = .15           # share of cost lost on each unit left over


def where_forecasting_pays(exam):
    tier = pd.cut(exam.chunk, [-1, 4, 9, 14, 19], labels=["top quarter", "second", "third", "bottom quarter"])
    sales = (exam.price * exam.true).groupby(tier, observed=True).sum()
    return {name: dict(share_of_sales=100 * sales[name] / sales.sum(),
                       plain_average=miss(rows[SIMPLE], rows), family_model=miss(rows[MODEL], rows),
                       best_possible=miss(rows.expected, rows))
            for name, rows in exam.groupby(tier, observed=True)}


def decide_and_object(d, wide):
    """One decision per item (all its stores): use the family model, or a plain average."""
    item = wide.uid.str[4:]
    actual = wide.true.where(wide.start == WEEKS, wide.clean)
    usable = (wide.start == WEEKS) | (wide.flag == "")
    loss = pd.DataFrame({m: ((actual - wide[m]).abs() * wide.price)[usable] for m in (MODEL, SIMPLE)})
    per = lambda weeks: loss[wide.start.isin(weeks)[usable]].groupby(item[usable]).sum()
    choosing, unseen, exam = per(CHOOSE), per([REVIEW]), per([WEEKS])

    history = d[(d.t < WEEKS) & (d.flag == "")]
    zeros = (history.clean == 0).groupby(history.uid.str[4:]).mean()
    call = pd.Series(np.where(zeros.reindex(exam.index) > .3, SIMPLE, MODEL), exam.index)
    other = call.map({MODEL: SIMPLE, SIMPLE: MODEL})
    cost = lambda table, choice: pd.Series({i: table.loc[i, choice[i]] for i in table.index})

    objects = cost(choosing, other) < (1 - MARGIN) * cost(choosing, call)
    upheld = objects & (cost(unseen, other) < (1 - MARGIN) * cost(unseen, call))
    locked = wide[wide.start == WEEKS]
    total = (locked.price * locked.true).sum()
    error = lambda choice: 100 * cost(exam, choice).sum() / total
    helped = cost(exam, other) < cost(exam, call)
    return dict(items=len(call), sent_to_plain_average=int((call == SIMPLE).sum()),
                objections=int(objects.sum()), upheld=int(upheld.sum()),
                objections_right=int((objects & helped).sum()), upheld_right=int((upheld & helped).sum()),
                decider_alone=error(call), every_objection_wins=error(other.where(objects, call)),
                objections_reviewed=error(other.where(upheld, call)),
                perfect_hindsight=error(exam.idxmin(axis=1)))


def first_weeks(wide, start):
    return wide[(wide.start == start) & (wide.t < start + COVER)]


def possible_futures(wide, need, rng):
    """200 possible demands for each item and store, from how far off past four-week forecasts were.

    Items of similar size share the same spread.
    """
    past = pd.concat([first_weeks(wide, s) for s in (*CHOOSE, REVIEW)])
    past = past[past.flag == ""].groupby(["uid", "start"]).agg(f=(MODEL, "sum"), y=("clean", "sum"))
    edges = [0, 5, 20, 80, np.inf]
    ratios = (past.y / past.f.clip(lower=.5)).groupby(pd.cut(past.f.clip(lower=.5), edges), observed=False).apply(np.array)
    return np.stack([n * rng.choice(ratios.iloc[np.searchsorted(edges, max(n, .5)) - 1], 200) for n in need])


def share_a_budget(wide, seed):
    """Buy four weeks of stock with 70% of the money needed, then sell against what really happened."""
    rng = np.random.default_rng(seed)
    now = first_weeks(wide, WEEKS).groupby("uid").agg(need=(MODEL, "sum"), sold=("true", "sum"), price=("price", "first"))
    margin = pd.Series(rng.uniform(.2, .6, 60), [f"I{i:02d}" for i in range(60)])
    now["cost"] = now.price * (1 - margin.reindex(now.index.str[4:]).to_numpy())
    budget = .7 * (now.need * now.cost).sum()

    def profit(buy):
        sold = np.minimum(buy, now.sold)
        return ((now.price - now.cost) * sold - HOLDING * now.cost * (buy - sold)).sum()

    futures = possible_futures(wide, now.need, rng)

    def greedy(futures, floor=0.0):
        """Give everyone `floor` of their need, then keep buying whatever adds most expected profit per dollar."""
        steps = np.linspace(0, 3, 61)
        plan = now.need.to_numpy()[:, None] * steps
        sold = np.minimum(plan[:, :, None], futures[:, None, :]).mean(axis=2)
        price, cost = now.price.to_numpy()[:, None], now.cost.to_numpy()[:, None]
        value = (price - cost) * sold - HOLDING * cost * (plan - sold)
        gain, spend = np.diff(value, axis=1), np.diff(plan, axis=1) * cost
        worth = gain / spend.clip(1e-9)
        worth[:, :round(floor / steps[1])] = np.inf          # the minimum is bought before anything else
        order = np.argsort(-worth, axis=None, kind="stable")
        order = order[(worth.ravel()[order] > 0) & (np.cumsum(spend.ravel()[order]) <= budget)]
        return pd.Series(np.bincount(order // spend.shape[1], minlength=len(now)) * now.need.to_numpy() * steps[1], now.index)

    equal, certain, unsure = .7 * now.need, greedy(now.need.to_numpy()[:, None]), greedy(futures)
    show = lambda buy: dict(profit=profit(buy), items_with_no_stock=int((buy < .05 * now.need).sum()),
                            units_short=float((now.sold - buy).clip(lower=0).sum()), units_left=float((buy - now.sold).clip(lower=0).sum()))
    promised = ((now.price - now.cost) * np.minimum(certain, now.need)).sum()
    return dict(everyone_gets_70_percent=show(equal), optimised_trusting_forecast=show(certain) | dict(profit_promised=promised),
                optimised_allowing_for_error=show(unsure),
                optimised_with_a_minimum_for_everyone=show(greedy(futures, floor=.4)),
                trade_off=[dict(minimum_percent=round(100 * f),
                                extra_profit_percent=100 * (profit(greedy(futures, floor=f)) / profit(equal) - 1))
                           for f in np.arange(0, .75, .1)])


def share_scarce_stock(wide, seed):
    """The warehouse has 70% of what the stores need of every item for four weeks. Count units sold, not money."""
    now = first_weeks(wide, WEEKS).groupby("uid").agg(need=(MODEL, "sum"), sold=("true", "sum"))
    need, item = now.need.to_numpy(), now.index.str[4:]
    futures = possible_futures(wide, now.need, np.random.default_rng(seed))
    steps = np.linspace(0, 3, 61)
    best, biggest_first = np.zeros(len(now)), np.zeros(len(now))
    for one in np.unique(item):
        stores = np.flatnonzero(item == one)
        stock = .7 * need[stores].sum()
        plan = need[stores, None] * steps
        gain = np.diff(np.minimum(plan[:, :, None], futures[stores, None, :]).mean(axis=2), axis=1) / np.diff(plan, axis=1).clip(1e-9)
        order = np.argsort(-gain, axis=None, kind="stable")             # the next unit goes where it is most likely to sell
        order = order[np.cumsum(np.diff(plan, axis=1).ravel()[order]) <= stock]
        best[stores] = np.bincount(order // gain.shape[1], minlength=len(stores)) * need[stores] * steps[1]
        queue = stores[np.argsort(-need[stores])]
        biggest_first[queue] = np.clip(stock - (np.cumsum(need[queue]) - need[queue]), 0, need[queue])
    show = lambda sent: dict(units_sold=float(np.minimum(sent, now.sold).sum()), stores_and_items_with_no_stock=int((sent < .05 * need).sum()))
    return dict(everyone_gets_70_percent=show(.7 * need), optimised_for_units_sold=show(best), biggest_stores_first=show(biggest_first))


def explain_a_drop(d):
    """Difference in differences: each store's change on last year, against the usual change elsewhere."""
    whole = d[(d.t < WEEKS) & (d.groupby("uid").t.transform("min") == 0)]
    units = whole.pivot_table(index="store", columns="t", values="clean", aggfunc="sum")

    def effect(first, last):
        change = np.log(units.loc[:, first:last].sum(axis=1) / units.loc[:, first - 52:last - 52].sum(axis=1))
        return change - change.median()

    full, early, late = effect(112, 155), effect(112, 133), effect(134, 155)
    usual = 1.4826 * full.abs().median()             # how much ordinary stores differ from each other
    found = full.index[(full.abs() > 4 * usual) & (early.abs() > 3 * usual) & (late.abs() > 3 * usual)]
    step = whole.pivot_table(index="store", columns="t", values="expected", aggfunc="sum")
    really = step.index[step[112] / step[111] < step[112].sum() / step[111].sum() - .2]
    percent = lambda x: 100 * (np.exp(x) - 1)
    return dict(stores_that_really_fell=list(map(int, really)), real_change_percent=-35.0,
                stores_found={int(s): dict(change_percent=percent(full[s]), first_half=percent(early[s]),
                                           second_half=percent(late[s])) for s in found},
                usual_spread_percent=100 * usual)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1])
    parser.add_argument("--runs", type=Path, default=Path("runs"))
    parser.add_argument("--save", type=Path, help="file to write the results to")
    args = parser.parse_args()
    results = {}
    for seed in args.seeds:
        d, _, wide = load(args.runs / f"seed-{seed}")
        results[f"seed-{seed}"] = dict(where_forecasting_pays=where_forecasting_pays(wide[wide.start == WEEKS]),
                                       decide_and_object=decide_and_object(d, wide), share_a_budget=share_a_budget(wide, seed),
                                       share_scarce_stock=share_scarce_stock(wide, seed), explain_a_drop=explain_a_drop(d))
    text = json.dumps(results, indent=1, default=lambda v: v.item())
    text = json.dumps(json.loads(text, parse_float=lambda v: round(float(v), 1)), indent=1)
    print(text)
    if args.save:
        args.save.write_text(text + "\n")


if __name__ == "__main__":
    main()
