"""Does the Tracker notice what changes, soon enough and only once? And does it keep quiet when nothing does?

    python test_tracker.py --seeds 12 13 14 15

Each company goes on for half a year with nothing changed, and once more with five things that change at different moments: one
item sells twice as much, another one half as much, a family sells 30% more, trucks to one store become late, and the forecast
of one family is put right. The brains look every week, with only what was known in that week, and compare with the week before.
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
from connecting import Data, connect                                                    # noqa: E402
from explaining import labels_of, measures, who_and_when                                # noqa: E402
from planning import learn                                                              # noqa: E402
from reading import read                                                                # noqa: E402
from replaying import as_it_was, past_of                                                # noqa: E402
from systems import FAMILIES, SYSTEMS, Company                                          # noqa: E402
from tracking import Run, findings_since, moved                                         # noqa: E402

warnings.filterwarnings("ignore")
WEEKS = 26                                              # how long the brains look every week


def findings_of(learned, past, labels, item, before):
    """What the brains would find with what was known at that moment, and what they said the week before."""
    rows, when = [], past.dates
    told = [(r["label"], r["who"], r["first"], r["value"] - 1) for r in before.findings.to_dict("records") if r["what"] == "sold"] if before else ()
    numbers = measures(learned, past)
    for k in ("forecast", "sent", "late"):
        rows += [dict(what=k, label=d.label, who=str(d.who), first=when[d.first], last=when[d.last], value=d.value, usual=d.rest, open=d.open) for d in who_and_when(k, *numbers[k], labels, item)]
    rows += [dict(what="sold", label=m.label, who=str(m.who), first=m.first, last=when[-1], value=1 + m.size, usual=1., open=m.open) for m in moved(pd.DataFrame(past.wanted.T, when), labels, told=told)]
    return Run(when[-1], pd.DataFrame(rows, columns=["what", "label", "who", "first", "last", "value", "usual", "open"]), pd.DataFrame(), [], {})


def changes_for(company, seed):
    """Five things that change, for things that nothing else happens to."""
    rng = np.random.default_rng([seed, 77])
    stopped = company.stop[0]
    fine = [f for f in range(4) if f not in (company.high, company.low, stopped)] or [f for f in range(4) if f not in (company.high, stopped)]
    items = [int(i) for i in rng.permutation(len(company.case)) if company.family[i] not in (stopped, fine[0]) and company.abc[i] < 2]
    out = [(-20, "sales", items[0], 2.), (-16, "sales", items[1], .5), (-8, "sales", str(FAMILIES[fine[0]]), 1.3), (-18, "forecast", str(FAMILIES[company.high]), float(1 / company.wrong[company.high]))]
    if company.late.any():
        out.append((-12, "late", int(rng.choice(np.flatnonzero(company.late == 0))), 1))
    return tuple(out)


def one(job):
    name, seed = job
    quiet = Company(name, seed)
    out = {}
    for key, changes in (("quiet", ()), ("changes", changes_for(quiet, seed))):
        company = Company(name, seed, changes=changes)
        tables, today = read({k: t.astype(str).replace({"nan": None, "NaT": None}) for k, t in company.files().items()})
        data, learned = Data(tables, today), learn(tables)
        past = past_of(data, connect(data), learned)
        labels, item = labels_of(data, learned), past.things.iloc[:, 0].to_numpy()
        before, told, count = None, [], len(past.dates)
        for back in range(WEEKS, -1, -1):
            run = findings_of(learned, as_it_was(past, back) if back else past, labels, item, before)
            if before is not None:
                told += [dict(week=-back, what=r["what"], label=r["label"], who=r["who"], state=r["state"], first=int(past.dates.searchsorted(r["first"])) - count, value=float(r["value"])) for r in findings_since(run, before) if r["state"] in ("new", "over")]
            before = run
        out[key] = dict(told=told, changes=changes)
    out["stop"] = [str(FAMILIES[quiet.stop[0]]), int(quiet.stop[1]), int(quiet.stop[2])]
    return job, out


def judge(results):
    """Which news is about something that really changed, and how many weeks it took. Only what a person would get to read counts."""
    rows, false, again, twice, weeks = [], [], [], [], 0
    for (name, seed), o in results:
        (family, begin, end), company = o["stop"], Company(name, seed)
        members = {f"{1000 + 7 * i}": str(FAMILIES[f]) for i, f in enumerate(company.family)}
        shortage = lambda t: t["what"] == "sent" or family in (t["who"], members.get(t["who"])) and t["week"] > begin and t["week"] < end + 14
        for key in ("quiet", "changes"):
            weeks += WEEKS
            news = [t for t in o[key]["told"] if t["state"] == "new" or t["what"] in ("late", "sent")]             # that a forecast is right again is told with the advice
            seen, sells = set(), {}
            for week, what, who, value in o[key]["changes"]:
                label = f"{1000 + 7 * who}" if isinstance(who, int) and what == "sales" else f"S{who + 1:02d}" if what == "late" else who
                kind = {"sales": "sold", "late": "late", "forecast": "forecast"}[what]
                hits = [t for t in o[key]["told"] if t["what"] == kind and t["who"] == label and t["week"] >= week and t["state"] == ("over" if what == "forecast" else "new")]
                rows.append(dict(system=name, seed=seed, change={"sales": "one item sells twice as much" if value == 2 else "one item sells half as much" if value == .5 else "a family sells 30% more", "late": "trucks to a store become late", "forecast": "a forecast is put right"}[what],
                                 after=hits[0]["week"] - week if hits else None, since=hits[0]["first"] - week if hits and what != "forecast" else None))
                again += [t for t in hits[1:] if what != "forecast"]
                seen |= {id(t) for t in hits}
                if what == "sales":
                    sells[label] = week
            for t in news:
                if id(t) in seen or shortage(t):
                    continue
                because = next((w for w, week in sells.items() if w in (t["who"], members.get(t["who"])) and t["week"] >= week), None)
                (twice if because else false).append(dict(system=name, seed=seed, run=key) | t)
    return pd.DataFrame(rows), pd.DataFrame(false), pd.DataFrame(twice), again, weeks


def show(results):
    rows, false, twice, again, weeks = judge(results)
    print(f"{len(results)} companies, looked at every week for {WEEKS} weeks, once with nothing changed and once with changes\n")
    print(f"{'':34s}{'noticed':>9s}{'weeks until then':>19s}\n{'':34s}{'':9s}{'middle':>10s}{'longest':>9s}")
    for change, g in rows.groupby("change", sort=False):
        print(f"{change:34s}{g.after.notna().sum():5d}/{len(g):<3d}{g.after.median():10.0f}{g.after.max():9.0f}")
    print(f"\nThe same news a second time: {len(again)}")
    print(f"The same change told at another place too: {len(twice)}, of which {(twice.what == 'forecast').sum() if len(twice) else 0} say that the forecast did not see it coming")
    print(f"News about something that did not change: {len(false)} times in {weeks} weekly looks" + (f", so one in {weeks / len(false):.0f} weeks" if len(false) else ""))
    if len(false):
        print(false.groupby(["run", "what", "state"]).size().to_string())


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[12, 13, 14, 15])
    parser.add_argument("--systems", nargs="+", default=[s for s in SYSTEMS if s != "months"])
    parser.add_argument("--processes", type=int, default=4)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    with ProcessPoolExecutor(args.processes) as pool:
        results = list(pool.map(one, [(n, s) for s in args.seeds for n in args.systems]))
    if args.save:
        args.save.write_text(json.dumps([[*job, out] for job, out in results], default=str))
    show(results)


if __name__ == "__main__":
    main()
