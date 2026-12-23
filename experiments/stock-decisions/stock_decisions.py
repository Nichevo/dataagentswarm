"""How much to ship, how much safety stock to hold, and what lead time to plan with.

200 made-up items come from two suppliers who both quote 14 days. One keeps the
promise. The other averages about 19 days and is sometimes very late. Each week the
planner tops every item up to a target:

    ship = sales expected over (planned lead time + 7 days) + safety stock
           - stock on hand - stock in transit

Each way of setting the numbers learns about the items and suppliers from two past years.
It is then run on two new years, with its one dial set so that all of them reach the same
service. The better way needs less stock.

    python stock_decisions.py --seeds 1 2 3 4 5
"""
import argparse
import json
from pathlib import Path

import numpy as np

ITEMS, QUOTED, REVIEW = 200, 14, 7
PAST, WARMUP, AHEAD = 730, 120, 730     # days
SERVICE = .98                           # share of demand, in money, met from stock


def make_items(rng):
    late = np.arange(ITEMS) % 2 == 1                      # every second item comes from the unreliable supplier
    return dict(late=late, mean=np.exp(rng.normal(3, 1, ITEMS)), swing=rng.uniform(.4, 1.6, ITEMS),
                cost=np.exp(rng.normal(1.5, .7, ITEMS)))


def lead_times(rng, late, orders, mean=19, spread=6.5):
    """Actual days from order to arrival. Both suppliers quote 14."""
    steady = np.clip(rng.normal(QUOTED, 1, (len(late), orders)), 10, None)
    shape = np.log(1 + (spread / (mean - 8)) ** 2)
    erratic = 8 + np.exp(rng.normal(np.log(mean - 8) - shape / 2, np.sqrt(shape), (len(late), orders)))
    return np.where(late[:, None], erratic, steady).round().astype(int)


