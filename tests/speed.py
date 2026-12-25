"""How long does a run take with many things? Nothing else should run on the PC at the same time.

    python tests/speed.py --stores 20 --items 500
"""
import argparse
import tempfile
import time
from pathlib import Path

from made_up import TODAY, put, visible, whole
from businesses import shops
import numpy as np
import pandas as pd


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--stores", type=int, default=20)
    parser.add_argument("--items", type=int, default=500)
    parser.add_argument("--seed", type=int, default=84)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        files, _ = shops(np.random.default_rng(args.seed), args.stores, args.items)
        where = put({n: visible(rows, kinds, TODAY) for n, (rows, kinds) in files.items()}, Path(folder) / "files")
        size = sum(f.stat().st_size for f in where.iterdir()) / 1e6
        for what in ("The first run", "The second run, on the same files"):
            began = time.perf_counter()
            run = whole(where, Path(folder) / "keep")
            print(f"{what}: {time.perf_counter() - began:.0f} seconds for {size:.0f} MB")
            jobs = pd.read_csv(run.folder / "jobs.csv")
            each = jobs.groupby("agent", sort=False).agg(jobs=("seconds", "size"), seconds=("seconds", "sum"), longest=("seconds", "max"), MB=("memory", "max"))
            print(each[each.seconds >= .5].sort_values("seconds", ascending=False).round(1).to_string(), "\n")
        print(run.read("chosen")[["number", "method", "miss"]].to_string(index=False))
        print(*run.read("problems").what, sep="\n")


if __name__ == "__main__":
    main()
