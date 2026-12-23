"""What do shipping and arrival dates add to a target lead time?

40 made-up suppliers each get two orders a week for two years. Every order has a target
lead time, a real shipping date and a real arrival date. Some suppliers ship late, some
goods travel slowly, and about a quarter of the suppliers slow down part-way through.

Two questions, asked every Monday for 11 months:

1. When will each order that has not arrived yet turn up?
2. How long will orders placed from now on take?

    python lead_times.py --seeds 1 2 3 4 5
    python lead_times.py --example              one late supplier, step by step
"""
import argparse
import json
from pathlib import Path

import numpy as np

SUPPLIERS, DAYS, GAP = 40, 730, 3.5     # an order every 3.5 days
FIRST, LAST, RECENT = 300, 640, 91      # Mondays asked about, and how many days back "recent" goes


def make_orders(rng):
    """Dates in days. Order to shipping is the wait, shipping to arrival is the trip."""
    n = int(DAYS / GAP)
    each = lambda low, high: rng.uniform(low, high, (SUPPLIERS, 1))
    some = lambda share: rng.random((SUPPLIERS, 1)) < share
    placed = np.tile(np.arange(n) * GAP, (SUPPLIERS, 1)).round()
    target_wait, target_trip = each(5, 25).round(), each(5, 40).round()
    wait_is = np.where(some(.4), each(1.1, 1.6), each(.8, 1))           # against the target
    trip_is = np.where(some(.3), each(1.1, 1.4), each(.85, 1))
    start = np.where(some(.25), each(FIRST + 60, DAYS - 150), np.inf)
    slower, on_trip = np.where(placed >= start, each(1.3, 1.7), 1), some(.5)
    draw = lambda mean, spread: rng.gamma(1 / spread ** 2, mean * spread ** 2, (SUPPLIERS, n)).round()
    shipped = placed + draw(target_wait * wait_is * np.where(on_trip, 1, slower), each(.2, .6))
    arrived = shipped + draw(target_trip * trip_is * np.where(on_trip, slower, 1), each(.08, .3))
    return dict(placed=placed, shipped=shipped, arrived=arrived, target_wait=target_wait, target_trip=target_trip, slows_on=start[:, 0])


def left_to_run(past, so_far):
    """The middle past duration, among those that lasted longer than this one already has."""
    longer = past[past > so_far]
    return np.median(longer) if len(longer) else so_far + 1


def one_dataset(seed):
    o = make_orders(np.random.default_rng(seed))
    miss, miss_shipped, warned, plan_miss, plan_short = {}, {}, {}, {}, {}
    for monday in range(FIRST, LAST, 7):
        for s in range(SUPPLIERS):
            placed, shipped, arrived = o["placed"][s], o["shipped"][s], o["arrived"][s]
            target = o["target_wait"][s, 0] + o["target_trip"][s, 0]
            here = (arrived < monday) & (arrived >= monday - RECENT)
            left = (shipped < monday) & (shipped >= monday - RECENT)
            whole, waits, trips = (arrived - placed)[here], (shipped - placed)[left], (arrived - shipped)[here]
            for k in np.flatnonzero((placed < monday) & (arrived >= monday)):
                age, on_its_way = monday - placed[k], shipped[k] < monday
                due = placed[k] + target
                by_stage = (shipped[k] + left_to_run(trips, monday - shipped[k]) if on_its_way
                            else placed[k] + left_to_run(waits, age) + np.median(trips))
                guesses = {"target date": due, "usual lead time": placed[k] + left_to_run(whole, age), "using the shipping date": by_stage}
                for name, guess in guesses.items():
                    off = abs(max(guess, monday) - arrived[k])
                    miss.setdefault(name, []).append(off)
                    if on_its_way:
                        miss_shipped.setdefault(name, []).append(off)
                    if 7 <= due - monday < 14:                          # one to two weeks before it is due
                        warned.setdefault(name, []).append((guess > due + 3, arrived[k] > due + 3))
            truth = np.median((arrived - placed)[placed >= monday][:20])
            for name, plan in {"target": target, "middle of recent arrivals": np.median(whole)}.items():
                plan_miss.setdefault(name, []).append(abs(plan - truth))
                if 0 <= monday - o["slows_on"][s] < 70:
                    plan_short.setdefault(name, []).append(truth - plan)
    warnings = {}
    for name in ("usual lead time", "using the shipping date"):         # a target date never warns of anything
        said, late = np.array(warned[name]).T
        warnings[name] = dict(late_orders_seen_coming_percent=100 * said[late].mean(), warnings_that_were_right_percent=100 * late[said].mean())
    late = o["arrived"] - o["placed"] > o["target_wait"] + o["target_trip"]
    average = lambda d: {name: np.mean(v) for name, v in d.items()}
    return dict(orders=int(late.size), orders_later_than_target_percent=100 * late.mean(),
                arrival_date_off_by_days=average(miss), arrival_date_off_by_days_once_shipped=average(miss_shipped),
                orders_more_than_3_days_late=warnings, lead_time_to_plan_with_off_by_days=average(plan_miss),
                plan_too_short_by_days_in_the_10_weeks_after_a_supplier_slows=average(plan_short))


def example(seed=1):
    """The supplier that ships latest against its target, and one of its late orders."""
    o = make_orders(np.random.default_rng(seed))
    seen = o["arrived"] < FIRST
    middle = lambda x, s: np.median(x[s][seen[s]])
    wait, trip = o["shipped"] - o["placed"], o["arrived"] - o["shipped"]
    s = max(range(SUPPLIERS), key=lambda s: middle(wait, s) - o["target_wait"][s, 0])
    print(f"supplier {s}: target {o['target_wait'][s, 0]:.0f} days to ship + {o['target_trip'][s, 0]:.0f} on the way")
    print(f"  really {middle(wait, s):.0f} to ship + {middle(trip, s):.0f} on the way, {middle(wait + trip, s):.0f} in all, "
          f"and 9 in 10 within {np.quantile((wait + trip)[s][seen[s]], .9):.0f}")
    for k in np.flatnonzero((o["placed"][s] > FIRST) & (o["placed"][s] < FIRST + 60)):
        placed, shipped = o["placed"][s, k], o["shipped"][s, k]
        print(f"  order {k}: due on day {o['target_wait'][s, 0] + o['target_trip'][s, 0]:.0f}, expected on day {middle(wait + trip, s):.0f}, "
              f"shipped on day {shipped - placed:.0f} so expected on day {shipped - placed + middle(trip, s):.0f}, arrived on day {o['arrived'][s, k] - placed:.0f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1])
    parser.add_argument("--example", action="store_true")
    parser.add_argument("--save", type=Path, help="file to write the results to")
    args = parser.parse_args()
    if args.example:
        return example()
    results = {f"seed-{seed}": one_dataset(seed) for seed in args.seeds}
    text = json.dumps(json.loads(json.dumps(results, default=float), parse_float=lambda v: round(float(v), 2)), indent=1)
    print(text)
    if args.save:
        args.save.write_text(text + "\n")


if __name__ == "__main__":
    main()
