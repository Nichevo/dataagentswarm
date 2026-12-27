"""Items that replace each other, and brand-new ones: are they found, and are their forecasts as good as those of the others?

    python tests/test_item_changes.py --seeds 331 332 333 334

Four items go on under another code, three are new, five were new some time ago, and two stop. The forecasts are marked on 12 weeks that nobody has seen, in blocks of four
weeks, once with what the swarm knows about item changes, and once without it.
"""
import argparse
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from made_up import TODAY, as_known, business, put, start, work
from item_changes import change
import numpy as np
import pandas as pd

from swarm.methods import seen
from swarm.runner import rows
from swarm.agents import forecaster, judge

NUMBER = "sales.units"
begins_slowly = seen.getting_going


def forecast(run, number):
    """The Judge and the Forecaster take turns until this number has a method."""
    judge.begin(run)
    run.kept.clear()
    slot = next(f"{k:03d}" for k, r in enumerate(rows(run.folder / "numbers.csv"), 1) if r["number"] == number)
    forecaster.offer(run, number, slot)
    judge.judge(run, number, slot)
    while asked := rows(run.folder / "tries" / f"{slot}.csv"):
        for a in asked:
            forecaster.answer(run, number, a["method"], a["day"], a["quick"])
        judge.judge(run, number, slot)
    return run.forecast(number)


def one(job):
    seed, knows = job
    files, truth = change(business("shops", seed)[0], "item", np.random.default_rng([seed, 7]))
    with tempfile.TemporaryDirectory() as folder:
        run = work(start(put(as_known(files), Path(folder) / "files"), Path(folder) / "keep"), "opener", "arranger", "linker", "reader", "list_checker", "join_checker", "connector", "successor")
        found = dict(zip(run.read("successors").query("sure >= .5").new, run.read("successors").query("sure >= .5").old))
        if not knows:
            run.write("successors", [])
        seen.getting_going = begins_slowly if knows else lambda *_: None
        said = forecast(run, NUMBER)
    t = files["sales"][0]
    real = t[t.when > TODAY].assign(item=t["item"].astype(str)).pivot_table(index="when", columns=["store", "item"], values="units", aggfunc="sum").reindex(index=said.index).fillna(0)
    said.columns = pd.MultiIndex.from_tuples([tuple(map(str, c)) for c in said.columns])
    everything = said.columns.union(real.columns)
    said, real = (x.reindex(columns=everything).fillna(0).groupby(np.arange(len(x)) // 4).sum() for x in (said, real))
    olds = [old for old, _ in truth["replaced"].values()]
    changed = {*truth["replaced"], *olds, *truth["new"], *truth["stopped"]}
    who = {"took over from another": set(truth["replaced"]), "new": set(truth["new"]), "ended": {*olds, *truth["stopped"]}, "the others": {c for _, c in everything} - changed}
    out = {what: [(said - real).abs().to_numpy()[:, (m := everything.get_level_values(1).isin(list(names)))].sum(), real.to_numpy()[:, m].sum(), said.to_numpy()[:, m].sum()] for what, names in who.items()}
    right = {new: old for new, (old, _) in truth["replaced"].items()}
    return knows, out, sum(found.get(new) == old for new, old in right.items()), len(right), sum(right.get(new) != old for new, old in found.items())


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[331])
    args = parser.parse_args()
    with ProcessPoolExecutor(4) as pool:
        results = list(pool.map(one, [(s, knows) for s in args.seeds for knows in (False, True)]))
    known = [r for r in results if r[0]]
    print(f"Replaced: found {sum(r[2] for r in known)} of {sum(r[3] for r in known)}, and {sum(r[4] for r in known)} that were not there\n")
    print(f"{'Items that':28s}{'off by, without':>18s}{'off by, with':>15s}{'too much, without':>20s}{'too much, with':>17s}")
    for what in known[0][1]:
        cells = [np.sum([r[1][what] for r in results if r[0] == knows], axis=0) for knows in (False, True)]
        if cells[0][1] > 0:
            print(f"{what:28s}{100 * cells[0][0] / cells[0][1]:17.1f}%{100 * cells[1][0] / cells[1][1]:14.1f}%{100 * (cells[0][2] / cells[0][1] - 1):+19.1f}%{100 * (cells[1][2] / cells[1][1] - 1):+16.1f}%")
        else:
            print(f"{what:28s}{'':43s}still {cells[0][2]:,.0f} and {cells[1][2]:,.0f} expected, and nothing came")


if __name__ == "__main__":
    main()
