"""Is "Did it come true?" right about what earlier runs said, and about what came?

    python tests/test_looking_back.py --seed 1031                   # about four minutes

The swarm runs on made-up shops as they were 18, 13, 4 and 1 weeks ago, and today. What really happened is known here, so every line of the last run can be worked out again without the
swarm: what came, how far off each forecast was thing by thing, and which things ran out. What was said is read from the page of the run that said it.
"""
import argparse
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
from made_up import as_known, business, put, whole

from businesses import TODAY                                    # noqa: E402, made_up says where they are
from swarm.tools.tables import Run                              # noqa: E402

WEEKS = (18, 13, 4, 1, 0)
NUMBERS = {"sales.units": ("sales", "units", False), "stock.on_hand": ("stock", "on_hand", True)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=1031)
    args = parser.parse_args()
    results = []

    def check(what, fine, more=""):
        results.append(bool(fine))
        print(f"{'fine' if fine else 'BAD ':5}{what}{f' ({more})' if more != '' else ''}")
    files = business("shops", args.seed)[0]
    truth = {name: files[file][0].assign(thing=lambda t: t.store + ", " + t["item"].astype(str)).pivot(index="when", columns="thing", values=column) for name, (file, column, _) in NUMBERS.items()}
    with tempfile.TemporaryDirectory() as folder:
        keep, runs = Path(folder) / "keep", {}
        for ago in WEEKS:
            runs[ago] = whole(put(as_known(files, ago), Path(folder) / "files"), keep)
            if ago == WEEKS[0]:
                check("the first run has nothing to look back on, and says nothing about it", not len(runs[ago].read("came_true")) and "Did it come true?" not in (runs[ago].folder / "page.html").read_text(encoding="utf-8"))
        last, day_of = runs[0], {TODAY - pd.Timedelta(weeks=ago): ago for ago in WEEKS}
        t, page = last.read("came_true"), (last.folder / "page.html").read_text(encoding="utf-8")
        check("every agent finished", not any("could not finish" in p for run in runs.values() for p in run.read("problems").what))
        check("it looks back on every earlier run, and not on itself", set(t.day) == set(day_of) - {TODAY}, sorted(f"{d:%d %b}" for d in set(t.day)))
        wrong, lines, ranges = [], 0, 0
        for r in t[(t.kind == "forecast") & t.number.isin(list(NUMBERS))].itertuples():
            old, level = runs[day_of[r.day]], NUMBERS[r.number][2]
            real = truth[r.number].loc[lambda y: (y.index > r.day) & (y.index + pd.Timedelta(days=6) <= r.day + pd.Timedelta(days=r.days))]
            file = old.folder / "told" / last.read("told").set_index("number").file[r.number].split("/")[-1]
            lines += 1
            if not np.isclose(real.mean().sum() if level else real.sum().sum(), r.real, rtol=1e-6):
                wrong.append(f"{r.number} of {r.day:%d %b}: {r.real:.0f} came, and it was {real.sum().sum():.0f}")
            if file.exists():
                said = pd.read_pickle(file).loc[real.index].astype(float)
                said.columns = [", ".join(map(str, c)) for c in said.columns]
                add = (lambda x: x.mean()) if level else (lambda x: x.sum())
                off = (add(said) - add(real)[said.columns]).abs().sum() / add(real).sum()
                wrong += [f"{r.number} of {r.day:%d %b}: {r.off:.3f} off, and it was {off:.3f}"] if not np.isclose(off, r.off, atol=1e-4) else []
            if r.whole == "yes":                # all of it has passed, so the total is the one that stood on the page of that run, with its range
                on_page = old.read("slices").query("by == '' and number == @r.number").iloc[0]
                ranges += 1
                wrong += [f"{r.number} of {r.day:%d %b}: said {r.said:.0f}, and the page had {on_page.next:.0f}"] if not np.allclose([r.said, r.low, r.high], [on_page.next, on_page.low, on_page.high], rtol=1e-4) else []
        check("what came, how far off it was and what was said are right in every line about sales and stock", not wrong and lines >= 2 * (len(WEEKS) - 1) and ranges >= 2, "; ".join(wrong[:3]) or f"{lines} lines")
        better = t[(t.kind == "forecast") & (t.number == "sales.units")]
        check("the forecast of the sales was closer than the simplest rule, most of the times", (better.off < better.simple).mean() > .5, f"{(better.off < better.simple).sum()} of {len(better)}")
        wrong, stock = [], truth["stock.on_hand"]
        for r in t[t.kind == "ran out"].itertuples():
            listed = set(runs[day_of[r.day]].read("runs_out").query("not chance < .5").thing)
            past, later = stock[stock.index + pd.Timedelta(days=6) <= r.day], stock[(stock.index + pd.Timedelta(days=6) > r.day) & (stock.index <= min(r.day + pd.Timedelta(days=28), TODAY))]
            empty = (later <= .02 * past.mean()).any() & (past.iloc[-1] > .02 * past.mean())
            mine = (int(empty[list(listed)].sum()), len(listed), int(empty.sum()))
            wrong += [f"{r.day:%d %b}: {r.right:.0f} of {r.of:.0f} and {r.all:.0f} in all, and it was {mine}"] if mine != (r.right, r.of, r.all) else []
        check("the lists of what should run out are counted right", not wrong and (t.kind == "ran out").any(), "; ".join(wrong[:3]))
        check("the page has the part, with the sales first", "Did it come true? On " in page and "for sales (units) in the week after it" in page)
        gone = not (runs[WEEKS[0]].folder / "told").exists() and all((runs[ago].folder / "told").exists() for ago in WEEKS[1:])
        again = whole(put(as_known(files, 0), Path(folder) / "files"), keep).read("came_true")
        same = pd.concat([t, again]).drop_duplicates(keep=False)
        check("what an old run said is taken away when all of it has passed, and what was found about it stays", gone and len(again) == len(t) and not len(same), f"{len(t)} and {len(again)} lines")
    print(f"\n{sum(results)} of {len(results)} are fine")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
