"""Fourteen weekly runs of made-up shops, in which things go wrong on purpose. To see what the page about the swarm makes of it.

    python diary.py folder                  every run is a real one, so this takes some minutes. Nothing else should run next to it

The shops have 200 items in 10 stores, and in 15 from week 9 on. Each week has the files as they would have been on that day.
"""
import multiprocessing as mp
import sys
import time
import warnings
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent)]
import swarm                                                                                # noqa: E402  (this also finds ../any-data)
import numpy as np                                                                          # noqa: E402
import pandas as pd                                                                         # noqa: E402

from businesses import TODAY, shops                                                         # noqa: E402
from running import Runner                                                                  # noqa: E402
from test_brains import visible                                                             # noqa: E402
from test_running import busy_pc, spoiled                                                   # noqa: E402

warnings.filterwarnings("ignore")
WEEKS, STORES, MORE_STORES = 14, 10, 15
RULES = {2: ("brains.csv", "Story checker", "longest (seconds)", "30"),                     # from which week, and what a person writes in which file
         11: ("methods.csv", swarm.VOTE, "allowed", "no"),
         14: ("brains.csv", "Reviewer", "at most at once", "1")}
BUSY, HANGS, GROWS = 6, 8, 9                                                                # another program is at work, a brain hangs, new stores come in


def on_paper(files, day, stores, folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name, (rows, kinds) in files.items():
        rows = visible(rows, kinds, day)
        rows = rows[rows.store.isin([f"S{k + 1}" for k in range(stores)])] if "store" in rows else rows
        rows.to_csv(folder / f"{name}.csv", index=False, date_format="%Y-%m-%d")


def main(folder, seed=81):
    files, _ = shops(np.random.default_rng(seed), MORE_STORES, 200)
    for week in range(1, WEEKS + 1):
        day = TODAY + pd.Timedelta(days=7 * (week - 1 - WEEKS // 2))
        on_paper(files, day, STORES if week < GROWS else MORE_STORES, folder / "files")
        if week in RULES:
            name, line, column, value = RULES[week]
            table = pd.read_csv(folder / "out" / name, dtype=str, keep_default_na=False)
            table.loc[table.iloc[:, 0] == line, column] = value
            table.to_csv(folder / "out" / name, index=False)
        others = [mp.get_context("spawn").Process(target=busy_pc, daemon=True) for _ in range(6 if week == BUSY else 0)]
        for p in others:
            p.start()
        time.sleep(2 if others else 0)
        r = swarm.run(folder / "files", folder / "out", "What stands out", when=day + pd.Timedelta(hours=6, minutes=30), kind=spoiled({("Story checker", "check every claim", "lines 1 to 4"): "hangs"}) if week == HANGS else Runner)
        for p in others:
            p.kill()
        print(f"week {week:2}: {r.runner.took:5.1f} s, {len(r.jobs)} jobs, {r.line['work']:.0f} s of work. {' '.join(r.line['said'][:2])} {r.line['said'][4]} {r.line['said'][5]}", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
