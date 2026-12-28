"""One small mistake in good files, as people and programs make them. Does everything else stay as it was?

    python tests/test_small_mistakes.py --seeds 951                 # about a minute
    python tests/test_small_mistakes.py --seeds 951 --only 3 12     # some of them, with what was found
    python tests/test_small_mistakes.py --seeds 951 --anywhere 8    # the most common ones in the files of eight very different businesses, so many for each of them, picked by chance
    python tests/test_small_mistakes.py --seeds 951 --again         # they come a week after good files, so the Guard puts them next to those. It may only wait if a lot is not what it was

The same files are read twice: as they are, and with one cell, line, heading or file that is not right. A case is fine if every number is still there, is taken for the same kind of number, and
has the same history up to one percent, and if today is the same day. What the swarm made of the mistake itself is not looked at, only whether it did harm.
"""
import argparse
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from made_up import ALL, READING, as_known, business, start, work

from swarm.agents import judge                                                              # noqa: E402

DMY = "%d/%m/%Y"
HELD = ("the newest week is not complete", "letters of an old Windows program", "commas for the thousands", "hard spaces for the thousands")                # here the Guard should wait, as a lot is not what it was
ROW = 5000                                              # where one line goes wrong
UPTO = .01                                              # so much may be different, as one line can hold a wrong number


def shops(seed, weeks_ago=0):
    """The files as text, with dates as 05/01/2026."""
    f = as_known(business("shops", seed)[0], weeks_ago)
    out = {}
    for name in ("sales", "stock", "deliveries", "items", "promotions"):
        t = f[name].copy()
        for c in t:
            if c in ("when", "ordered", "promised", "shipped", "arrived"):
                t[c] = pd.to_datetime(t[c]).dt.strftime(DMY)
        out[name] = t.astype(object).where(t.notna(), "").map(lambda v: f"{v:g}" if isinstance(v, float) else str(v))
    return out


def csv(t):
    return t.to_csv(index=False)


