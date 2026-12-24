"""Are mistakes in the lists found, and how much harm do they do if nobody looks?

    python test_mistakes.py --seeds 12 13 14 15
    python test_mistakes.py --harm --seeds 12 13

The companies of systems.py hand over lists of their items, stores and safety stocks. Mistakes of the kinds that people make are
put in, a few at a time, and the brains get the files without being told. A mistake counts as found if there is a doubt about
that line. Anything they say about a line that is fine is a false alarm.

With --harm, the same files go through everything that the brains do: once as they should be, once with one kind of mistake, and
once with that mistake after the check.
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
from businesses import BUSINESSES                                                       # noqa: E402
from connecting import Data, connect                                                    # noqa: E402
from doubting import doubt                                                              # noqa: E402
from expecting import forecasts, will_happen                                            # noqa: E402
from explaining import labels_of, measures, who_and_when                                # noqa: E402
from planning import learn                                                              # noqa: E402
from reading import read                                                                # noqa: E402
from replaying import past_of                                                           # noqa: E402
from systems import FAMILIES, SYSTEMS, Company                                          # noqa: E402
from test_brains import disguise                                                        # noqa: E402

warnings.filterwarnings("ignore")
KINDS = {"in the list twice": "items", "twice, with another case size": "items", "not in the list": "items", "wrong family": "items", "family misspelled": "items", "code typed wrong": "items", "case size ten times too large": "items",
         "case size with its digits swapped": "items", "words in a number column": "items", "supplier in the wrong country": "items", "family left blank": "items", "cells moved one column": "items", "trip in weeks instead of days": "places",
         "trip ten times too long": "places", "safety stock ten times too large": "settings", "safety stock left blank": "settings"}


def company_files(name, seed):
    """The files of a company, with lists that say more than the ones of systems.py."""
    company = Company(name, seed)
    files, rng = company.files(hide=False), np.random.default_rng([seed, 41])
    items, places = files["items"], files["places"]
    suppliers = np.array([f"V{k:02d}" for k in range(1, 9)])
    lands = dict(zip(suppliers, rng.permutation(["Peru", "Italy", "Italy", "Kenya", "Kenya", "Chile", "Peru", "Italy"])))
    items["case"] = company.case
    items["pallet"] = company.pallet
    items["supplier"] = suppliers[(company.family * 2 + rng.integers(0, 2, len(items))) % 8]
    items["country"] = items["supplier"].map(lands)
    places["days"] = 7 * company.lead if not company.system.months else 7
    if "settings" not in files:
        size = pd.DataFrame(dict(i=company.item, s=company.store, v=np.mean([w["sold"] for w in company.past[:company.system.times[0]]], axis=0)))
        files["settings"] = pd.DataFrame({"item": np.array(items["item"])[company.item], "place": np.array(places["place"])[company.store], "safety": np.ceil(size.v * rng.uniform(1, 2.5, len(size)))})
    return company, files


def spoil(files, kind, rng, used):
    """Puts one mistake of this kind in. Returns the file, the name of the line and the column, with what it should have been. `used` are lines that already have one."""
    name = KINDS[kind]
    t = files[name].astype(object).reset_index(drop=True)
    key = list(t.columns[:2]) if name == "settings" else [t.columns[0]]
    word = lambda k: ", ".join(str(t.at[k, c]) for c in key)
    free = [k for k in rng.permutation(len(t)) if (name, word(k)) not in used]
    k = next((k for k in free if not kind.startswith("case size with") or len(str(int(t.at[k, "case"]))) == 2 and str(int(t.at[k, "case"]))[::-1].lstrip("0") != str(int(t.at[k, "case"])) and str(int(t.at[k, "case"]))[1] != "0"), None)
    if k is None:
        return None
    who, column, was = word(k), None, None
    used.add((name, who))

    def put(c, new):
        nonlocal column, was
        column, was = c, t.at[k, c]
        t.at[k, c] = new
    if kind == "in the list twice":
        t, column = pd.concat([t, t.iloc[[k]]], ignore_index=True), key[0]
    elif kind.startswith("twice"):
        t, column = pd.concat([t, t.iloc[[k]].assign(case=lambda x: x["case"] * 2)], ignore_index=True), key[0]
    elif kind == "not in the list":
        t, column = t.drop(index=k), key[0]
    elif kind == "wrong family":
        put("family", str(rng.choice([f for f in FAMILIES if f != t.at[k, "family"]])))
    elif kind == "family misspelled":
        w = t.at[k, "family"]
        put("family", str(rng.choice([w[:2] + w[3:], w + w[-1], w[:1] + w[2] + w[1] + w[3:]])))
    elif kind == "code typed wrong":
        w = str(t.at[k, "item"])
        new = [w.replace("0", "O", 1).replace("1", "l", 1) if "0" not in w else w.replace("0", "O", 1), "0" + w, w[:2] + w[3] + w[2]]
        put("item", str(rng.choice([x for x in new if x != w and x not in set(t["item"])])))
    elif kind == "case size ten times too large":
        put("case", int(t.at[k, "case"]) * 10)
    elif kind.startswith("case size with"):
        put("case", int(str(int(t.at[k, "case"]))[::-1]))
    elif kind.startswith("words"):
        put("case", f"{int(t.at[k, 'case'])} {rng.choice(['pcs', '(new)', '?'])}")
    elif kind.startswith("supplier"):
        put("country", str(rng.choice([c for c in ("Peru", "Italy", "Kenya", "Chile") if c != t.at[k, "country"]])))
    elif kind == "family left blank":
        put("family", None)
    elif kind.startswith("cells"):
        column, was = "family", t.at[k, "family"]
        values = [t.at[k, c] for c in t.columns[1:]]
        for c, v in zip(t.columns[1:], [None] + values[:-1]):
            t.at[k, c] = v
    elif kind.startswith("trip in weeks"):
        put("days", int(t.at[k, "days"]) // 7)
    elif kind.startswith("trip ten"):
        put("days", int(t.at[k, "days"]) * 10)
    elif kind.startswith("safety stock ten"):
        put("safety", float(t.at[k, "safety"]) * 10)
    elif kind.startswith("safety stock left"):
        put("safety", None)
    files[name] = t.reset_index(drop=True)
    return dict(kind=kind, file=name, who=who, now=who if column != key[0] or kind != "code typed wrong" else t.at[k, "item"], column=column, was=was)


def text(files):
    """The files as they would be read from disk."""
    return {k: t.astype(object).map(lambda v: None if pd.isna(v) else f"{v:g}" if isinstance(v, float) and abs(v) < 1e5 else f"{v:%Y-%m-%d}" if isinstance(v, pd.Timestamp) else str(v)) for k, t in files.items()}


def same(a, b):
    try:
        return abs(float(a) - float(b)) < 1e-6
    except (TypeError, ValueError):
        return str(a) == str(b)


def catch(job):
    """Four mistakes at a time, of all kinds, in one company."""
    name, seed = job
    company, files = company_files(name, seed)
    rng, out = np.random.default_rng([seed, 42]), []
    _, d = doubt(text(files))
    false = [("clean", r.file, r.about, r.column, str(r.value), str(r.better), r.why, r.kind, float(r.sure)) for r in d.itertuples()]
    kinds = list(rng.permutation(list(KINDS)))
    for at in range(0, len(kinds), 4):
        damaged, used, planted = {k: t.copy() for k, t in files.items()}, set(), []
        for kind in kinds[at:at + 4]:
            if done := spoil(damaged, kind, rng, used):
                planted.append(done)
        _, d = doubt(text(damaged))
        hit = set()
        for p in planted:
            mine = [(i, r) for i, r in enumerate(d.itertuples()) if r.file == p["file"] and str(r.about) in (p["who"], str(p["now"]))]
            hit |= {i for i, _ in mine}
            about = [r for _, r in mine if r.column == p["column"]] or [r for _, r in mine]
            if p["column"] in ("item", "place") and p["kind"] != "code typed wrong":
                right = bool(mine)
            else:
                right = any(same(r.better, p["who"] if p["kind"] == "code typed wrong" else p["was"]) for r in about)
            out.append(dict(system=name, seed=seed, kind=p["kind"], found=bool(mine), right=right, was=str(p["was"]), said=str(about[0].better) if about else None, sort=about[0].kind if about else None, sure=float(about[0].sure) if about else None, value=bool(about and about[0].better is not None)))
        false += [("damaged", r.file, r.about, r.column, str(r.value), str(r.better), r.why, r.kind, float(r.sure)) for i, r in enumerate(d.itertuples()) if i not in hit]
    return job, out, false


def clean(job):
    """The lists of businesses that have nothing to do with supply. Nothing is wrong in them."""
    files, _ = BUSINESSES[job[0]](np.random.default_rng(job[1]))
    _, d = doubt(disguise(files, np.random.default_rng([job[1], 1]), "plain")[0])
    return job, [(r.file, r.about, r.column, str(r.value), str(r.better), r.why) for r in d.itertuples()]


def by_row(learned):
    """How many numbers of each row of the plan the brains get exactly right when they write it again, and how many there are."""
    mine, until, week, right, total = learned.plan(), learned.until(), np.arange(len(learned.sheet.dates)), 0, 0
    for name, real, last in (("arrive", learned.arrivals(), until), ("ship", learned.sheet.x[learned.ship], until - learned.weeks), ("left", learned.sheet.x[learned.balance.left], until)):
        use = ((mine[name] > 0) | (real > 0)) & (week < last[:, None])
        right, total = right + (use & (np.abs(mine[name] - real) <= .5)).sum(axis=1), total + use.sum(axis=1)
    return right, total


def everything(files, company):
    """Runs all that the brains do, and says how well it went, for all of it and for each item in each store."""
    kept = company.system.times[0]
    tables, today = read(files)
    data, learned = Data(tables, today), learn(tables)
    out = dict(plan=np.nan, families=0, late=0, miss=np.nan, stock=np.nan)
    if learned is None:
        return out
    out["plan"] = float(np.mean(list(learned.redone().values())))
    found = connect(data)
    past = past_of(data, found, learned)
    if past is None:
        return out
    labels, numbers, item, place = labels_of(data, learned), measures(learned, past), past.things.iloc[:, 0].to_numpy(), past.things.iloc[:, 1].to_numpy()
    leaning = [str(d.who) for d in who_and_when("forecast", *numbers["forecast"], labels, item)]
    out["families"] = sum(str(FAMILIES[f]) in leaning for f in (company.high, company.low)) / 2
    late = [str(d.who) for d in who_and_when("late", *numbers["late"], labels, item)]
    out["late"] = np.mean([f"S{k + 1:02d}" in late for k in np.flatnonzero(company.late)]) if company.late.any() else np.nan
    guesses, best, *_ = forecasts(data, found, learned, past)
    after = will_happen(learned, past, guesses[best])
    known = [i.isdigit() and (int(i) - 1000) % 7 == 0 and (int(i) - 1000) // 7 < len(company.case) and p[1:].isdigit() for i, p in zip(item, place)]
    mine = np.array([(int(i) - 1000) // 7 * len(company.region) + int(p[1:]) - 1 for i, p, k in zip(item, place, known) if k])
    n, use = min(8, after.stock.shape[1]), np.flatnonzero(known)
    real, wanted = (np.array([w["stock"] for w in company.past[kept:kept + n]]).T[mine], company.wanted[mine][:, kept:kept + n])
    out["miss"] = float(np.abs(guesses[best][use][:, :n].sum(axis=1) - wanted.sum(axis=1)).sum() / wanted.sum())
    out["stock"] = float(np.abs(after.stock[use][:, n - 1] - real[:, -1]).sum() / real[:, -1].sum())
    right, total = by_row(learned)
    rows = learned.rules["sells"][0][use]
    out["rows"] = pd.DataFrame(dict(item=item[use], place=place[use], guess=guesses[best][use][:, :n].sum(axis=1), wanted=wanted.sum(axis=1), expected=after.stock[use][:, n - 1], stock=real[:, -1], right=right[rows], total=total[rows])).round(2).to_dict("list")
    return out


def marks_for(out, mine):
    """How well it went for some of the rows. `mine` are pairs of an item and a store, where None stands for all of them."""
    if "rows" not in out:
        return dict(plan=np.nan, miss=np.nan, stock=np.nan)
    r = pd.DataFrame(out["rows"])
    r = r[np.any([((r["item"] == i) | (i is None)) & ((r["place"] == p) | (p is None)) for i, p in mine], axis=0)]
    return dict(plan=r.right.sum() / max(r.total.sum(), 1), miss=(r.guess - r.wanted).abs().sum() / r.wanted.sum(), stock=(r.expected - r.stock).abs().sum() / r.stock.sum())


def harm(job):
    """A few mistakes of one kind. What do they do to the items and stores that they are about, if nobody looks and if somebody does?"""
    name, seed = job
    company, files = company_files(name, seed)
    fine, out = everything(text(files), company), []
    for kind in KINDS:
        damaged, used, planted, rng = {k: t.copy() for k, t in files.items()}, set(), [], np.random.default_rng([seed, 43])
        for _ in range(1 if KINDS[kind] == "places" else 3):
            if done := spoil(damaged, kind, rng, used):
                planted.append(done)
        if not planted:
            continue
        mine = [tuple(p["who"].split(", ")) if p["file"] == "settings" else (None, p["who"]) if p["file"] == "places" else (p["who"], None) for p in planted]
        for how, some in (("as it should be", fine), ("nobody looks", everything(text(damaged), company)), ("looked at", everything(doubt(text(damaged))[0], company))):
            out.append(dict(system=name, seed=seed, kind=kind, how=how, families=some["families"], late=some["late"], **{f"all {k}": some[k] for k in ("plan", "miss", "stock")}, **marks_for(some, mine)))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[12, 13, 14, 15])
    parser.add_argument("--systems", nargs="+", default=list(SYSTEMS))
    parser.add_argument("--harm", action="store_true")
    parser.add_argument("--processes", type=int, default=4)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    with ProcessPoolExecutor(args.processes) as pool:
        if args.harm:
            rows = pd.DataFrame([r for out in pool.map(harm, [(n, s) for s in args.seeds for n in args.systems]) for r in out])
            if args.save:
                rows.to_json(args.save, orient="records")
            print("For the items and stores that the mistakes are about\n")
            print(f"{'':36s}{'plan written again, right':^34s}{'sales, off by':^34s}{'stock in 8 weeks, off by':^34s}\n{'':36s}" + f"{'should be':>12s}{'nobody looks':>13s}{'looked at':>9s}" * 3)
            table = rows.groupby(["kind", "how"], sort=False)[["plan", "miss", "stock"]].mean().unstack()
            for kind, r in table.iterrows():
                print(f"{kind:36s}" + "".join(f"{100 * r[(m, 'as it should be')]:11.1f}%{100 * r[(m, 'nobody looks')]:12.1f}%{100 * r[(m, 'looked at')]:8.1f}%" for m in ("plan", "miss", "stock")))
            return
        results = list(pool.map(catch, [(n, s) for s in args.seeds for n in args.systems]))
        others = list(pool.map(clean, [(b, s) for s in args.seeds for b in BUSINESSES]))
    rows = pd.DataFrame([r for _, out, _ in results for r in out])
    print(f"{'':36s}{'put in':>8s}{'found':>8s}{'right value':>13s}")
    for kind in KINDS:
        g = rows[rows.kind == kind]
        print(f"{kind:36s}{len(g):8d}{g.found.sum():8d}{g.right.sum():13d}")
    print(f"{'all together':36s}{len(rows):8d}{rows.found.sum():8d}{rows.right.sum():13d}")
    false = [f for *_, some in results for f in some]
    print(f"\nFalse alarms: {sum(f[0] == 'clean' for f in false)} on the {len(results)} companies with nothing wrong, {sum(f[0] == 'damaged' for f in false)} next to the mistakes that were put in, {sum(len(f) for _, f in others)} on {len(others)} other businesses")
    known = pd.concat([rows[rows.value.fillna(False)][["sort", "sure", "right"]], pd.DataFrame([(f[7], f[8], False) for f in false if f[0] == "clean" and f[5] != "None"], columns=["sort", "sure", "right"])])
    print("\nHow sure they said they were of a value, and how often it was right")
    for (sort, sure), g in known.groupby(["sort", "sure"]):
        print(f"    {sort:10s}{sure:6.2f}{g.right.mean():8.2f}{len(g):6d} times")
    print()
    for f in false[:12] + [(j, *x) for j, some in others for x in some][:12]:
        print("   ", *f, sep=" | ")
    if args.save:
        rows.to_json(args.save, orient="records")


if __name__ == "__main__":
    main()
