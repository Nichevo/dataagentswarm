"""Is it true what the brains say about "what if"?

    python test_scenarios.py --seeds 34 35 --systems cases cover

The brains get nothing but the files of a company. They say what would have happened with another forecast, another lead time or another
safety stock, and what will happen if it is changed today. Then the same company, with the same customers, really does it, in the
past and in the weeks to come. The files say nothing about that.

What counts is how much a choice changes, so the difference with leaving everything as it is. If a choice moves the stock by half a week,
do the brains say about half a week too?
"""
import argparse
import json
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "any-data"))
import scenarios as s                                                                   # noqa: E402
from findings import Findings                                                           # noqa: E402
from replaying import Played                                                            # noqa: E402
from systems import SYSTEMS, Company                                                    # noqa: E402

warnings.filterwarnings("ignore")


def as_text(files):
    return {k: t.astype(str).replace({"nan": None, "NaT": None}) for k, t in files.items()}


def one(job):
    name, seed = job
    company = Company(name, seed)
    kept, stores = company.system.times[0], len(company.region)
    f = Findings(as_text(company.files()), full=False)
    brains = s.Scenarios(f, own=False)
    mine = np.array([(int(i) - 1000) // 7 * stores + int(p[1:]) - 1 for i, p in zip(f.item, f.place)])
    back = lambda x: np.asarray(x)[np.argsort(mine)]                                       # from the rows of the brains to those of the company
    n, weeks = kept - brains.middle, brains.weeks

    def real(ahead, **changed):
        """What happens in the company, over the same weeks of the past, or over the weeks to come."""
        c = Company(name, seed, **changed)
        get = lambda k: np.array([w[k] for w in (c.past[kept:kept + weeks] if ahead else c.past[kept - n:kept])]).T[mine]
        return Played(get("stock"), get("sold"), c.wanted[mine][:, kept:kept + weeks] if ahead else c.wanted[mine][:, kept - n:kept], None).summary()

    longer = back(brains.longer)
    goal, same = brains.goals
    fixed = dict(forecast=np.array([company.wrong[k] ** -1 for k in range(4)]))              # what the lean really is
    does = {                                                                             # choice: what the company does, all along and from today
        (s.GIVEN, s.NOW, s.NOW): ({}, {}),
        (s.CORRECTED, s.NOW, s.NOW): (fixed, None),
        (s.RIGHT, s.NOW, s.NOW): (dict(without=("error",)), None),
        (s.GIVEN, s.SLOWER, s.NOW): (dict(truck=1), dict(changes=((0, "truck", None, 1),))),
        (s.GIVEN, s.FASTER, s.NOW): (dict(truck=-1), dict(changes=((0, "truck", None, -1),))),
        (s.GIVEN, s.ON_TIME, s.NOW): (dict(without=("late",)), dict(changes=tuple((0, "late", k, 0) for k in np.flatnonzero(company.late)))),
        (s.GIVEN, s.COUNTED, s.NOW): (dict(truck=longer, changes=tuple((-999, "late", k, 0) for k in np.flatnonzero(company.late))),
                                      dict(changes=((0, "truck", None, longer), *((0, "late", k, 0) for k in np.flatnonzero(company.late))))),
        (s.GIVEN, s.NOW, s.HALF): (dict(safety=.5), dict(changes=((0, "safety", None, .5),))),
        (s.GIVEN, s.NOW, s.MORE): (dict(safety=1.5), dict(changes=((0, "safety", None, 1.5),))),
    }
    for forecast, trips, safety in ((s.GIVEN, s.NOW, goal), (s.GIVEN, s.NOW, same), (s.CORRECTED, s.NOW, same), (s.GIVEN, s.SLOWER, same)):
        if trips in brains.trips:
            line = lambda until: back(brains.best_line(brains.goals[safety], forecast, trips, until))
            extra = (fixed if forecast == s.CORRECTED else {}) | (dict(truck=1) if trips == s.SLOWER else {})
            does[forecast, trips, safety] = extra | dict(line=line(brains.middle)), None if forecast == s.CORRECTED else dict(changes=((0, "line", None, line(None)), *(((0, "truck", None, 1),) if trips == s.SLOWER else ())))
    month = f.week != "week"
    does = {(a, b.replace("a week", f"a {f.week}") if month else b, c): v for (a, b, c), v in does.items()}
    out = []
    for key, (then, soon) in does.items():
        if key[0] not in brains.forecasts or key[1] not in brains.trips:
            continue
        says = brains.play(*key)
        enough = then | dict(without=(*then.get("without", ()), "short"))
        out.append(dict(system=name, seed=seed, choice=key, past=says.past.summary(), past_real=real(False, **then), enough=brains.play(*key, supply=s.ENOUGH, coming=False).past.summary() if s.ENOUGH in brains.supply else None, enough_real=real(False, **enough),
                        ahead=says.ahead(), spread=[p.summary() for p in says.coming], ahead_real=real(True, **soon) if soon is not None else None))
    return job, out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[34, 35])
    parser.add_argument("--systems", nargs="+", default=list(SYSTEMS))
    parser.add_argument("--processes", type=int, default=4)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    with ProcessPoolExecutor(args.processes) as pool:
        results = [r for _, out in pool.map(one, [(n, k) for k in args.seeds for n in args.systems]) for r in out]
    if args.save:
        args.save.write_text(json.dumps(results, default=float))
    show(results)


def show(results):
    asis = {(r["system"], r["seed"]): r for r in results if tuple(r["choice"]) == (s.GIVEN, s.NOW, s.NOW)}
    for when, words in (("past", "The past, next to what really happened"), ("enough", "The past, if the warehouse always had enough"), ("ahead", "The weeks to come, if it is changed today")):
        rows = []
        for r in results:
            if r[when] is None or r[f"{when}_real"] is None:
                continue
            now, a, b = asis[r["system"], r["seed"]], r[when], r[f"{when}_real"]
            choice = " + ".join(x.replace("a month", "a week") for x in r["choice"] if x not in (s.GIVEN, s.NOW)) or "nothing is changed"
            rows.append(dict(choice=choice, **{f"{k} {w}": x[k] for k in ("stock", "empty", "served") for w, x in (("says", a), ("real", b))},
                             **{f"{k} moves {w}": x[k] - y[k] for k in ("stock", "empty", "served") for w, x, y in (("says", a, now[when]), ("real", b, now[f"{when}_real"]))}))
        t = pd.DataFrame(rows)
        if not len(t):
            continue
        print(f"\n{words}\n{'':68s}{'companies':>10s} | {'stock, in weeks':^15s} | {'shelves empty':^15s} | {'served':^15s}\n{'':78s} | {'brains':>7s}{'real':>8s} | {'brains':>7s}{'real':>8s} | {'brains':>7s}{'real':>8s}")
        for choice, g in t.groupby("choice", sort=False):
            m = g.mean(numeric_only=True)
            print(f"{choice:68s}{len(g):10d} | {m['stock says']:7.2f}{m['stock real']:8.2f} | {100 * m['empty says']:6.1f}%{100 * m['empty real']:7.1f}% | {100 * m['served says']:6.1f}%{100 * m['served real']:7.1f}%")
        c = t[t.choice != "nothing is changed"]
        for k, unit, big in (("stock", 1, .1), ("empty", 100, .005)):
            a, b = c[f"{k} moves says"], c[f"{k} moves real"]
            seen = b.abs() > big
            print(f"  How much {'the stock' if k == 'stock' else 'the share of empty shelves'} moves: right direction in {(np.sign(a) == np.sign(b))[seen].sum()} of {seen.sum()} that really move, and {unit * (a - b).abs().median():.2f}{' weeks' if k == 'stock' else ' points'} off (middle one), where it really moves {unit * b.abs().median():.2f}")


if __name__ == "__main__":
    main()
