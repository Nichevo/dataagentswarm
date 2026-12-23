"""Is the advice any good, and does the Reviewer turn down what is not?

    python test_advice.py --seeds 12 13 14 15

Each company gets advice from its files alone. Then the same company really follows it, with the same customers, and what
happens is put next to what the brains promised. On top of that, bad advice is mixed in that sounds just like the rest: correct
a forecast that is right, correct one twice as far as needed, plan a store with more weeks than its trucks need, or send
trucks half as often. The Reviewer is not told which is which.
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
from advising import Advice, recommend, review, same_service, settings_of               # noqa: E402
from connecting import Data, connect                                                    # noqa: E402
from explaining import labels_of, measures, who_and_when                                # noqa: E402
from planning import learn                                                              # noqa: E402
from reading import read                                                                # noqa: E402
from replaying import Played, past_of, replay                                           # noqa: E402
from systems import FAMILIES, SYSTEMS, Company                                          # noqa: E402

warnings.filterwarnings("ignore")
GOAL = .98


def bad_advice(company, family, place, rng):
    """Advice that would do harm, in the same words as the good kind."""
    count, out = len(family), []
    right = [f for f in range(4) if f not in (company.high, company.low)]
    for f, factor in ((right[0], .8), (right[1], 1.25), (company.high, None), (company.low, None)):
        factor = factor or company.wrong[f] ** -2                                                   # twice as far as it should be
        mine = family == f
        out.append(Advice("forecast", f"bad {FAMILIES[f]}", f"{FAMILIES[f]} times {factor:.2f}", "", "", np.flatnonzero(mine), lambda on, so_far, mine=mine, factor=factor: np.where(mine, factor, 1.)))
    far = np.isin(place, [f"S{k + 1:02d}" for k in rng.permutation(len(company.region))[:3]])
    out.append(Advice("often", "bad trucks", "half as many trucks to 3 stores", "", "", np.flatnonzero(far), lambda on, so_far: np.where(far, 2., 1.)))
    if company.late.any():
        store = rng.choice(np.flatnonzero(company.late == 0))
        mine = place == f"S{store + 1:02d}"
        out.append(Advice("expect", f"bad S{store + 1:02d}", f"S{store + 1:02d} with 2 weeks more", "", "", np.flatnonzero(mine), lambda on, so_far: 2 * mine))
    return out


def follow(company, name, seed, settings, mine, family, place, **more):
    """The same company, but it really follows the advice."""
    row, own, extra = lambda x: np.asarray(x)[np.argsort(mine)], {}, []
    if "forecast" in settings:
        own["forecast"] = np.array([settings["forecast"][family == f].mean() for f in range(4)])
    if "expect" in settings:                                                                        # the plan counts on more weeks, and the truck takes as long as before
        own["truck"] = row(settings["expect"]).astype(int)
        for k in range(len(company.region)):
            now = int(settings["expect"][place == f"S{k + 1:02d}"].mean())
            extra += [(-999, "late", k, int(company.late[k]) - now)] if now else []
    if "often" in settings:
        own["often"] = row(settings["often"])
    if "line" in settings:
        own["line"] = row(settings["line"] * settings.get("safety", 1.))
    elif "safety" in settings:
        own["safety"] = settings["safety"]
    return Company(name, seed, changes=tuple(extra), **own, **more)


def one(job):
    name, seed = job
    company = Company(name, seed)
    kept = company.system.times[0]
    tables, today = read({k: t.astype(str).replace({"nan": None, "NaT": None}) for k, t in company.files().items()})
    data, learned = Data(tables, today), learn(tables)
    past = past_of(data, connect(data), learned)
    item, place = past.things.iloc[:, 0].to_numpy(), past.things.iloc[:, 1].to_numpy()
    mine = np.array([(int(i) - 1000) // 7 * len(company.region) + int(p[1:]) - 1 for i, p in zip(item, place)])
    family, labels, numbers = company.family[company.item][mine], labels_of(data, learned), measures(learned, past)
    different = {k: who_and_when(k, *numbers[k], labels, item) for k in ("forecast", "sent", "late")}

    def real(settings, rows=slice(None), **more):
        """What happens in the company, over the same weeks as in the replay."""
        weeks = replay(learned, past).stock.shape[1]
        c = follow(company, name, seed, settings, mine, family, place, **more)
        get = lambda k: np.array([w[k] for w in c.past[kept - weeks:kept]]).T[mine]
        return Played(get("stock"), get("sold"), c.wanted[mine][:, kept - weeks:kept], None).summary(rows)

    good = recommend(learned, past, different)
    advice, total = review(learned, past, list(good), labels, GOAL)
    out = dict(advice=[], total={k: float(v) for k, v in total.items()})
    for a in advice:
        s = settings_of([a]) | ({"safety": same_service(learned, past, settings_of([a]), GOAL, short=0)[0]} if a.kind == "line" else {})
        before, after = (real(x, a.rows, without=("short",)) for x in ({}, s))
        out["advice"].append(dict(kind=a.kind, about=a.about, verdict=a.verdict, worth=a.worth, failed=[n for n, fine, _ in a.checks if not fine],
                                  says={k: [float(x[k]) for x in a.gives] for k in before}, real={k: [float(before[k]), float(after[k])] for k in before}))
    # Everything that was not turned down, and the safety stocks turned to what the goal needs
    for key, some in (("good", [a for a in advice if a.verdict == "do it"]), ("all", [a for a in advice if a.verdict != "no"])):
        dial = same_service(learned, past, settings_of(some), GOAL, short=0)[0]
        s = settings_of(some) | dict(safety=dial)
        out[key] = dict(says={k: float(v) for k, v in replay(learned, past, **s, short=0).summary().items()}, real={k: float(v) for k, v in real(s, without=("short",)).items()})
    dial = same_service(learned, past, {}, GOAL, short=0)[0]
    out["nothing"] = dict(says={k: float(v) for k, v in replay(learned, past, safety=dial, short=0).summary().items()}, real={k: float(v) for k, v in real(dict(safety=dial), without=("short",)).items()})
    # Bad advice mixed in
    bad = bad_advice(company, family, place, np.random.default_rng([seed, 5]))
    mixed, _ = review(learned, past, recommend(learned, past, different) + bad, labels, GOAL)
    out["mixed"] = [dict(about=a.about, kind=a.kind, bad=a.about.startswith("bad"), verdict=a.verdict, worth=float(a.worth)) for a in mixed]
    return job, out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[12, 13, 14, 15])
    parser.add_argument("--systems", nargs="+", default=list(SYSTEMS))
    parser.add_argument("--processes", type=int, default=4)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    with ProcessPoolExecutor(args.processes) as pool:
        results = list(pool.map(one, [(n, s) for s in args.seeds for n in args.systems]))
    if args.save:
        args.save.write_text(json.dumps([[*job, out] for job, out in results]))
    show(results)


def show(results):
    rows = pd.DataFrame([dict(system=n, seed=s, **{k: v for k, v in a.items() if k not in ("says", "real")}, **{f"{m} {k} {w}": a[m][k][i] for m in ("says", "real") for k in ("served", "empty", "stock") for i, w in enumerate(("before", "after"))}) for (n, s), o in results for a in o["advice"]])
    pct = lambda x: f"{100 * x:5.1f}%"
    print("What the advice does to its own items and stores, when the warehouse has enough\n")
    print(f"{'':10s}{'verdict':>12s}{'times':>7s} | {'shelves empty':^27s} | {'stock in weeks':^23s}\n{'':29s} | {'before':>8s}{'promised':>10s}{'really':>9s} | {'before':>6s}{'promised':>10s}{'really':>7s}")
    for (kind, verdict), g in rows.groupby(["kind", "verdict"]):
        print(f"{kind:10s}{verdict:>12s}{len(g):7d} | {pct(g['real empty before'].mean()):>8s}{pct(g['says empty after'].mean()):>10s}{pct(g['real empty after'].mean()):>9s} | {g['real stock before'].mean():6.2f}{g['says stock after'].mean():10.2f}{g['real stock after'].mean():7.2f}")
    same = np.sign(rows["says stock after"] - rows["says stock before"]) == np.sign(rows["real stock after"] - rows["real stock before"])
    print(f"\nStock goes the way that was promised in {same.sum()} of {len(rows)}, and ends up {np.abs(rows['says stock after'] / rows['real stock after'] - 1).median():.1%} off (middle one)")
    print(f"\nThe safety stocks turned to serve {GOAL:.0%}\n\n{'':44s}{'promised':^18s}{'really':^18s}\n{'':44s}{'served':>9s}{'weeks':>7s}  {'served':>9s}{'weeks':>7s}")
    for key, words in (("nothing", "Nothing else is changed"), ("good", "All advice that says: do it"), ("all", "And what is left to you")):
        x = lambda who, k: np.mean([o[key][who][k] for _, o in results])
        print(f"{words:44s}{pct(x('says', 'served')):>9s}{x('says', 'stock'):7.2f}  {pct(x('real', 'served')):>9s}{x('real', 'stock'):7.2f}")
    mixed = pd.DataFrame([dict(system=n, seed=s, **a) for (n, s), o in results for a in o["mixed"]])
    print("\nWith bad advice mixed in\n")
    print(mixed.groupby(["bad", "kind", "verdict"]).size().unstack(fill_value=0).to_string())
    wrong = mixed[(mixed.bad & (mixed.verdict != "no"))]
    print("\nBad advice that got through:\n" + (wrong.round(3).to_string(index=False) if len(wrong) else "none"))


if __name__ == "__main__":
    main()
