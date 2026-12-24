"""Does the guard stop a bad file, and let the good ones through?

    python test_guard.py --seeds 12 13 14 15
    python test_guard.py --second --seeds 12 13
    python test_guard.py --harm --seeds 12 13

Two kinds of data are handed over week after week: the files of the made-up companies with a planning system, and those of the
businesses that have nothing to do with supply. A normal week is not perfect either. Some numbers of the last weeks are put
right afterwards, a new item comes in, and somebody changes a line in a list. Those weeks have to go through.

Then one file at a time is damaged, in ways that happen: half of the stores did not send their numbers, the file of last week is
sent again, the decimal point is gone. Those have to be stopped, or put right.

With --second, it is about the second gate: a method that goes wrong for one group, while the files are fine.

With --harm, the damaged files go through everything that the brains do: once as if nobody had looked, and once after the guard.
"""
import argparse
import sys
import warnings
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "any-data"))
from businesses import BUSINESSES, TODAY                                                # noqa: E402
import guarding                                                                         # noqa: E402
from guarding import Gate, Log, fingerprint                                             # noqa: E402
from reading import read                                                                # noqa: E402
from systems import FAMILIES, SYSTEMS, Company                                                    # noqa: E402
from test_brains import visible                                                         # noqa: E402
from test_mistakes import company_files, everything, text                               # noqa: E402

warnings.filterwarnings("ignore")
WEEKS = 8                                               # good weeks in a row, for each company and business


def remember(read, most=40):
    """The same files are read again and again here, so what was read is kept for a while."""
    kept = {}

    def quick(files, clock=None):
        key = tuple((name, fingerprint(raw)) for name, raw in files.items())
        if key not in kept:
            if len(kept) >= most:
                kept.pop(next(iter(kept)))
            kept[key] = read(files, clock)
        return kept[key]
    return quick


guarding.read = remember(read)


def of_company(name, seed, weeks=WEEKS):
    """The files of one company, as they were in each of the last weeks."""
    lists = {k: v for k, v in company_files(name, seed)[1].items() if k in ("items", "places", "settings")}
    return [text(Company(name, seed, now=-back).files(hide=False) | lists) for back in range(weeks, -1, -1)]


def of_business(name, seed):
    files, _ = BUSINESSES[name](np.random.default_rng(seed))
    out = []
    for back in range(WEEKS, -1, -1):
        today = TODAY - pd.Timedelta(weeks=back)
        shown = {n.replace(" ", "_"): visible(rows, kinds, today).drop(columns=[c for c, k in kinds.items() if k == "ignore"], errors="ignore").reset_index(drop=True) for n, (rows, kinds) in files.items()}
        out.append(text({n: t for n, t in shown.items() if len(t)}))
    return out


def numbers_in(raw):
    """The columns of a file that hold numbers, other than codes."""
    out = []
    for c in raw:
        x = pd.to_numeric(raw[c], errors="coerce")
        if x.notna().mean() > .5 and x.nunique() > 5 and not (x.is_monotonic_increasing and x.is_unique):
            out.append(c)
    return out


def describe(files):
    """What each file is, going by how it is read: its dates, its things and its numbers. Only for making the damage."""
    return {t.name: t for t in guarding.read(files)[0]}