def cases(f):
    """Every mistake, as (name, {name of a file: its text or bytes}). Files that are not in there stay as they were."""
    s, st, d, it = (f[n] for n in ("sales", "stock", "deliveries", "items"))

    def cell(t, column, value, row=ROW):
        new = t.copy()
        new.loc[row % len(t), column] = value(new.loc[row % len(t), column]) if callable(value) else value
        return csv(new)

    def lines(t, at, *new):
        some = csv(t).splitlines()
        return "\n".join(some[:at] + list(new) + some[at:]) + "\n"

    # One cell
    for what in ("TBC", "?", "12 units", "-5", "1O", "", " 46 ", "46,0", "#REF!", "inf", "nan", "1.2.3", "=SUM(D2:D9)", "'46", "46-", "1e400", "99999999999999999999", "4 6"):
        yield f"units is “{what}” on one line", {"sales": cell(s, "units", what)}
    for what in ("abc", "", "-999", "1e9"):
        yield f"stock is “{what}” on one line", {"stock": cell(st, "on_hand", what)}
    for name, what in (("in small letters", str.lower), ("with a space behind it", lambda v: v + " "), ("with a space in it", lambda v: v[0] + " " + v[1:]), ("that nobody knows", "S99"), ("that is empty", ""), ("with a letter O for a 0", "SO1")):
        yield f"a store {name} on one line", {"sales": cell(s, "store", what)}
    for name, what in (("with .0 behind it", lambda v: v + ".0"), ("with a 0 in front", lambda v: "0" + v), ("that nobody knows", "9999"), ("that is empty", ""), ("with a word", "1001 new")):
        yield f"an item {name} on one line", {"sales": cell(s, "item", what)}
    for name, what in (("next year", "22/06/2027"), ("next week", "06/07/2026"), ("a day later than the others", "23/06/2026"), ("empty", ""), ("without the year", "22/06"), ("with a time", "22/06/2026 14:30"), ("two days in one", "22/06/2026 - 28/06/2026")):
        yield f"a date in the sales is {name}", {"sales": cell(s, "when", what, len(s) - 3)}
    for name, what, row in (("a week too far", "29/06/2026", -3), ("in the year before the first one", "04/07/2022", 5), ("in the wrong year", "23/06/2025", -3), ("a day later, in the middle", lambda v: f"{int(v[:2]) + 1:02}{v[2:]}", ROW)):
        yield f"a date in the sales is {name}", {"sales": cell(s, "when", what, row)}
    for name, what in (("next year", "22/06/2027"), ("next week", "06/07/2026"), ("a week too far", "29/06/2026"), ("a day later than the others", "23/06/2026")):
        yield f"a date in the stock is {name}", {"stock": cell(st, "when", what, -3)}
    yield "something was ordered next year", {"deliveries": cell(d, "ordered", "22/06/2027", -40)}
    yield "something arrived next year", {"deliveries": cell(d, "arrived", "22/06/2027", 50)}
    yield "a delivery arrived before it was ordered", {"deliveries": cell(d, "arrived", "01/02/2020", 50)}
    yield "an item has two families in the list", {"items": csv(pd.concat([it, it.iloc[[3]].assign(family="family 9")]))}
    yield "a family is empty in the list", {"items": cell(it, "family", "", 3)}
    yield "a family has another capital in the list", {"items": cell(it, "family", str.title, 3)}

    # One column
    yield "the stores of one file in small letters", {"stock": csv(st.assign(store=st.store.str.lower()))}
    yield "the items of one file with .0", {"stock": csv(st.assign(item=st["item"] + ".0"))}
    yield "the items of one file with zeros in front", {"stock": csv(st.assign(item=st["item"].str.zfill(8)))}
    yield "the items of one file with spaces behind them", {"stock": csv(st.assign(item=st["item"].str.ljust(12)))}
    yield "headings in capitals with spaces", {"sales": csv(s.rename(columns=lambda c: f" {c.upper()} "))}
    yield "a heading on two lines", {"sales": csv(s.rename(columns=dict(units="units\nsold")))}
    yield "a column with the number of the row", {"sales": s.to_csv()}
    yield "a comma at the end of every line", {"sales": csv(s).replace("\n", ",\n")}
    yield "a comma at the end of every line but the first", {"sales": csv(s).replace("\n", ",\n").replace(",\n", "\n", 1)}
    yield "a column without anything", {"sales": csv(s.assign(remark=""))}
    yield "a remark on a few lines", {"sales": csv(s.assign(remark=np.where(np.arange(len(s)) % 997 == 0, "stock count, see Ann", "")))}
    yield "other remarks on a few lines", {"sales": csv(s.assign(remark=np.where(np.arange(len(s)) % 97 == 0, np.char.add("see ", (np.arange(len(s)) // 97 % 9).astype(str)), "")))}
    yield "a column that is always the same", {"sales": csv(s.assign(company="NZ01"))}
    yield "the same column twice", {"sales": csv(pd.concat([s, s[["units"]]], axis=1))}
    yield "a total of the week on every line", {"sales": csv(s.assign(total=s.units.astype(float).groupby(s.when).transform("sum").map("{:g}".format)))}
    yield "the columns in another order", {"sales": csv(s[["units", "item", "when", "store"]])}
    yield "a percent sign behind a discount", {"promotions": csv(f["promotions"].assign(discount=f["promotions"].discount + "%"))}

    # One line
    head = csv(s).splitlines()[0]
    yield "an empty line in the middle", {"sales": lines(s, ROW, "")}
    yield "a line with only commas in the middle", {"sales": lines(s, ROW, ",,,")}
    yield "500 lines with only commas at the end", {"sales": csv(s) + ",,,\n" * 500}
    yield "the headings again in the middle", {"sales": lines(s, ROW, head)}
    yield "one line twice", {"sales": lines(s, ROW, csv(s).splitlines()[ROW])}
    yield "one line of the stock twice", {"stock": lines(st, ROW, csv(st).splitlines()[ROW])}
    yield "one line of the list twice", {"items": lines(it, 3, csv(it).splitlines()[3])}
    yield "one line of the deliveries twice", {"deliveries": lines(d, 30, csv(d).splitlines()[30])}
    yield "a store and item twice in a week, with different numbers", {"sales": lines(s, ROW, csv(s).splitlines()[ROW].rpartition(",")[0] + ",3")}
    yield "a store and item twice in a week, with a different stock", {"stock": lines(st, ROW, csv(st).splitlines()[ROW].rpartition(",")[0] + ",3")}
    yield "the newest week is in there twice", {"sales": csv(pd.concat([s, s[s.when == s.when.iloc[-1]]]))}
    yield "a year is in there twice", {"sales": csv(pd.concat([s, s[s.when.str.endswith("2025")]]))}
    yield "one line with too much", {"sales": lines(s, ROW, csv(s).splitlines()[ROW] + ",extra,more")}
    yield "one line with too little", {"sales": lines(s, ROW, "22/06/2026,S1")}
    yield "the last line is cut off", {"sales": csv(s)[:-9]}
    yield "a total at the bottom", {"sales": csv(s) + f"Total,,,{s.units.astype(float).sum():.0f}\n"}
    yield "a total for each store at the bottom", {"sales": csv(s) + "".join(f"Total,{k},,{v:.0f}\n" for k, v in s.units.astype(float).groupby(s.store).sum().items())}
    yield "a note at the bottom", {"sales": csv(s) + "\nExported by the planning system on 29/06/2026 at 7:15\n"}
    yield "the newest week is not complete", {"sales": csv(s[~((s.when == s.when.iloc[-1]) & (s.store > "S2"))])}
    yield "one week is missing", {"sales": csv(s[s.when != "05/01/2026"])}

    # The whole file
    text = csv(s)
    yield "letters that begin with a mark", {"sales": "\ufeff" + text}
    yield "lines that end as on Windows", {"sales": text.replace("\n", "\r\n").encode()}
    yield "lines that end as on an old Mac", {"sales": text.replace("\n", "\r").encode()}
    yield "tabs between the columns", {"sales": text.replace(",", "\t")}
    yield "sep=, on the first line", {"sales": "sep=,\n" + text}
    yield "sep=; on the first line", {"sales": "sep=;\n" + text.replace(",", ";")}
    yield "quotes around everything", {"sales": s.to_csv(index=False, quoting=1)}
    yield "a loose quote in one cell", {"sales": cell(s.assign(remark="fine"), "remark", "PLACE").replace("PLACE", 'box 12" high')}
    yield "a loose quote at the start of one cell", {"sales": cell(s.assign(remark="fine"), "remark", "PLACE").replace("PLACE", '"high box')}
    yield "two loose quotes, far from each other", {"sales": cell(s.assign(remark="fine"), "remark", "PLACE").replace("PLACE", '"high box').replace("fine", '"low', 1)}
    yield "a comma in a name without quotes", {"items": csv(it).replace("family 1", "family 1, dry", 1)}
    yield "a new line inside a cell", {"sales": cell(s.assign(remark="fine"), "remark", "see\nAnn")}
    yield "a sign that is no letter", {"sales": text[:90000].encode() + b"\x00" + text[90000:].encode()}
    yield "letters of an old Windows program", {"items": csv(it.assign(supplier=it.supplier.str.replace("supplier 1", "Café Zoë"))).encode("cp1252")}
    yield "two bytes for each letter", {"sales": text.encode("utf-16")}
    yield "commas for the thousands", {"stock": csv(st.assign(on_hand=(st.on_hand.astype(float) * 100).map("{:,.0f}".format)))}
    yield "semicolons and decimal commas", {"sales": s.assign(units=s.units.str.replace(".", ",") + ",0").to_csv(index=False, sep=";")}
    yield "no headings above a list", {"items": it.to_csv(index=False, header=False)}
    yield "no headings", {"sales": s.to_csv(index=False, header=False)}
    yield "hard spaces for the thousands", {"stock": csv(st.assign(on_hand=(st.on_hand.astype(float) * 100).map("{:,.0f}".format).str.replace(",", "\u00a0")))}

    # Next to it
    old = s[pd.to_datetime(s.when, format=DMY) < "2026-04-01"]
    yield "a copy of a file", {"sales - Copy": text}
    yield "a copy with (1) in its name", {"sales (1)": text}
    yield "an older version of a file", {"sales old": csv(old)}
    yield "an older version with a date in its name", {"sales 2026-03-30": csv(old)}
    yield "an empty file", {"new": ""}
    yield "a file with only headings", {"new": "when,store,item,units\n"}
    yield "a lock file of Excel", {"~$sales.xlsx": b"\x05Ann" + b"\x00" * 160}
    yield "a file that says .xlsx and is none", {"budget.xlsx": b"not a workbook"}
    yield "a text with notes", {"notes.txt": "Dear all,\nplease use the new codes from Monday.\nAnn"}
    yield "a picture with the wrong name", {"photo": bytes(range(256)) * 20}
    yield "files that belong to the PC", {"desktop.ini": "[ViewState]\nMode=\n", "Thumbs.db": b"\xd0\xcf\x11\xe0" + b"\x00" * 500}


def anywhere(name, seed, weeks_ago=0):
    """The files of any business as text, and common mistakes in them, as cases() has them. Lines, columns and the order of the cases are picked by chance."""
    rng, files = np.random.default_rng(seed), as_known(business(name, seed)[0], weeks_ago)
    dates = {n: [c for c in t if pd.api.types.is_datetime64_any_dtype(t[c])] for n, t in files.items()}
    numbers = {n: [c for c in t if pd.api.types.is_numeric_dtype(t[c]) and t[c].nunique() > 1] for n, t in files.items()}
    text = {n: t.assign(**{c: t[c].dt.strftime(DMY) for c in dates[n]}).astype(object).where(t.notna(), "").astype(str) for n, t in files.items()}
    out = []
    for n, t in text.items():
        def cell(column, value, rows=None):
            new, there = t.copy(), t.index[t[column] != ""]
            new.loc[rng.choice(there if rows is None else there[rows]), column] = value
            return csv(new)
        body, last = csv(t).splitlines(), slice(-max(len(t) // 20, 1), None)
        k = int(rng.integers(1, len(body)))
        for what in ("TBC", "", "9999999999", "12 units") if numbers[n] else []:
            c = str(rng.choice(numbers[n]))
            out.append((f"{n}: {c} is “{what}” on one line", {n: cell(c, what)}))
        for what, day in (("a year too far", "22/06/2027"), ("two weeks too far", "13/07/2026"), ("a year too early", "22/06/2020"), ("impossible", "31/06/2026")) if dates[n] else []:
            c = str(rng.choice(dates[n]))
            out.append((f"{n}: {c} is {what} on one line", {n: cell(c, day, last)}))
        out.append((f"{n}: one line twice", {n: "\n".join([*body[:k], body[k], *body[k:]]) + "\n"}))
        out.append((f"{n}: empty lines at the bottom", {n: csv(t) + "," * (t.shape[1] - 1) + "\n" + ("," * (t.shape[1] - 1) + "\n") * 40}))
        out.append((f"{n}: the last line is cut off", {n: csv(t)[:-len(body[-1]) // 2]}))
        out.append((f"{n}: a remark on a few lines", {n: csv(t.assign(remark=np.where(rng.random(len(t)) < .01, "see Ann", "")))}))
        out.append((f"{n}: a space behind the names on some lines", {n: csv(t.map(lambda v: v + " " if v and rng.random() < .1 else v))}))
        out.append((f"{n}: the lines in another order", {n: csv(t.sample(frac=1, random_state=int(rng.integers(1 << 30))))}))
    return {n: csv(t) for n, t in text.items()}, [out[k] for k in rng.permutation(len(out))]


def lay(files, folder):
    folder.mkdir(parents=True)
    for name, what in files.items():
        file = folder / (name if "." in name else f"{name}.csv")
        file.write_bytes(what if isinstance(what, bytes) else what.encode())


def read(files, before=None):
    """What comes out: the day, the questions, for each number its kind and its history in total, and what the Guard said. `before` are the good files of a week ago."""
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        if before:
            lay(before, folder / "before")
            work(start(folder / "before", folder / "keep", "2026-06-22", "2026-06-22 08:00"), *READING, "guard")
        lay(files, folder / "files")
        run = work(start(folder / "files", folder / "keep"), *READING, "guard", "list_checker", "join_checker", "connector")
        judge.begin(run)
        run.kept.clear()
        found = {}
        for r in run.read("numbers").itertuples():
            y = run.history(run.number(r.number))
            found[r.number.lower().replace(" sold", "").replace("column 4", "units")] = r.kind, r.step, y.shape[1], y.sum(axis=1)
        guarded = run.read("guarded")
        return run.today, list(run.questions().question), found, [f"{r.file}: {r.what}" for r in guarded[(guarded.what != "") & (guarded.then != "put right")].itertuples()]


def same(was, now):
    """What is not as it was, in words."""
    today, _, numbers, _ = was
    out = [f"today is {now[0]:%Y-%m-%d}"] if now[0] != today else []
    for number, (kind, step, many, y) in numbers.items():
        if number not in now[2]:
            out.append(f"{number} is gone")
            continue
        kind_, step_, many_, y_ = now[2][number]
        size = 100 if y_.median() > 50 * y.median() > 0 else 1                  # some cases are in other units
        both = y.index.union(y_.index)
        off = float((y.reindex(both).fillna(0) - y_.reindex(both).fillna(0) / size).abs().sum() / max(y.abs().sum(), 1e-9))
        out += [f"{number} is {kind_}, not {kind}"] if kind_ != kind else []
        out += [f"{number} has a step of {step_:g} days, not {step:g}"] if step_ != step else []
        out += [f"{number} has {many_} things, not {many}"] if abs(many_ - many) > 1 else []
        out += [f"{number} is {off:.1%} off"] if off > max(UPTO, 2 * float(y.abs().max() / max(y.abs().sum(), 1e-9))) else []
    return out


def one(job):
    of, seed, k, again = job
    before = None if not again else {name: csv(t) for name, t in shops(seed, 1).items()} if of == "shops by hand" else anywhere(of, seed, 1)[0]
    if of == "shops by hand":
        f = shops(seed)
        good, bad = {name: csv(t) for name, t in f.items()}, cases(f)
    else:
        good, bad = anywhere(of, seed)
    if k is None:
        return "", read(good, before)
    name, files = list(bad)[k]
    try:
        return name, read(good | files, before and before | {n: what for n, what in files.items() if n not in good})          # a strange file was there last week too
    except Exception as error:
        return name, repr(error)[:300]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[951])
    parser.add_argument("--only", type=int, nargs="+", help="the numbers of some cases, with what was found in them")
    parser.add_argument("--anywhere", type=int, default=0, help="so many mistakes in the files of each made-up business")
    parser.add_argument("--again", action="store_true", help="a week after good files")
    a = parser.parse_args()
    many = {(of, seed): a.anywhere or len(list(cases(shops(seed)))) for of in (ALL if a.anywhere else ["shops by hand"]) for seed in a.seeds}
    jobs = [(of, seed, k, a.again) for (of, seed), n in many.items() for k in (None, *(a.only or range(n)))]
    with ProcessPoolExecutor(4) as pool:
        said = list(pool.map(one, jobs))
    clean, bad = {(of, seed): got for (of, seed, k, _), (_, got) in zip(jobs, said) if k is None}, 0
    for (of, seed, k, _), (name, got) in zip(jobs, said):
        if k is None:
            continue
        wrong = [got] if isinstance(got, str) else same(clean[of, seed], got)
        held = [] if isinstance(got, str) else got[3]
        if name in HELD and held:
            wrong = []
        if a.only or wrong or held and name not in HELD:
            wrong += held if name not in HELD else []
            new = [] if isinstance(got, str) else [q for q in got[1] if q not in clean[of, seed][1]]
            print(f"{'WRONG' if wrong else 'fine '} {k:3} {name}, {of}, seed {seed}: {'; '.join(wrong[:6])}" + "".join(f"\n      asked {q[:220]}" for q in new[:3]))
        bad += bool(wrong)
    print(f"{len(jobs) - len(clean) - bad} of {len(jobs) - len(clean)} small mistakes did no harm")
    return not bad


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
