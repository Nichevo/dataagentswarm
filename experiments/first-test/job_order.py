"""Does it matter which job goes first? Replays a finished swarm in two orders.

Each slice always uses the best method finished so far, judged on the choosing weeks.
The costs are the ones measured in the real run, so the ranking knows them in advance.

    python job_order.py --seeds 1 2 3 4
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from score import load
from swarm import CHOOSE, FAMILIES, WEEKS

START = "SeasonalNaive"
SECONDS = [0, 5, 10, 20, 30, 45, 60, 90, 120]


def replay(order, cost, choosing, exam):
    """Error on the exam weeks after each job. A method that covers families counts once all are done."""
    known = pd.DataFrame(np.inf, index=choosing.index, columns=choosing.columns)
    known[START] = choosing[START]
    clock, families, points = 0, 0, []
    for job in [None, *order]:
        if job:
            method, piece = job
            clock += cost[job]
            families += piece.startswith("F")
            if piece.isdigit():
                known.loc[int(piece), method] = choosing.loc[int(piece), method]
            elif piece == "all" or families == FAMILIES:
                known[method] = choosing[method]
        best = known.idxmin(axis=1)
        points.append((clock, sum(exam.loc[k, m] for k, m in best.items())))
    times, errors = zip(*points)
    return np.array(errors)[np.searchsorted(times, SECONDS, side="right") - 1]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1])
    parser.add_argument("--runs", type=Path, default=Path("runs"))
    parser.add_argument("--save", type=Path, help="file to write the results to")
    args = parser.parse_args()
    ranked, shuffled = [], []
    for seed in args.seeds:
        d, jobs, wide = load(args.runs / f"seed-{seed}")
        jobs = jobs[jobs.data == "clean"]
        cost = jobs.groupby(["method", "slice"]).cpu.sum().to_dict()
        methods = sorted(jobs.method.unique())
        wrong = wide[methods].sub(wide.clean.where(wide.start < WEEKS, wide.true), axis=0).abs().mul(wide.price, axis=0)
        rows = wide.start.isin(CHOOSE) & (wide.flag == "")
        choosing = wrong[rows].groupby(wide.chunk[rows]).sum()
        locked = wide.start == WEEKS
        exam = 100 * wrong[locked].groupby(wide.chunk[locked]).sum() / (wide.price * wide.true)[locked].sum()

        value = d.drop_duplicates("uid").groupby("chunk").value.sum()
        share = lambda piece: value[int(piece)] / value.sum() if piece.isdigit() else 1 if piece == "all" else 1 / FAMILIES
        best_first = sorted(cost, key=lambda job: -share(job[1]) / max(cost[job], .02))
        ranked.append(replay(best_first, cost, choosing, exam))
        rng, everything = np.random.default_rng(0), list(cost)
        shuffled.append(np.mean([replay([everything[i] for i in rng.permutation(len(everything))], cost, choosing, exam)
                                 for _ in range(20)], axis=0))
    result = dict(computing_seconds=SECONDS, most_valuable_first=np.mean(ranked, axis=0).round(1).tolist(),
                  random_order=np.mean(shuffled, axis=0).round(1).tolist())
    print(json.dumps(result, indent=1))
    if args.save:
        args.save.write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
