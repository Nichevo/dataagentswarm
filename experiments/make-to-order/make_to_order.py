"""Which items should be made to stock, and which made to order?

A made-up factory makes 1,000 items. A few sell steadily every week, most sell now and
then in lumps. Everything takes 2 weeks to make. The factory can make 8% more than an
average week needs, but the busy season needs 25% more than an average week.

    make to stock   made ahead from a forecast, and orders are filled at once
    make to order   made only when an order comes in, and promised within 3 weeks

Items move from stock to order a group at a time, starting with the lumpiest. For each
mix, safety stock is set so that 98% of the stock items' units are filled at once. No
costs are used: the trade is weeks of finished stock against how many units have to wait.

    python make_to_order.py --seeds 1 2 3 4 5
"""
import argparse
import json
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ITEMS, PAST, WARMUP, AHEAD = 1000, 104, 52, 156     # weeks
MAKE, PROMISE = 2, 3                                # weeks to make, and weeks promised on made-to-order items
SPARE, BUSY, SERVICE = 1.08, .25, .98
LOOK = 40                                           # weeks looked ahead when building stock for the busy season
SHARES = (0, .02, .05, .1, .2, .3, .5, .75, 1)      # share of all units made to order
BIG_BATCH = 7                                       # smallest batch in the second test, in weeks of a typical item's sales


def season(weeks):
    return 1 + BUSY * np.sin(2 * np.pi * np.arange(weeks) / 52)


def make_demand(rng, level, weeks):
    """Orders come at random. Bigger sellers get more orders, so their weeks are steadier."""
    often = .5 * (level / np.median(level)) ** .7                       # orders a week
    orders = rng.poisson(often[:, None] * season(weeks))
    size = (level / often)[:, None] * rng.gamma(np.maximum(orders, 1) * 4) / (np.maximum(orders, 1) * 4)
    return orders * size


def simulate(demand, average, noise, to_order, dial, smallest_batch=0.):
    """Made-to-order items go first each week. Then come the stock items, closest to running out first."""
    weeks, busy = demand.shape[1] - LOOK, season(demand.shape[1])
    capacity = SPARE * average.sum()
    steady = average * ~to_order / max((average * ~to_order).sum(), 1e-9)
    stock, making = average * 3 * ~to_order, [average * ~to_order for _ in range(MAKE)]
    owed, queue = np.zeros(ITEMS), []                   # stock items sold but not delivered, and orders waiting to be made
    filled, wanted, on_time, promised, held, runs = np.zeros(ITEMS), np.zeros(ITEMS), 0., 0., 0., 0

    for week in range(weeks):
        stock = stock + making.pop(0)
        late = np.minimum(stock, owed)
        stock, owed = stock - late, owed - late
        order = demand[:, week]
        given = np.minimum(stock, order)                # for made-to-order items, this uses up what was left of a batch
        stock, waiting = stock - given, order - given
        owed = owed + waiting * ~to_order
        if (waiting * to_order).any():
            queue.append([week, waiting * to_order])
        if week >= WARMUP:
            filled, wanted = filled + given * ~to_order, wanted + order * ~to_order
            on_time, promised = on_time + given[to_order].sum(), promised + order[to_order].sum()

        left, start = capacity, np.zeros(ITEMS)
        while queue and left > 1e-6:                    # orders, oldest first
            since, units = queue[0]
            part = min(1., left / units.sum())
            start, left = start + units * part, left - (units * part).sum()
            if since >= WARMUP and week + MAKE - since <= PROMISE:
                on_time += (units * part).sum()
            if part < 1:
                queue[0][1] = units * (1 - part)
            else:
                queue.pop(0)
        extra = np.where(start > 0, np.maximum(smallest_batch - start, 0), 0)
        extra = extra * min(1., left / max(extra.sum(), 1e-9))
        left -= extra.sum()

        # Stock items: cover the weeks until the next batch, plus safety stock, plus building ahead for the busy season.
        soon, later = busy[week + 1:week + MAKE + 2].sum(), busy[week + MAKE + 2:week + LOOK]
        shortfall = max(np.cumsum(average.sum() * later - capacity).max(), 0)
        target = average * soon + dial * noise * np.sqrt(MAKE + 1) + steady * shortfall
        position = stock + sum(making) - owed
        need = np.where(~to_order & (position < target), np.maximum(target - position, smallest_batch), 0)
        first = np.argsort(position / average)
        fill = np.zeros(ITEMS)
        fill[first] = np.clip(left - (np.cumsum(need[first]) - need[first]), 0, need[first])
        making.append(fill + extra)                     # finished orders leave at once, so only the extra becomes stock
        if week >= WARMUP:
            held, runs = held + stock.sum(), runs + ((start + fill) > 0).sum()
    n = weeks - WARMUP
    return dict(filled_at_once_percent=100 * filled.sum() / wanted.sum() if wanted.any() else None,
                orders_on_time_percent=100 * on_time / promised if promised else None,
                weeks_of_stock=held / n / average.sum(), batches_a_week=runs / n)


def set_safety_stock(world, to_order, smallest_batch):
    """The least safety stock that fills 98% of the stock items' units at once."""
    low, high = -2., 8.
    for _ in range(12 * (not to_order.all())):
        middle = (low + high) / 2
        enough = simulate(*world, to_order, middle, smallest_batch)["filled_at_once_percent"] >= 100 * SERVICE
        low, high = (low, middle) if enough else (middle, high)
    return simulate(*world, to_order, high, smallest_batch)


def one_dataset(seed):
    rng = np.random.default_rng(seed)
    level = np.exp(rng.normal(4, 1.4, ITEMS))
    past, unseen = make_demand(rng, level, PAST), make_demand(rng, level, WARMUP + AHEAD + LOOK)
    average = np.maximum(past.mean(axis=1), .02 * level)
    noise = np.maximum((past / season(PAST)).std(axis=1), .1 * average)

    def mix(ranking, share, smallest_batch=0.):
        order = np.argsort(ranking)
        chosen = np.zeros(ITEMS, bool)
        chosen[order[np.cumsum(average[order]) <= share * average.sum() * (1 + 1e-9)]] = True
        return dict(percent_of_units_to_order=100 * average[chosen].sum() / average.sum(), items_to_order=int(chosen.sum()),
                    **set_safety_stock((unseen, average, noise), chosen, smallest_batch))
    lumpiest, biggest = -noise / average, -average
    return dict(lumpiest_first=[mix(lumpiest, s) for s in SHARES],
                biggest_first=[mix(biggest, s) for s in (.1, .2)],
                lumpiest_first_with_big_batches=[mix(lumpiest, s, BIG_BATCH * np.median(average)) for s in (0, .1, .2)])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1])
    parser.add_argument("--save", type=Path, help="file to write the results to")
    args = parser.parse_args()
    with Pool(min(4, len(args.seeds))) as pool:
        results = {f"seed-{s}": r for s, r in zip(args.seeds, pool.map(one_dataset, args.seeds))}
    text = json.dumps(json.loads(json.dumps(results, default=float), parse_float=lambda v: round(float(v), 2)), indent=1)
    print(text)
    if args.save:
        args.save.write_text(text + "\n")


if __name__ == "__main__":
    main()