def a_normal_week(files, tables, rng):
    """Small things that happen all the time: some numbers of the last weeks are put right, and one line of a list is changed."""
    files = {k: v.copy() for k, v in files.items()}
    for name, t in tables.items():
        when = next(iter(t.columns("when")), None)
        raw = files[name]
        if when is None and len(raw) > 5 and (some := numbers_in(raw)):
            raw.loc[rng.integers(len(raw)), rng.choice(some)] = raw[some[0]].dropna().iloc[0]
        elif when in raw and len(raw) == len(t.rows) and (some := [c for c in t.columns("amount") if c in raw]):
            late = np.flatnonzero((t.rows[when] > t.rows[when].max() - pd.Timedelta(days=28)).to_numpy())
            for k in rng.choice(late, max(len(late) // 100, 1)):
                x = pd.to_numeric(raw.at[k, some[0]], errors="coerce")
                if np.isfinite(x):
                    raw.at[k, some[0]] = f"{max(round(x * rng.uniform(.7, 1.3)), 0):g}"
    return files


# Things that go wrong with files. Each takes the raw file, the file of the week before, how it is read, and a source of luck. It returns nothing if it cannot happen to this file.

def newest(t):
    when = t.columns("when")[0]
    last = t.rows[when].max()
    return (t.rows[when] > last - pd.Timedelta(days=7)).to_numpy()


def stores_missing(raw, old, t, rng):
    side = next((c for c in t.columns("thing") if c in raw and 4 <= t.rows[c].nunique() <= 60), None)
    if side is None:
        return None
    names = t.rows[side].dropna().unique()
    gone = rng.choice(names, max(len(names) // 3, 2), replace=False)
    return raw[~(newest(t) & t.rows[side].isin(gone).to_numpy())].reset_index(drop=True)


def last_week_again(raw, old, t, rng):
    return old


def twice(raw, old, t, rng):
    return pd.concat([raw, raw[newest(t)]], ignore_index=True)


def ten_times(raw, old, t, rng):
    n = next((c for c in t.columns("amount") if c in raw), None)
    if n is None:
        return None
    out = raw.copy()
    out.loc[newest(t), n] = [None if v is None else f"{10 * float(v):g}" for v in raw.loc[newest(t), n]]
    return out


def ten_times_one_place(raw, old, t, rng):
    n, side = next((c for c in t.columns("amount") if c in raw), None), next((c for c in t.columns("thing") if c in raw and 3 <= t.rows[c].nunique() <= 60 and len(t.rows) / t.rows[c].nunique() / max(t.rows[t.columns("when")[0]].nunique(), 1) >= 5), None)
    if n is None or side is None:
        return None
    mine = newest(t) & (t.rows[side] == rng.choice(t.rows[side].dropna().unique())).to_numpy()
    out = raw.copy()
    out.loc[mine, n] = [None if v is None else f"{10 * float(v):g}" for v in raw.loc[mine, n]]
    return out


def another_heading(raw, old, t, rng):
    some = [c for c in t.columns("amount", "level", "thing") if c in raw and c not in t.columns("when")]
    return raw.rename(columns={rng.choice(some): "Column1"}) if some else None


def headings_swapped(raw, old, t, rng):
    some = [c for c in t.columns("amount", "level") if c in raw]
    return raw.rename(columns={some[0]: some[1], some[1]: some[0]}) if len(some) >= 2 else None


def past_rewritten(raw, old, t, rng):
    n, side = next((c for c in t.columns("amount") if c in raw), None), next((c for c in t.columns("thing") if c in raw and 3 <= t.rows[c].nunique() <= 60), None)
    if n is None or side is None:
        return None
    names = t.rows[side].dropna().unique()
    mine = ~newest(t) & t.rows[side].isin(rng.choice(names, max(len(names) // 4, 1), replace=False)).to_numpy()
    out = raw.copy()
    out.loc[mine, n] = [None if v is None else f"{round(1.4 * float(v)):g}" for v in raw.loc[mine, n]]
    return out


def cut_off(raw, old, t, rng):
    return raw.iloc[:int(.6 * len(raw))]


def copy_of_last_week(raw, old, t, rng):
    when, things = t.columns("when")[0], t.columns("thing")
    if t.shape == "events" or not t.step or when not in raw or not things or not set(things) <= set(raw):
        return None
    n = [c for c in t.columns("amount", "level") if c in raw]
    if not n:
        return None
    new, back = newest(t), t.rows[[when, *things]].assign(**{when: t.rows[when] - pd.Timedelta(days=max(t.step, 7) if t.step < 25 else 31)})
    if t.step >= 25:
        return None
    index = pd.MultiIndex.from_frame(t.rows[[when, *things]])
    where = pd.Series(np.arange(len(raw)), index)[~index.duplicated()].reindex(pd.MultiIndex.from_frame(back[new])).to_numpy()
    out = raw.copy()
    for c in n:
        out.loc[np.flatnonzero(new)[~np.isnan(where)], c] = raw[c].to_numpy()[where[~np.isnan(where)].astype(int)]
    return out


def column_sorted(raw, old, t, rng):
    some = [c for c in numbers_in(raw) or list(raw.columns[1:]) if raw[c].nunique() > 2]
    if not some or len(raw) < 8:
        return None
    c = rng.choice(some)
    return raw.assign(**{c: sorted(raw[c], key=lambda v: (v is None, str(v)))})


def lines_missing(raw, old, t, rng):
    return raw.iloc[np.sort(rng.permutation(len(raw))[:int(.7 * len(raw))])].reset_index(drop=True) if len(raw) >= 8 else None


DAMAGE = {"some of the places are missing in the newest week": ("dates", stores_missing), "the file of last week again": ("dates", last_week_again), "the newest week is in there twice": ("dates", twice),
          "ten times as much in the newest week": ("dates", ten_times), "ten times as much for one place": ("dates", ten_times_one_place), "a column has another heading": ("dates", another_heading),
          "two headings changed places": ("dates", headings_swapped), "the past was rewritten": ("dates", past_rewritten), "the file is cut off": ("dates", cut_off), "the newest week is a copy of the one before": ("dates", copy_of_last_week),
          "a file is missing": ("any", None), "one column of a list was sorted": ("list", column_sorted), "lines of a list are missing": ("list", lines_missing)}


def one(job):
    where, name, seed = job
    weeks = (of_company if where == "company" else of_business)(name, seed)
    rng, out = np.random.default_rng([seed, 45]), dict(good=[], bad=[])
    good = weeks[0]
    for files in weeks[1:]:
        now = a_normal_week(files, describe(files), rng)
        gate = Gate(now, good)
        out["good"].append([f"{c.does}: {c.file}: {c.why}" for c in gate.checks])
        good = now
    old, new = weeks[-2], weeks[-1]
    tables = describe(new)
    for kind, (what, damage) in DAMAGE.items():
        fits = [n for n, t in tables.items() if n in old and (what == "any" or bool(t.columns("when")) == (what == "dates")) and not (what == "dates" and t.columns("ahead"))]
        for file in rng.permutation(fits):
            files = dict(new)
            if damage is None:
                del files[file]
            else:
                bad = damage(new[file], old[file], tables[file], rng)
                if bad is None or fingerprint(bad) == fingerprint(new[file]):
                    continue
                files[file] = bad
            gate = Gate(files, old)
            mine = [c for c in gate.checks if c.file == file]
            does = "held" if any(c.does == "held" for c in mine) else "put right" if mine and file in gate.use and fingerprint(gate.use[file][list(new[file])] if set(gate.use[file]) == set(new[file]) else gate.use[file]) == fingerprint(new[file]) else "put right, but not well" if mine else "let through"
            out["bad"].append(dict(where=where, name=name, seed=seed, kind=kind, file=str(file), does=does, why="; ".join(c.why for c in mine), others=[f"{c.file}: {c.why}" for c in gate.checks if c.file != file]))
            break
    return job, out


def harm(job):
    """What one bad file does to everything that comes after it, with and without the guard."""
    name, seed, kind = job
    old, new = of_company(name, seed, 1)
    now, week_ago = Company(name, seed), Company(name, seed, now=-1)
    if kind == "nothing is wrong":
        return job, dict(unseen=everything(new, now), guarded=everything(old, week_ago))
    what, damage = DAMAGE[kind]
    file, tables, files, rng = "past" if what == "dates" else "items", describe(new), dict(new), np.random.default_rng([seed, 46])
    bad = damage(new[file], old[file], tables[file], rng) if damage else None
    if damage and bad is None:
        return job, None
    files[file] = bad
    files = {k: v for k, v in files.items() if v is not None}
    gate, out = Gate(files, old), {}
    for key, some, company in (("unseen", files, now), ("guarded", gate.use, now if gate.fresh else week_ago)):
        try:
            out[key] = everything(some, company)
        except Exception:                                       # a file in this state stops everything
            out[key] = dict(plan=np.nan, families=0, miss=np.nan, stock=np.nan)
    return job, out


def weeks_of_findings(job):
    """The second gate. How far does what is expected move from week to week, in a company where things change?"""
    from findings import Findings
    name, seed = job
    changes, before, out = ((-6, "sales", 11, 2.), (-4, "forecast", str(FAMILIES[Company(name, seed).high]), float(1 / Company(name, seed).wrong[Company(name, seed).high]))), None, []
    for back in range(6, -1, -1):
        f = Findings(text(Company(name, seed, now=-back, changes=changes).files(hide=False)), full=False, before=before)
        if before is not None:
            kept, tried = f.guesses[f.best].copy(), []
            for label in ("family", "region"):                                              # a method that goes wrong: one group gets half as much again, or a third less
                group = next(g for n, g in f.labels.items() if label in n)
                for factor in (1.5, .65):
                    mine = group == np.unique(group)[(back + len(tried)) % len(np.unique(group))]
                    f.guesses[f.best] = np.where(mine[:, None], factor * kept, kept)
                    tried.append(dict(who=str(group[mine][0]), factor=factor, stopped=any(set(rows) >= set(np.flatnonzero(mine)) for *_, rows in f.wait(before)), news=bool(f.news(before)[mine].mean() > .5)))
            f.guesses[f.best] = kept
            out.append(dict(waited=[(str(w), round(float(c), 2)) for _, w, c, _ in f.waiting], stopped=tried))
        before = f.run()
    return job, out


def the_log(folder, lines=60, tries=300):
    """Lines of the record are changed, taken out, put in or moved. Is that noticed, and at the right line?"""
    import copy
    file = Path(folder) / "guard test log.csv"
    file.unlink(missing_ok=True)
    log, rng = Log(file), np.random.default_rng(1)
    for k in range(lines):
        log.add(str(rng.choice(["Forecaster", "Reviewer", "a person"])), "changed", f"item {k}", k, k + 1, "because", when=f"2026-01-{1 + k % 28:02d}")
    whole, right = Log(file), 0
    assert whole.broken() is None
    for _ in range(tries):
        log, k = copy.deepcopy(whole), int(rng.integers(1, lines - 1))
        how = rng.integers(4)
        if how == 0:
            log.lines[k][str(rng.choice(Log.COLUMNS[:-1]))] += "1"
        elif how == 1:
            del log.lines[k]
        elif how == 2:
            log.lines.insert(k, dict(log.lines[k - 1]))
        else:
            log.lines[k], log.lines[k + 1] = log.lines[k + 1], log.lines[k]
        right += log.broken() == k
    file.unlink()
    return right, tries


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[12, 13, 14, 15])
    parser.add_argument("--companies", nargs="+", default=[s for s in SYSTEMS if s != "months"])
    parser.add_argument("--businesses", nargs="+", default=list(BUSINESSES))
    parser.add_argument("--processes", type=int, default=4)
    parser.add_argument("--harm", action="store_true")
    parser.add_argument("--second", action="store_true", help="the second gate: what is worked out")
    parser.add_argument("--kinds", nargs="+", default=["nothing is wrong", *DAMAGE])
    args = parser.parse_args()
    if args.second:
        with ProcessPoolExecutor(args.processes) as pool:
            results = list(pool.map(weeks_of_findings, [(n, s) for s in args.seeds for n in args.companies]))
        weeks = [w for _, out in results for w in out]
        print(f"{len(weeks)} normal weeks: something had to wait in {sum(bool(w['waited']) for w in weeks)}", *[(*job, w["waited"]) for job, out in results for w in out if w["waited"]][:20], sep="\n    ")
        tried = pd.DataFrame([t for w in weeks for t in w["stopped"]])
        for news, g in tried.groupby("news"):
            print(f"A method that goes wrong for one group{' about which there is news' if news else ''}: stopped {g.stopped.sum()} of {len(g)} times")
        return
    if args.harm:
        with ProcessPoolExecutor(args.processes) as pool:
            results = [r for r in pool.map(harm, [(n, s, k) for k in args.kinds for s in args.seeds for n in args.companies]) if r[1]]
        print(f"{'':50s}{'no result':^22s}{'plan written again':^22s}{'sales off by':^22s}{'stock off by':^22s}\n{'':50s}" + f"{'unseen':>12s}{'guarded':>10s}" * 4)
        for kind in args.kinds:
            mine = [o for (_, _, k), o in results if k == kind]
            cells = "".join(f"{sum(np.isnan(o[key]['miss']) for o in mine):12d}"[2 * (key == "guarded"):] for key in ("unseen", "guarded"))
            for m in ("plan", "miss", "stock"):
                both = [[o[key][m] for o in mine if not np.isnan(o[key][m])] for key in ("unseen", "guarded")]
                cells += "".join((f"{100 * np.mean(v):11.1f}%" if v else f"{'-':>12s}")[2 * k:] for k, v in enumerate(both))
            print(f"{kind:50s}{cells}")
        return
    jobs = [("company", n, s) for s in args.seeds for n in args.companies] + [("business", n, s) for s in args.seeds for n in args.businesses]
    with ProcessPoolExecutor(args.processes) as pool:
        results = list(pool.map(one, jobs))
    good = [w for _, o in results for w in o["good"]]
    stopped = [(job, x) for job, o in results for w in o["good"] for x in w]
    print(f"{len(good)} normal weeks in {len(jobs)} companies and businesses: {sum(bool(w) for w in good)} were stopped or changed")
    for job, x in stopped[:25]:
        print("   ", *job, "|", x)
    rows = pd.DataFrame([r for _, o in results for r in o["bad"]])
    print(f"\n{'':50s}{'times':>7s}{'held':>7s}{'put right':>11s}{'not well':>10s}{'let through':>13s}")
    count = defaultdict(int)
    for kind in DAMAGE:
        g = rows[rows.kind == kind].does.value_counts() if len(rows) else {}
        line = [g.get(k, 0) for k in ("held", "put right", "put right, but not well", "let through")]
        print(f"{kind:50s}{sum(line):7d}{line[0]:7d}{line[1]:11d}{line[2]:10d}{line[3]:13d}")
        for k, v in enumerate(line):
            count[k] += v
    print(f"{'all together':50s}{sum(count.values()):7d}{count[0]:7d}{count[1]:11d}{count[2]:10d}{count[3]:13d}")
    for r in rows[rows.does.isin(["let through", "put right, but not well"])].head(30).itertuples():
        print("   ", r.where, r.name, r.seed, "|", r.kind, "|", r.file, "|", r.why)
    print("\nThe record: {} of {} changes to it afterwards were noticed, at the right line".format(*the_log(Path(__file__).parent)))


if __name__ == "__main__":
    main()
