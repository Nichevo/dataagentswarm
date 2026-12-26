"""VN2 with the forecasts of the swarm: every week it gets the sales as a person would put them in the folder, and picks its own method. The orders are made by the rule of vn2.py,
because the swarm itself only plans orders if its files say who sends what to whom.

    python vn2_swarm.py                                                             practice on the weeks before the competition, about a minute
    python files/vn2/vn2-inventory-competition/vn2_play.py vn2_swarm.py             the competition itself, with the script of its organiser
"""
import pickle
import re
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parents[2])]
from download import FILES                                                          # noqa: E402
from swarm.agents.forecaster import say                                             # noqa: E402
from swarm.methods.seen import Seen                                                 # noqa: E402
from swarm.runner import run as swarm                                               # noqa: E402
from swarm.tools.tables import Run                                                  # noqa: E402
from vn2 import DATA, KEYS, PAST, Orders, play                                      # noqa: E402

SERVE = .7                                                                          # the cheapest share of the futures on the weeks before the competition, both on 26 and on 10 of them
KEPT, PARTS = FILES / "vn2_swarm_past.pkl", 4
KNOWN = {}


def give(sales, master, folder):
    """Three files: what was sold, what each product belongs to, and what kind of store each one is."""
    folder.mkdir(parents=True)
    sales.rename_axis(columns="week").stack().rename("units").astype(int).reset_index().to_csv(folder / "sales.csv", index=False)
    master = master.reset_index()
    for name, key, about in ("products", "Product", ["ProductGroup", "Division", "Department", "DepartmentGroup"]), ("stores", "Store", ["StoreFormat", "Format"]):
        master[[key, *about]].drop_duplicates().to_csv(folder / f"{name}.csv", index=False)


def in_order(said, index):
    """The next four weeks, in the order of the competition. The swarm calls them "store 5" and "product 126", because there are stores and products with the same number."""
    place = {tuple(int(re.search(r"\d+", str(x))[0]) for x in thing): k for k, thing in enumerate(said.columns)}
    return said.to_numpy()[:4][:, [place[tuple(i)] for i in index]]


def ask(sales, master, folder):
    """A whole run of the swarm, on the day after the last week in the file."""
    keep, today = Path(folder) / "keep", pd.Timestamp(sales.columns[-1]) + pd.Timedelta(days=7)
    give(sales, master, Path(folder) / "files")
    keep.mkdir()
    (keep / "settings.csv").write_text("name,value\ndays ahead,28\n")
    return Run(swarm(Path(folder) / "files", keep, today.to_pydatetime(), tell=lambda _: None))


def earlier(folder, method, index, weeks):
    """What this method would have said at the end of earlier weeks."""
    run, out = Run(Path(folder)), {}
    n = run.number("sales.units")
    for back in weeks:
        out[back] = in_order(say(Seen(run, n, run.today - pd.Timedelta(weeks=back)), method), index)
    return out


def before_the_competition(sales, master):
    """The forecast of the swarm at the end of week 0, and what its method would have said in the weeks before."""
    if KEPT.exists():
        return pickle.loads(KEPT.read_bytes())
    last = sales.shape[1] - 1
    with tempfile.TemporaryDirectory() as folder, ProcessPoolExecutor(PARTS) as pool:
        run = ask(sales, master, folder)
        method = run.read("chosen").method.iloc[0]
        print(f"At the end of week 0 the swarm picked: {method}", flush=True)
        known = {last: in_order(run.forecast("sales.units"), sales.index)}
        for some in pool.map(earlier, *zip(*((run.folder, method, sales.index, range(1 + k, PAST + 1, PARTS)) for k in range(PARTS)))):
            known |= {last - back: said for back, said in some.items()}
    KEPT.write_bytes(pickle.dumps(known))
    return known


def policy(sales, in_stock, master, state):
    """What the organiser's script asks each week. It hands over what was known in that week, and nothing else."""
    t, master = sales.shape[1] - 1, master.reindex(sales.index)
    if not KNOWN:
        KNOWN.update(before_the_competition(sales, master))
    if t not in KNOWN:
        with tempfile.TemporaryDirectory() as folder:
            run = ask(sales, master, folder)
            KNOWN[t] = in_order(run.forecast("sales.units"), sales.index)
            print(f"On {sales.columns[-1]} it picked: {run.read('chosen').method.iloc[0]}", flush=True)
    state = state.reindex(sales.index)
    way = [state[f"In Transit W+{k}"].to_numpy(float) for k in (1, 2)]
    order = Orders({u: f for u, f in KNOWN.items() if u <= t}, np.where(in_stock.to_numpy(bool).T, sales.to_numpy(float).T, np.nan)).order(t, state["End Inventory"].to_numpy(float), way, SERVE)
    return pd.Series(order.astype(int), index=sales.index)


if __name__ == "__main__":
    sales, in_stock, master = (pd.read_csv(DATA / f"Week 0 - {f}.csv").set_index(KEYS) for f in ("2024-04-08 - Sales", "In Stock", "Master"))
    Y = sales.to_numpy(float).T
    last, orders = len(Y) - 1, Orders(before_the_competition(sales, master.reindex(sales.index)), np.where(in_stock[sales.columns].to_numpy(bool).T, Y, np.nan))
    for weeks in (30, 14):
        line = "   ".join(f"{serve}: {play(lambda *now: orders.order(*now, serve), Y, last - weeks, weeks):.0f}" for serve in (.65, .7, .72, .75, .8, .83))
        print(f"cost of a week, the last {weeks - 4} weeks before the competition, for each share of the futures   {line}", flush=True)