def make_world(rng, items, days, **supplier):
    shape = 1 / items["swing"] ** 2
    demand = rng.gamma(shape[:, None], (items["mean"] / shape)[:, None], (ITEMS, days))
    return demand, lead_times(rng, items["late"], days // REVIEW + 1, **supplier)


def run(target, demand, lead, count_transit=True):
    """Weekly top-up to `target`. Unmet demand is lost. Returns demand met and average stock per item."""
    n, days = demand.shape
    arriving = np.zeros((n, days + lead.max() + 1))
    shelf, moving = target.astype(float).copy(), np.zeros(n)
    met, held, wanted, on_the_way = np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n)
    everyone = np.arange(n)
    for day in range(days):
        shelf += arriving[:, day]
        moving -= arriving[:, day]
        if day % REVIEW == 0:
            ship = np.maximum(target - shelf - (moving if count_transit else 0), 0)
            arriving[everyone, day + lead[:, day // REVIEW]] += ship
            moving += ship
        sold = np.minimum(shelf, demand[:, day])
        shelf -= sold
        if day >= WARMUP:
            met, wanted, held, on_the_way = met + sold, wanted + demand[:, day], held + shelf, on_the_way + moving
    return met, wanted, held / (days - WARMUP), on_the_way / (days - WARMUP)


def service_and_stock(items, result):
    met, wanted, held, _ = result
    return (met * items["cost"]).sum() / (wanted * items["cost"]).sum(), (held * items["cost"]).sum()


def tune(rule, items, world):
    """The smallest setting of a rule's one dial that reaches the service level in this world."""
    low, high = 0., 12.
    for _ in range(16):
        middle = (low + high) / 2
        service, _ = service_and_stock(items, run(rule(middle), *world))
        low, high = (low, middle) if service >= SERVICE else (middle, high)
    return high


def optimiser(items, past, base, noise):
    """Learn from the past what each extra bit of safety stock buys, item by item.

    The dial is how much service a dollar of stock must bring in to be worth holding.
    """
    grid = np.linspace(-.5, 6, 40)
    runs = [run(np.maximum(base + g * noise, 0), *past) for g in grid]
    met = np.array([r[0] for r in runs])
    held = np.array([r[2] for r in runs])
    return lambda dial: np.maximum(base + grid[np.argmax(met * np.exp(dial - 8) - held, axis=0)] * noise, 0)


def one_dataset(seed):
    rng = np.random.default_rng(seed)
    items = make_items(rng)
    past, unseen = make_world(rng, items, PAST), make_world(rng, items, AHEAD)
    average, daily = past[0].mean(axis=1), past[0].std(axis=1)
    late = items["late"]
    by_supplier = lambda f: np.where(late, f(past[1][late]), f(past[1][~late]))
    typical, spread, slow = by_supplier(np.mean), by_supplier(np.std), by_supplier(lambda x: np.quantile(x, .9))
    noise = np.sqrt((typical + REVIEW) * daily ** 2 + (average * spread) ** 2)

    base = average * (typical + REVIEW)
    cover = lambda lead: lambda weeks: average * (lead + REVIEW) + average * 7 * weeks
    rules = {
        "quoted lead time, same weeks of cover for all": cover(QUOTED),
        "padded lead time, same weeks of cover for all": cover(slow),
        "typical lead time, safety stock from each item's own risk": lambda z: base + z * noise,
        "typical lead time, safety stock optimised across items": optimiser(items, past, base, noise),
    }
    result = {}
    for name, rule in rules.items():
        delivered, _ = service_and_stock(items, run(rule(tune(rule, items, past)), *unseen))
        target = rule(tune(rule, items, unseen))
        service, stock = service_and_stock(items, run(target, *unseen))
        result[name] = dict(service=100 * service, stock=stock, service_if_dial_set_on_past=100 * delivered)
        if "own risk" in name:                     # same targets, but forgetting what is already on its way
            service, stock = service_and_stock(items, run(target, *unseen, count_transit=False))
            result["same, but ignoring stock in transit"] = dict(service=100 * service, stock=stock)

    # What would a better deal with the late supplier be worth? Only that supplier's items change.
    deals = {"as today": {}, "5 days faster, just as erratic": dict(mean=14), "same average, half as erratic": dict(spread=3.25)}
    worth = {}
    for name, change in deals.items():
        again = np.random.default_rng(seed + 1000)
        before, after = make_world(again, items, PAST, **change), make_world(again, items, AHEAD, **change)
        a, sd = before[0].mean(axis=1), before[0].std(axis=1)
        mean = np.where(late, before[1][late].mean(), before[1][~late].mean())
        dev = np.where(late, before[1][late].std(), before[1][~late].std())
        n = np.sqrt((mean + REVIEW) * sd ** 2 + (a * dev) ** 2)
        rule = lambda z: a * (mean + REVIEW) + z * n
        met, wanted, held, moving = run(rule(tune(rule, items, after)), *after)
        cost = items["cost"] * late
        worth[name] = dict(service=100 * (met * items["cost"]).sum() / (wanted * items["cost"]).sum(),
                           on_shelf=(held * cost).sum(), in_transit=(moving * cost).sum())
    return dict(planning_rules=result, late_supplier_deals=worth,
                actual_lead_times=dict(steady_mean=past[1][~late].mean(), steady_9_in_10=np.quantile(past[1][~late], .9),
                                       late_mean=past[1][late].mean(), late_9_in_10=np.quantile(past[1][late], .9)))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1])
    parser.add_argument("--save", type=Path, help="file to write the results to")
    args = parser.parse_args()
    results = {f"seed-{seed}": one_dataset(seed) for seed in args.seeds}
    text = json.dumps(json.loads(json.dumps(results, default=float), parse_float=lambda v: round(float(v), 1)), indent=1)
    print(text)
    if args.save:
        args.save.write_text(text + "\n")


if __name__ == "__main__":
    main()
