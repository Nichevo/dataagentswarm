"""How much to ship, make and buy: every site planning alone, or one joined-up plan?

A made-up chain, week by week: raw material -> factory -> warehouse -> 20 stores.

    raw material  ordered from a supplier, arrives 6 weeks later, shared by 10 items
    make          takes 2 weeks, needs raw material, and output falls 0-15% short of plan
    ship          warehouse to store takes 1 week, shared out fairly when short

Planning alone, each site reacts to the orders it receives from the next site down.
Planning together, making and buying are worked out from store sales and from all the
stock further down the chain, including stock in transit. Both use the same simple sales
forecast and both are tuned to serve 98% of demand with as little stock as possible.

    python chain.py --seeds 1 2 3 4 5
"""
import argparse
import json
from pathlib import Path

import numpy as np

STORES, ITEMS, MATERIALS = 20, 100, 10
SHIP, MAKE, BUY = 1, 2, 6               # lead times in weeks
WINDOW = 12                             # weeks of history behind each forecast
WARMUP, WEEKS = 40, 196
SERVICE = .98
STORE_DIALS = np.linspace(-.8, 3.2, 11) # safety stock at the stores
UPSTREAM_DIALS = np.linspace(-6, 4, 21) # safety stock for making and buying


def make_demand(rng):
    level = np.exp(rng.normal(2, .9, ITEMS))[:, None] * np.exp(rng.normal(0, .4, STORES))[None]
    drift = np.exp(np.cumsum(rng.normal(0, .04, (WEEKS, ITEMS)), axis=0))     # each item's popularity wanders
    mean = level[None] * drift[:, :, None]
    return rng.negative_binomial(5, 5 / (5 + mean)).astype(float), rng.uniform(.85, 1, (WEEKS, ITEMS))


def by_material(x):
    return x.reshape(MATERIALS, -1).sum(axis=1)


def fair_share(wanted, available):
    """Scale requests down when there is not enough to go round."""
    return np.minimum(1, available / np.maximum(wanted, 1e-9))


def simulate(demand, output, together, store_dial, upstream_dial):
    mean0 = demand[:WINDOW].mean(axis=0)
    shelf, to_store = mean0 * 2, [mean0.copy() for _ in range(SHIP)]
    item0 = mean0.sum(axis=1)
    warehouse, making = item0 * 2, [item0.copy() for _ in range(MAKE)]
    raw, buying = by_material(item0) * 2, [by_material(item0) for _ in range(BUY)]
    sales_seen = [demand[k] for k in range(WINDOW)]
    orders_seen, makes_seen = [item0.copy() for _ in range(WINDOW)], [by_material(item0) for _ in range(WINDOW)]
    met = wanted = stock = 0.
    made, bought = [], []

    for week in range(WINDOW, WEEKS):
        shelf = shelf + to_store.pop(0)
        warehouse = warehouse + making.pop(0)
        raw = raw + buying.pop(0)
        sold = np.minimum(shelf, demand[week])
        shelf = shelf - sold
        sales_seen = sales_seen[1:] + [demand[week]]

        # Ship: top each store up, counting what is already on its way.
        recent = np.array(sales_seen)
        average, noise = recent.mean(axis=0), recent.std(axis=0)
        target = average * (SHIP + 1) + store_dial * noise * np.sqrt(SHIP + 1)
        order = np.maximum(target - shelf - sum(to_store), 0)
        total = order.sum(axis=1)
        shipped = order * fair_share(total, warehouse)[:, None]
        warehouse = warehouse - shipped.sum(axis=1)
        to_store.append(shipped)

        if together:
            seen = recent.sum(axis=2)
            downstream = shelf.sum(axis=1) + sum(to_store).sum(axis=1)
            cover_make, cover_buy = SHIP + MAKE + 2, SHIP + MAKE + BUY + 3
        else:
            orders_seen = orders_seen[1:] + [total]
            seen, downstream = np.array(orders_seen), 0
            cover_make, cover_buy = MAKE + 1, BUY + 1

        # Make: enough to cover the weeks until the next batch could arrive.
        target = seen.mean(axis=0) * cover_make + upstream_dial * seen.std(axis=0) * np.sqrt(cover_make)
        plan = np.maximum(target - warehouse - sum(making) - downstream, 0)
        need = by_material(plan)
        started = plan * np.repeat(fair_share(need, raw), ITEMS // MATERIALS)
        raw = raw - by_material(started)
        making.append(started * output[week])

        # Buy raw material: the same sum, one step further back.
        if together:
            seen = np.array([by_material(x) for x in seen])
            further = by_material(warehouse + sum(making) + downstream)
        else:
            makes_seen = makes_seen[1:] + [need]
            seen, further = np.array(makes_seen), 0
        target = seen.mean(axis=0) * cover_buy + upstream_dial * seen.std(axis=0) * np.sqrt(cover_buy)
        buy = np.maximum(target - raw - sum(buying) - further, 0)
        buying.append(buy)

        if week >= WARMUP:
            met, wanted = met + sold.sum(), wanted + demand[week].sum()
            stock += np.array([shelf.sum(), sum(to_store).sum(), warehouse.sum() + sum(making).sum(), raw.sum()])
            made.append(started.sum())
            bought.append(buy.sum())
    n = WEEKS - WARMUP
    sales = demand[WARMUP:].sum(axis=(1, 2))
    swing = lambda x: np.std(np.diff(x)) / np.std(np.diff(sales))
    return dict(service=100 * met / wanted, weeks_of_stock=stock / n / sales.mean(), make_swing=swing(made), buy_swing=swing(bought))


def one_dataset(seed):
    rng = np.random.default_rng(seed)
    past, unseen = make_demand(rng), make_demand(rng)
    result = {}
    for name, together in (("each_site_alone", False), ("one_joined_up_plan", True)):
        tries = [(a, b, simulate(*past, together, a, b)) for a in STORE_DIALS for b in UPSTREAM_DIALS]
        good = [t for t in tries if t[2]["service"] >= 100 * SERVICE]
        a, b, _ = min(good, key=lambda t: t[2]["weeks_of_stock"].sum())
        r = simulate(*unseen, together, a, b)
        places = dict(zip(("stores", "in_transit_to_stores", "warehouse_and_in_production", "raw_material"), r.pop("weeks_of_stock")))
        result[name] = {**r, "weeks_of_stock": places, "total_weeks_of_stock": sum(places.values()),
                        "store_dial": a, "upstream_dial": b}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1])
    parser.add_argument("--save", type=Path, help="file to write the results to")
    args = parser.parse_args()
    results = {f"seed-{seed}": one_dataset(seed) for seed in args.seeds}
    text = json.dumps(json.loads(json.dumps(results, default=float), parse_float=lambda v: round(float(v), 2)), indent=1)
    print(text)
    if args.save:
        args.save.write_text(text + "\n")


if __name__ == "__main__":
    main()
