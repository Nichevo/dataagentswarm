"""Which whole numbers are codes, and which are amounts? Hard if stores have the numbers 0 to 40 and a week has 5 sales, because then every amount is the number of a store too.

    python tests/test_codes.py --seeds 1 2 3 4 5            # a few seconds

Each kind of file is made up in a few ways, and it is known what every column is.
"""
import argparse
import sys
import tempfile

import numpy as np
import pandas as pd
from made_up import READING, put, start, work

WEEKS = pd.date_range("2024-01-01", periods=110, freq="7D")
CODE, AMOUNT = {"thing"}, {"amount", "fixed", "level"}


def cross(**values):
    return pd.MultiIndex.from_product(values.values(), names=list(values)).to_frame(index=False)


def layouts(rng):
    """Each one is a name, the files, and what the columns with whole numbers are."""
    first, stores, items = int(rng.integers(0, 2)), int(rng.integers(12, 50)), int(rng.integers(30, 120))
    store, item = np.arange(first, first + stores), np.arange(first, first + items)
    lists = dict(stores=pd.DataFrame(dict(store=store, town=[f"town {k % 7}" for k in store])), items=pd.DataFrame(dict(item=item, family=[f"family {k % 5}" for k in item])))
    busy = rng.lognormal(0, .8, items)
    sales = cross(week=WEEKS, store=store[:8], item=item[:25])
    sales["units"] = rng.poisson(rng.uniform(.5, 5) * busy[sales.item - first] * (1 + .3 * np.sin(sales.week.dt.dayofyear / 58)))
    yield "sales of each store and item", dict(lists, sales=sales), dict(store=CODE, item=CODE, units=AMOUNT)
    yield "with a price next to it", dict(lists, sales=sales.assign(price=(busy[sales.item - first] * 3 + 1).round(2))), dict(store=CODE, item=CODE, units=AMOUNT)
    one = cross(week=WEEKS, item=item[:25])
    one["units"] = rng.poisson(rng.uniform(4, 12), len(one))
    yield "sales of each item, with stores in another file", dict(lists, sales=one), dict(item=CODE, units=AMOUNT)
    supplier = rng.integers(first, first + stores, items)
    yield "with the store that sends each item", dict(lists, sales=one.assign(sent_by=supplier[one.item - first])), dict(item=CODE, units=AMOUNT)              # what `sent_by` is cannot be told apart from a case size, as it never changes
    many, day = 3000, WEEKS[0] + pd.to_timedelta(np.sort(rng.integers(0, 760, 3000)), unit="D")
    orders = pd.DataFrame(dict(ordered=day, item=rng.choice(item, many, p=busy / busy.sum()), store=rng.choice(store, many), pieces=rng.geometric(rng.uniform(.1, .3), many)))
    orders["pieces"] = orders.pieces.where(orders.pieces < .8 * stores, 1)
    orders["came"] = (orders.ordered + pd.to_timedelta(rng.integers(3, 12, many), unit="D")).where(lambda x: x <= WEEKS[-1])
    yield "orders", dict(lists, orders=orders), dict(store=CODE, item=CODE, pieces=AMOUNT)
    moved = orders.rename(columns=dict(store="from_store")).assign(to_store=rng.choice(store, many))
    first_ones = orders.assign(sent_to=rng.choice(store, many, p=1 / np.arange(1, stores + 1) / (1 / np.arange(1, stores + 1)).sum())).drop(columns="store")
    yield "orders, most of them for the first stores", dict(lists, orders=first_ones), dict(sent_to=CODE, item=CODE, pieces=AMOUNT)
    trips = cross(day=pd.date_range("2025-02-01", periods=330), route=["north", "south", "east"])
    trips["boxes"], trips["driver"] = rng.poisson(200, len(trips)), rng.integers(first, first + 14, len(trips))
    yield "another driver every day", dict(trips=trips, drivers=pd.DataFrame(dict(driver_id=np.arange(first, first + 14), team=["day", "night"] * 7))), dict(route=CODE, driver=CODE, boxes=AMOUNT)
    yield "from one store to another", dict(lists, moved=moved), dict(from_store=CODE, to_store=CODE, item=CODE, pieces=AMOUNT)


def one(seed):
    out = []
    for what, files, truth in layouts(np.random.default_rng(seed)):
        with tempfile.TemporaryDirectory() as folder:
            run = work(start(put(files, folder + "/files"), folder + "/keep", clock=f"{WEEKS[-1] + pd.Timedelta(days=7):%Y-%m-%d} 08:00"), *READING)
            columns = run.read("columns")
        found = columns[columns.file.isin(set(files) - {"stores", "items", "drivers"})].set_index("column").kind
        out.append(dict(seed=seed, what=what, wrong=", ".join(f"{c} is {found.get(c, 'gone')}" for c, kinds in truth.items() if found.get(c) not in kinds)))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    rows = pd.DataFrame([r for seed in parser.parse_args().seeds for r in one(seed)])
    for r in rows[rows.wrong != ""].itertuples():
        print(f"BAD  seed {r.seed}, {r.what}: {r.wrong}")
    print(f"{(rows.wrong == '').sum()} of {len(rows)} files were read as they should")
    return int((rows.wrong != "").any())


if __name__ == "__main__":
    sys.exit(main())
