"""Are the ranges right, and does it pay to ship and fly by them?

    python test_ships.py --seeds 1 2 3                  # about 20 seconds
    python test_ships.py --seeds 1 --example            # what one importer should order today, item by item

Every importer goes on for a year after the first day. Every order day the brains get the files of that day, and nothing else. The same
customers and the same weather meet each way of ordering.
"""
import argparse
import warnings
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from choosing import FLY, advise, surprises
from importer import EVERY, TODAY, Importer, until_today
from trips import HIGH, LOW, Trips

warnings.filterwarnings("ignore", category=DeprecationWarning)
YEAR, FURTHER = 52, 40                                  # weeks that are played, and weeks that each decision looks ahead
WAYS = ("the company itself", "by the list, all by sea", "learned, all by sea", "learned, sea and air", "learned, sea and air, no prices")


def names(company):
    return [f"P{100 + i}" for i in range(company.items)]


def kinds(company):
    """What an order for each item would look like in the list of shipments, for each way."""
    return [pd.DataFrame({"item": names(company), "supplier": [f"supplier {s + 1}" for s in company.supplier], "shipped by": way.name}) for way in company.ways]


def decide(company, books, t, rng, how, by=None):
    table = company.files(books, t)
    trips = Trips(table, TODAY + pd.Timedelta(weeks=t - company.now), by=by)
    off = surprises(company.wanted[:, :t], company.forecast, FURTHER, 100, rng)
    money = {} if "no prices" in how else dict(freight=company.freight, margin=company.margin, keep=company.keep)
    return trips, advise(trips, "item", "pieces", pd.Series(books.stock, names(company)), company.forecast(t, FURTHER), off, kinds(company), EVERY, case=company.case, only=[0] if "all by sea" in how else None, seed=t, **money)


def year(job):
    """What a year brings: the share of what customers wanted that they got, weeks of stock, the share that flew, and what was earned, as a share of what could be earned if everything came by sea in time."""
    seed, how, dear = job
    company, rng, by = Importer(seed), np.random.default_rng(seed), None
    company.margin = np.round(company.margin * dear, 2)
    books = until_today(company)
    for t in range(company.now, company.now + YEAR):
        books.unload(t)
        if t % EVERY == 0:
            if how.startswith("learned"):
                trips, advice = decide(company, books, t, rng, how, by if (t - company.now) % 12 else None)
                by, amounts = trips.by, advice.amounts
            else:
                amounts = company.usual(books, t)
                if how != WAYS[0]:
                    amounts[:, 0], amounts[:, 1:] = amounts[:, 0] + amounts[:, 2:].sum(axis=1), 0
            books.order(t, amounts)
        books.sell(t)
    s = slice(company.now, company.now + YEAR)
    wanted, sold, sent = company.wanted[:, s].sum(axis=1), books.served[:, s].sum(axis=1), books.flown[:, s].sum(axis=1)
    left = books.stock + books.arrives[:, company.now + YEAR:].sum(axis=1)                                  # what is left has already been shipped, and is no loss
    earned = sold @ company.margin - (sent * company.freight).sum() + left @ company.freight[:, 0] - books.stocks[:, s].sum(axis=1) @ company.keep
    return seed, how, dear, sold.sum() / wanted.sum(), books.stocks[:, s].sum() / wanted.sum(), sent[:, 1].sum() / sent.sum(), earned / (wanted @ (company.margin - company.freight[:, 0]))


