"""What all tests use: made-up businesses, and a quick way to let some of the agents work on them.

The businesses come from experiments/any-data/businesses.py. For every one of them it is known what really holds, so a test can see if the swarm found it.
"""
import importlib
import shutil
import sys
import warnings
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "experiments" / "any-data")]
warnings.filterwarnings("ignore")

import numpy as np                                      # noqa: E402
import pandas as pd                                     # noqa: E402
from businesses import BUSINESSES, TODAY                # noqa: E402
from test_brains import visible                         # noqa: E402

from swarm.tools.tables import Run                      # noqa: E402

ALL = list(BUSINESSES)
READING = ["opener", "date_reader", "arranger", "linker", "reader"]


def as_known(files, weeks_ago=0):
    """The files as they were some weeks ago. Dates that had not come yet are empty."""
    today = TODAY - pd.Timedelta(weeks=weeks_ago)
    shown = {n: visible(rows, kinds, today) for n, (rows, kinds) in files.items()}
    return {n: t.reset_index(drop=True) for n, t in shown.items() if len(t)}


def business(name, seed):
    """Everything about a made-up business, also what happens later, and what really holds."""
    return BUSINESSES[name](np.random.default_rng(seed))


def put(files, folder):
    folder = Path(folder)
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    for name, rows in files.items():
        rows.to_csv(folder / f"{name}.csv", index=False)
    return folder


def start(files, keep, name="2026-06-29", clock="2026-06-29 08:00", ahead=84):
    """A run without the Runner, to try some of the agents."""
    folder = Path(keep) / "runs" / name
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    pd.DataFrame([("files", files), ("keep", keep), ("clock", clock), ("days ahead", ahead)], columns=["name", "value"]).to_csv(folder / "about.csv", index=False)
    return Run(folder)


def work(run, *agents):
    for agent in agents:
        importlib.import_module("swarm.agents." + agent).work(run)
        run.kept.clear()
    return run


def whole(files, keep, settings=(), now=None):
    """The whole swarm, as a person would start it. Returns the newest run, with everything that the agents wrote."""
    from swarm.runner import run
    keep = Path(keep)
    keep.mkdir(parents=True, exist_ok=True)
    if settings:
        pd.DataFrame(settings, columns=["name", "value"]).to_csv(keep / "settings.csv", index=False)
    return Run(run(files, keep, now, tell=lambda _: None))


if __name__ == "__main__":                              # python tests/made_up.py shops FOLDER
    name, folder, seed = sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1
    if name == "network":                               # suppliers in many countries, plants, warehouses and stores
        sys.path.insert(0, str(HERE / "experiments" / "network"))
        from world import World, spoken, until_today
        files = spoken(World(seed), until_today(World(seed)))
    else:
        files = as_known(business(name, seed)[0])
    where = put(files, Path(folder) / name)
    print(f"The files of a made-up business are in {where}")
