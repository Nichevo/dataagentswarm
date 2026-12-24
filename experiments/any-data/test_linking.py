"""Does the Linker find which columns belong together, if one file writes its codes in its own way?

    python test_linking.py --seeds 5 6

Eight made-up businesses, with every file and column name hidden. In each run one thing is made wrong in one file. The Linker is held against what is really true, and against
what the brains did before, which only see that two columns belong together if at least 80% of the codes are the same.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations

import numpy as np
import pandas as pd

from businesses import BUSINESSES
from codes import share, tidy
from joining import check
from linking import SAME, link
from test_brains import disguise, marked

WORDS = "red blue green black white small large round flat long 500 ml 2 kg 12 pack classic fresh light dark extra plain mixed".split()
TROUBLES = ("nothing wrong", "zeros in front", "a word in front", "a name behind", "signs in between", "both, in two files", "two in one", "a translation list", "small numbers", "small numbers, with headings", "rows that match nothing",
            "twice in a list")


def put_right(files):
    """The Linker, and after it the Join checker."""
    files, said, links = link(files)
    files, more = check(files, links)
    return files, said + more


def one(job):
    """One kind of trouble with one of the things in a business: the first one where it is possible."""
    for go in range(9):
        done = attempt(job, go)
        if done or done is None:
            return done


def attempt(job, go):
    """Gives None if there is nothing left to try, and False if this trouble cannot happen to this thing."""
    name, seed, trouble = job
    files, _ = BUSINESSES[name](np.random.default_rng(seed))
    rng = np.random.default_rng([seed, 7])
    shown, key = disguise(files, rng, "plain")
    things = {(f, h): real for f, (n, names, _) in key.items() for h, real in names.items() if files[n][1][real] == "thing"}
    amounts = [(f, h) for f, (n, names, _) in key.items() for h, real in names.items() if files[n][1][real] not in ("thing", "id")]
    spoilt = lambda new: sum(len(new[f]) == len(shown[f]) and not new[f][h].equals(shown[f][h]) for f, h in amounts)       # a number or a date that is not a code should never be touched
    of = {}
    for at, real in things.items():
        of.setdefault(real, []).append(at)
    of = {real: ats for real, ats in of.items() if len(ats) > 1}
    values = lambda at: set(shown[at[0]][at[1]].map(tidy)) - {""}
    is_list = lambda f: "when" not in files[key[f][0]][1].values() and "start" not in files[key[f][0]][1].values()
    many = {real: ats for real, ats in of.items() if len(values(ats[0])) >= 5}
    if go >= len(many):
        return None
    was = {f: rows.copy() for f, rows in shown.items()}
    real = str(rng.permutation(sorted(many))[go])
    file, column = at = many[real][int(rng.integers(len(many[real])))]
    codes, wrong, expects = shown[file][column], [], {}

    if trouble == "zeros in front":
        if not codes.str.isdigit().all():
            return False
        codes = codes.str.zfill(8)
    elif trouble == "a word in front":
        codes = str(rng.choice(["SKU-", "NZ", "ref ", "A/"])) + codes
    elif trouble == "a name behind":
        says = {c: " ".join(rng.choice(WORDS, 3)) for c in codes.unique()}
        codes = codes + str(rng.choice([" ", " - "])) + codes.map(says)
    elif trouble == "both, in two files":
        if len(many[real]) < 3:
            return False
        f, h = next(a for a in many[real] if a != at)
        says = {c: " ".join(rng.choice(WORDS, 3)) for c in shown[f][h].unique()}
        shown[f] = shown[f].assign(**{h: shown[f][h] + " " + shown[f][h].map(says)})
        codes = "SKU-" + codes
    elif trouble == "signs in between":
        codes = codes.str[:-1] + str(rng.choice(["-", ".", " "])) + codes.str[-1:]
    elif trouble == "two in one":
        fits = [(f, a, b) for f in shown for a, b in combinations([h for (g, h) in things if g == f and things[g, h] in of], 2)
                if min(len(values((f, a))), len(values((f, b)))) > 2 and shown[f][[a, b]].drop_duplicates().shape[0] > max(len(values((f, a))), len(values((f, b))))]
        if not fits:
            return False
        f, a, b = fits[int(rng.integers(len(fits)))]
        shown[f] = shown[f].assign(**{a: shown[f][a] + str(rng.choice(["-", "/", "_"])) + shown[f][b]}).drop(columns=b)
        new, said = put_right(shown)
        right = 0
        for k, h in enumerate((a, b)):
            made = f"{a} ({k + 1})"
            right += made in new[f] and (new[f][made].map(tidy) == was[f][h].map(tidy)).mean() > .99
        return job, dict(right=right / 2, before=0., rows=right / 2, false=0, spoilt=spoilt(new), asked=0, noted=any(s.what == "split" for s in said))
    elif trouble == "a translation list":
        if len(many[real]) < 3:
            return False
        theirs = {c: f"X{v}" for c, v in zip(sorted(codes.unique()), rng.choice(np.arange(10000, 99999), codes.nunique(), replace=False))}
        codes = codes.map(theirs)
        rows = pd.DataFrame({"qqq": list(theirs), "zzz": list(theirs.values())})
        shown["wwwwww"] = rows.sample(frac=1, random_state=seed)
    elif trouble.startswith("small numbers"):
        for a in many[real]:                                # 1, 2, 3 and so on in every file, and another column with the same numbers that has nothing to do with it
            small = {c: str(i + 1) for i, c in enumerate(sorted(set().union(*(set(shown[f][h]) for f, h in many[real]))))} if a == many[real][0] else small
            shown[a[0]] = shown[a[0]].assign(**{a[1]: shown[a[0]][a[1]].map(small)})
        other = [f for f, h in things if things[f, h] != real and is_list(f) and shown[f][h].is_unique and len(shown[f]) >= 5]
        if not other:
            return False
        f = other[0]
        n = len(small)
        shown[f] = shown[f].assign(shelf=[str(1 + i % n) for i in rng.permutation(len(shown[f]))])
        wrong = [((f, "shelf"), a) for a in many[real] if a[0] != f]
        if trouble.endswith("headings"):
            for f, h in many[real]:
                shown[f] = shown[f].rename(columns={h: f"{real}_id"})
            many[real] = [(f, f"{real}_id") for f, _ in many[real]]
        codes = None
    elif trouble in ("rows that match nothing", "twice in a list"):
        lists = [a for a in many[real] if is_list(a[0]) and shown[a[0]][a[1]].is_unique]
        others = [a for a in many[real] if a not in lists]
        if not lists or not others:
            return False
        if trouble.startswith("rows"):
            file, column = at = others[int(rng.integers(len(others)))]
            codes = shown[file][column].copy()
            strange = rng.random(len(codes)) < .05
            codes[strange] = rng.choice(["9999901", "9999902"], strange.sum())
            expects = {"unmatched": strange.mean()}
        else:
            file, column = at = lists[0]
            again = shown[file].sample(2, random_state=seed)
            others = [c for c in again if c != column]
            if others:
                again[others[0]] = again[others[0]].to_numpy()[::-1]
            shown[file] = pd.concat([shown[file], again], ignore_index=True)
            codes, expects = None, {"twice": 2}
    if codes is not None:
        shown[file] = shown[file].assign(**{column: codes})

    before = {f: rows for f, rows in shown.items()}
    new, said = put_right(shown)
    codes_of = lambda rows, a: set(rows[a[0]][a[1]].dropna().map(tidy)) - {""}
    linked = lambda rows, a, b: a[1] in rows[a[0]] and b[1] in rows[b[0]] and share(codes_of(rows, a), codes_of(rows, b))[0] >= SAME
    if trouble.startswith("small"):
        pairs = list(combinations(many[real], 2))
    else:
        pairs = list(combinations(many[real], 2)) if trouble.startswith("both") else [(at, a) for a in many[real] if a != at]
    asked = {frozenset([(s.file, s.column), s.also]) for s in said if s.what == "ask"}
    rows_right = np.nan
    if trouble in TROUBLES[1:6] + ("a translation list",):
        here, stands_for = pd.Series(was[file][column].to_numpy()), {}          # any way to write a code will do, as long as all files write it the same way
        for f, h in many[real]:
            if f != file and h in new[f]:
                stands_for |= dict(zip(was[f][h], new[f][h].map(tidy)))
        some = here.isin(stands_for).to_numpy()
        rows_right = (new[file][column].map(tidy).to_numpy()[some] == here[some].map(stands_for).to_numpy()).mean()
    noted = None
    if "unmatched" in expects:
        noted = any(s.what == "unmatched" and (s.file, s.column) == at and abs(float(s.text.split("%")[0]) / 100 - expects["unmatched"]) < .002 for s in said)
    if "twice" in expects:
        noted = any(s.what == "twice" and (s.file, s.column) == at for s in said) and new[file][column].is_unique
    # columns that were put together and are something else. Two names for the same thing count as the same if the business uses the same codes for both
    all_things = [(f, h) for f, h in things if h in new[f]]
    false = sum(things[a] != things[b] and linked(new, a, b) and not linked(was, a, b) for a, b in combinations(all_things, 2) if a[0] != b[0])
    false += sum(linked(new, a, b) for a, b in wrong)
    untouched = all(new[f] is shown[f] for f in shown) and not [s for s in said if s.what != "unmatched"]
    return job, dict(right=np.mean([linked(new, a, b) or frozenset((a, b)) in asked for a, b in pairs]), before=np.mean([linked(before, a, b) and not any(a in w for w in wrong) for a, b in pairs]), rows=rows_right, false=false, spoilt=spoilt(new),
                     asked=len([s for s in said if s.what == "ask"]), noted=noted if noted is not None else untouched if trouble == "nothing wrong" else None)


def all_the_way(job):
    """What do the brains find out from the files as they should be, with other codes in one file, and after the Linker?"""
    name, seed = job
    files, truth = BUSINESSES[name](np.random.default_rng(seed))
    shown, key = disguise(files, np.random.default_rng([seed, 7]), "plain")
    things = [(len(shown[f]), f, h, names[h]) for f, (n, names, _) in key.items() for h in names if files[n][1][names[h]] == "thing" and "when" in files[n][1].values()]
    known = [real for *_, real in things]
    *_, f, h, _ = max(t for t in things if known.count(t[-1]) > 1 or t is max(things))
    wrong = shown | {f: shown[f].assign(**{h: "SKU-" + shown[f][h]})}
    out = {}
    for way, some in ("as it should be", shown), ("one file differs", wrong), ("after the Linker", put_right(wrong)[0]):
        r = marked(files, truth, some, key)
        links = r["connections"]
        out[way] = links["total"] - len(links["missed"]) - len(links["asked"]), links["total"], len(links["false"]), {n: v["miss"] for n, v in r["next"].items()}
    return job, out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[5, 6])
    parser.add_argument("--processes", type=int, default=4)
    parser.add_argument("--show", action="store_true", help="also name the runs that went wrong")
    parser.add_argument("--brains", action="store_true", help="see what it does to everything that comes after")
    args = parser.parse_args()
    if args.brains:
        with ProcessPoolExecutor(args.processes) as pool:
            found = [r for _, r in pool.map(all_the_way, [(b, s) for s in args.seeds for b in BUSINESSES])]
        for way in found[0]:
            right, total, false = (sum(r[way][k] for r in found) for k in range(3))
            miss = np.mean([m for r in found for m in r[way][3].values()])
            print(f"{way:20} connections found {right} of {total}, false {false}" + (f". Average miss {miss:.1%}" if way != "one file differs" else ""))       # with other codes, what really happened cannot be looked up
        return
    jobs = [(b, s, t) for t in TROUBLES for b in BUSINESSES for s in args.seeds]
    with ProcessPoolExecutor(args.processes) as pool:
        results = [r for r in pool.map(one, jobs, chunksize=2) if r]
    print(f"{'':32}{'runs':>5}{'linked before':>15}{'with the Linker':>17}{'rows right':>12}{'false links':>13}{'spoilt':>8}{'questions':>11}{'noticed':>9}")
    for t in TROUBLES:
        some = [(job, r) for job, r in results if job[2] == t]
        if not some:
            continue
        mean = lambda k: np.mean([r[k] for _, r in some])
        noted = [r["noted"] for _, r in some if r["noted"] is not None]
        rows = mean("rows")
        print(f"{t:32}{len(some):5}{mean('before'):14.0%} {mean('right'):16.0%} {'' if np.isnan(rows) else f'{rows:.1%}':>11}{sum(r['false'] for _, r in some):13}{sum(r['spoilt'] for _, r in some):8}{sum(r['asked'] for _, r in some):11}{f'{sum(noted)}/{len(noted)}' if noted else '':>9}")
        for job, r in some if args.show else []:
            if r["right"] < 1 or r["false"] or r["spoilt"] or r["noted"] is False:
                print("      ", job, {k: v for k, v in r.items()})


if __name__ == "__main__":
    main()
