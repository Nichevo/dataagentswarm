"""How does the swarm do with real files that anybody can download? It gets what a person would put in the folder, and nothing else.

    python experiments/competitions/download.py stores
    python tests/test_public.py pasta restaurants
    python tests/test_public.py pasta --stretches 1 2 3 4 5 6 7 8 9 10 --alone

Normally it forecasts the stretch just before the published test, so that is practice, and not a mark to be proud of. Next to it is what the experiments make of the same days.
Stretches from 1 on are the ones of the published test. What counts is how far off every single number is, as it is there.
"""
import argparse
import sys
import tempfile
import time
import warnings
from pathlib import Path

from made_up import HERE, put, whole

sys.path.insert(0, str(HERE / "experiments" / "competitions"))
import numpy as np                                      # noqa: E402
import pandas as pd                                     # noqa: E402
import stores                                           # noqa: E402
from swarm.tools.folder import EACH_STEP                # noqa: E402


def version_1(name, stretch):
    test = stores.TESTS[name]
    facts, rows = stores.load(test)
    known, ahead = stores.cut(test, rows, stretch)
    tomorrow = (rows.timestamp[known].max() + pd.Timedelta(days=test.step)).to_pydatetime()              # the files are old, and a person would start it on the day after the last one in them
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        files = put({k: v.astype(object).where(v.notna(), "") for k, v in stores.files(name, test, facts, rows, known, ahead).items()}, folder / "files")
        del facts, rows                                 # the swarm needs the memory
        began = time.time()
        run = whole(files, folder / "keep", [("days ahead", test.ahead * test.step), ("what counts", EACH_STEP)], tomorrow)
        took = time.time() - began
        n = next(n for n in run.numbers("amount", "level") if n.column in ("sales", "orders", "visitors", test.column))
        said, method = run.forecast(str(n)), run.read("chosen").set_index("number").method[str(n)]
        fine, wrong = run.read("checked").fine, run.read("problems").what
    facts, rows = stores.load(test)
    real, who = rows[ahead], stores.things(name, facts)[list(n.things)]
    days = pd.DatetimeIndex(sorted(real.timestamp.unique()))
    if len(n.things) > 1:                               # where stores and departments both run from 1 to 45, the Linker calls them “store 1” and “department 1”
        said.columns = pd.MultiIndex.from_tuples([tuple(x if x in set(who[c]) else x.split(" ", 1)[-1] for c, x in zip(who, names)) for names in said.columns])
    said = said.reindex(days).reindex(columns=pd.MultiIndex.from_frame(who) if len(n.things) > 1 else pd.Index(who.iloc[:, 0])).to_numpy()
    came = np.full(said.shape, np.nan)
    came[days.get_indexer(real.timestamp), real.who] = real[test.target]
    return said, came, f"{method}, {(fine == 'no').sum()} of {len(fine)} lines were stopped by the Story checker, {took:.0f} s", list(wrong)


def main():
    warnings.filterwarnings("ignore")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("names", nargs="+")
    parser.add_argument("--stretches", type=int, nargs="+", default=[0])
    parser.add_argument("--alone", action="store_true", help="without the experiments next to it")
    args = parser.parse_args()
    for name in args.names:
        misses = []
        for stretch in args.stretches:
            said, came, how, wrong = version_1(name, stretch)
            there = ~np.isnan(said)
            miss, lean = stores.off(np.where(there, said, np.nan), np.where(there, came, np.nan))
            misses.append(miss)
            print(f"{name} {stretch}: version 1 is {miss:.1%} off ({lean:+.1%}), and says nothing about {1 - there[~np.isnan(came)].mean():.0%} of the numbers. {how}", *wrong, sep="\n    ", flush=True)
            if not args.alone:
                said, came, tool, seconds = stores.play(name, stretch)
                print(f"    the experiments are {stores.off(said, came)[0]:.1%} off ({tool}, {seconds:.0f} s)", flush=True)
        if len(misses) > 1:
            print(f"{name}: {np.mean(misses):.1%} off on average", flush=True)


if __name__ == "__main__":
    main()
