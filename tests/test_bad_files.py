"""Does the Guard stop a bad file, and let the good ones through?

    python tests/test_bad_files.py --seeds 312 --businesses shops clinic

Files are handed over week after week. A normal week is not perfect either: some numbers of the last weeks are put right afterwards, and somebody changes a line in
a list. Those weeks have to go through. Then one file at a time is damaged in a way that happens, and that has to be stopped, or put right.
"""
import argparse
import shutil
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from made_up import ALL, HERE, READING, as_known, business, put, start, work
import numpy as np
import pandas as pd

sys.path.insert(0, str(HERE / "experiments" / "drp"))
from test_guard import DAMAGE, a_normal_week            # noqa: E402

WEEKS = 6                                               # good weeks in a row


def as_text(files):
    return {n: t.astype(object).where(t.notna(), None).map(lambda v: v if v is None else f"{v:g}" if isinstance(v, float) else str(v)) for n, t in files.items()}


def read(files, keep, folder):
    run = start(put(files, folder / "files"), keep)
    return work(run, *READING, "guard")


def one(job):
    name, seed = job
    files, _ = business(name, seed)
    rng, good, bad = np.random.default_rng([seed, 45]), [], []
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        keep = folder / "keep"
        for back in range(WEEKS, -1, -1):
            week = as_text(as_known(files, back))
            if back < WEEKS:
                week = a_normal_week(week, {n: t for n in run.names() if n in week and len((t := run.table(n)).rows) == len(week[n])}, rng)          # noqa: F821
            run = read(week, keep, folder)
            if back < WEEKS:
                good.append([f"{r.file}: {r.what}" for r in run.read("guarded").itertuples() if r.what])
            if back == 1:
                old = week
                shutil.copytree(keep / "last-good", folder / "week before")
        tables = {n: t for n in run.names() if len((t := run.table(n)).rows) == len(week[n])}
        clean = {n: t.rows for n, t in tables.items()}
        for kind, (what, damage) in DAMAGE.items():
            fits = [n for n, t in tables.items() if n in old and (what == "any" or bool(t.columns("when")) == (what == "dates")) and not (what == "dates" and t.columns("ahead"))]
            for file in rng.permutation(fits):
                files = dict(week)
                if damage is None:
                    del files[file]
                else:
                    broken = damage(week[file], old[file], tables[file], rng)
                    if broken is None or broken.equals(week[file]):
                        continue
                    files[file] = broken
                shutil.rmtree(keep)
                shutil.copytree(folder / "week before", keep / "last-good")
                now = read(files, keep, folder)
                said = now.read("guarded")
                mine = said[(said.file == file) & (said.what != "")]
                held = mine.then.str.contains("last good").any()
                same = lambda a, b: a.shape == b.shape and all(c in a and (a[c].astype(str).to_numpy() == b[c].astype(str).to_numpy()).all() for c in b)
                does = "stopped" if held else "put right" if same(now.table(file).rows, clean[file]) else "put right, but not well" if len(mine) else "let through"
                bad.append(dict(name=name, seed=seed, kind=kind, file=str(file), does=does, why="; ".join(mine.what)))
                break
    return job, good, bad


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[312])
    parser.add_argument("--businesses", nargs="+", default=ALL)
    args = parser.parse_args()
    with ProcessPoolExecutor(4) as pool:
        results = list(pool.map(one, [(n, s) for s in args.seeds for n in args.businesses]))
    weeks = [w for _, good, _ in results for w in good]
    print(f"{len(weeks)} normal weeks in {len(results)} businesses: {sum(map(bool, weeks))} were stopped or changed")
    for job, good, _ in results:
        for w in filter(None, good):
            print("   ", *job, "|", *w)
    bad = pd.DataFrame([r for _, _, b in results for r in b])
    print(pd.crosstab(bad.kind, bad.does, margins=True, margins_name="all").to_string())
    for r in bad[bad.does.isin(["let through", "put right, but not well"])].itertuples():
        print("   ", r.name, r.seed, "|", r.kind, "|", r.file, "|", r.why)


if __name__ == "__main__":
    main()