def moments(job):
    """The ranges at eight moments of the year, for shipments on their way and for items that may run out."""
    seed, hide = job
    company, rng, trips_, risks = Importer(seed), np.random.default_rng(seed), [], []
    books = until_today(company)
    for t in range(company.now, company.now + 45):
        books.unload(t)
        if (t - company.now) % 6 == 0:
            table, today = company.files(books, t, hide), TODAY + pd.Timedelta(weeks=t - company.now)
            trips = Trips(table, today)
            rows, days, _ = trips.arrivals(seed=t)
            real = np.array([books.rows[n - 70001][5] for n in trips.table.number.iloc[rows]]) - t * 7
            low, middle, high = np.quantile(days, [LOW, .5, HIGH], axis=1)
            listed = np.maximum((trips.table.planned.iloc[rows] - today).dt.days.to_numpy(), 1)
            trips_.append((((real >= low) & (real <= high)).mean(), (high - low).mean(), abs(middle - real).mean(), abs(listed - real).mean()))
            if not hide:
                _, advice = decide(company, books, t, rng, "", trips.by)
                later = books.copy()
                later.sell(t)
                for w in range(1, 10):
                    later.unload(t + w)
                    later.sell(t + w)
                risks.append(np.stack([(advice.missed[:, :10] > 0).mean(axis=2).ravel(), (later.missed[:, t:t + 10] > 0).ravel()], axis=1))
        if t % EVERY == 0:
            books.order(t, company.usual(books, t))
        books.sell(t)
    return seed, hide, np.mean(trips_, axis=0), np.concatenate(risks) if risks else None


def example(seed):
    company = Importer(seed)
    books = until_today(company)
    books.unload(company.now)
    trips, a = decide(company, books, company.now, np.random.default_rng(seed), "")
    print(f"What decides how long it takes: {' and '.join(trips.by)}")
    show, slow = np.argsort(-a.too_late, kind="stable")[:12], a.arrives[:, 0]
    print(f"{'item':6}{'in stock':>9}{'on its way':>11}{'gone in weeks':>16}{'sea is there in':>17}{'by sea now':>12}{'by air now':>12}{'sea is too late':>17}")
    for i in show:
        gone = np.where((a.missed[i] > 0).any(axis=0), (a.missed[i] > 0).argmax(axis=0), 99)
        low, high, first, last = (int(np.quantile(x, q)) for x, q in ((gone, LOW), (gone, HIGH), (slow[i], LOW), (slow[i], HIGH)))
        print(f"{names(company)[i]:6}{books.stock[i]:9,.0f}{books.open(company.now)[i]:11,.0f}{f'{low} to {high}' if high < 99 else f'{low} or more':>16}{f'{first} to {last}':>17}{a.amounts[i, 0]:12,.0f}{a.amounts[i, 1]:12,.0f}{a.too_late[i]:17.0%}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    parser.add_argument("--processes", type=int, default=4)
    parser.add_argument("--example", action="store_true")
    a = parser.parse_args()
    if a.example:
        return example(a.seeds[0])
    with ProcessPoolExecutor(a.processes) as pool:
        ranges = list(pool.map(moments, [(s, h) for h in (False, True) for s in a.seeds]))
        years = pd.DataFrame(pool.map(year, [(s, how, dear) for s in a.seeds for dear in (1, 4) for how in WAYS]), columns=["seed", "how", "dear", "served", "weeks", "flown", "earned"])
    for hide in (False, True):
        m = np.mean([r[2] for r in ranges if r[1] == hide], axis=0)
        print(f"When will it arrive? {'No column says how it is shipped' if hide else 'A column says how it is shipped'}: the range holds {m[0]:.0%} and is {m[1]:.0f} days wide. Its middle is {m[2]:.1f} days off, the list {m[3]:.1f}")
    told, real = np.concatenate([r[3] for r in ranges if r[3] is not None]).T
    print("\nWill customers miss something in one of the next ten weeks, if nothing more is ordered?")
    for low, high in ((0, .02), (.02, .1), (.1, .3), (.3, .6), (.6, .9), (.9, 1.01)):
        on = (told >= low) & (told < high)
        print(f"   told {told[on].mean():6.1%}   happened {real[on].mean():6.1%}   ({on.sum():,} times)")
    for dear, text in ((1, "a lost sale costs the margin"), (4, "a lost sale costs four times as much")):
        print(f"\nA year, if {text}")
        for how, r in years[years.dear == dear].groupby("how", sort=False):
            print(f"   {how:34} customers got {r.served.mean():6.1%}   stock {r.weeks.mean():4.1f} weeks   flew {r.flown.mean():5.1%}   earned {r.earned.mean():6.1%} of what was possible")


if __name__ == "__main__":
    main()
