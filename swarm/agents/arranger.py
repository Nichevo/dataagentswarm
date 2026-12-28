"""Arranger: turns every table into a plain one with a row for each fact, and puts tables together that are parts of the same one.

Reads   opened, and the text of every file
Writes  arranged, and the text of the plain tables
Cares   that nothing is lost, and nothing is counted twice

    parts of one            a file for each month or each region. What only the name of the file says, such as the date, becomes a column
    another layout          months as headings, key figures below each other, and so on. See tools/layouts.py
    two files for orders    one with a line for each order, and one with a line for each item of it
"""
import re
from itertools import combinations

import numpy as np
import pandas as pd

from ..tools.cells import names_in, read_column, read_dates, tidy, whole
from ..tools.folder import alone, load, save
from ..tools.layouts import figure, plain, with_year
from ..tools.periods import in_heading

STAMP = r"[ _-]*((19|20)\d\d([-_. ]?W?\d\d?([-_. ]?\d\d?)?)?|[0-3]?\d([-_. ]?)[01]?\d\5((19|20)\d\d|\d\d)|\(\d+\))$"     # a date or (2) at the end of the name of a file
TASTE = 200                                     # lines of a file that are looked for in another one, before all of them are
ORDERS = 50                                     # different ones, at least, before two files are taken for orders and their lines
FEW = 1.2                                       # dates for one order, on average, at most


def work(run):
    opened = run.read("opened")
    found, did = {n: with_year(load(run.folder / "text", n)[0], n) for n in opened.file}, dict(zip(opened.file, opened.did))
    for copy, of in nothing_new(found).items():
        del found[copy]
        did[of] = "; ".join(filter(None, [did[of], f"{copy} has no line that is not in here, so it was left out"]))
    tables = together(found)
    known = dict(zip(tables, run.share("things", tables, lambda name: things_in(tables[name][0]))))

    def arrange(name):
        raw, double = once(tables[name][0])
        try:
            raw, how = plain(raw, [things for other, sets in known.items() if other != name for things in sets], name)
            return raw, double + how, True
        except Exception:
            return raw, double, False
    said, new = {}, {}
    for (name, (_, parts)), (raw, how, fine) in zip(tables.items(), run.share("layouts", tables, arrange)):
        said[name] = [what for p in parts for what in did[p].split("; ") if what] + ([f"put together from {len(parts)} files"] if len(parts) > 1 else []) + how
        new[name] = raw
        if not fine:
            run.ask("Arranger", name, f"The layout of {name} is too much for the swarm. Can you have a look at it?")
    out, parts = {}, {name: parts for name, (_, parts) in tables.items()}
    for name, (raw, some) in together(new).items():                                             # a wide table for each year only fits together now
        out[name], parts[name] = raw, [p for s in some for p in parts[s]]
        said[name] = [what for s in some for what in said[s]] + ([f"put together from {len(some)} files"] if len(some) > 1 else [])
    for heads, lines, a, b in orders(out, run.share):
        out[lines], taken = with_heads(out[lines], out[heads], a, b)
        said[lines].append(f"{', '.join(taken)} came from {heads}")
        parts[lines] += parts[heads]
        if not any(read_column(out[heads][c])[0] == "number" for c in out[heads] if c not in taken):
            del out[heads]
    rows = []
    for name, raw in out.items():
        save(run.folder / "text", name, raw)
        rows.append((name, len(raw), raw.shape[1], "; ".join(dict.fromkeys(said[name])), "|".join(parts[name])))
    run.write("arranged", rows)


def once(raw):
    """Lines that are in there twice, by mistake. It takes a column in which nothing comes back otherwise, such as a reference, to know that."""
    left = raw.drop_duplicates(ignore_index=True)
    if len(left) == len(raw) or not any(left[c].is_unique for c in left):
        return raw, []
    return left, [f"{len(raw) - len(left):,} lines are in there twice, and count once"]


def things_in(raw):
    """The things that a file is about, for each of its columns that could name some."""
    out = []
    for c in raw if raw.shape[1] < 100 else ():
        names = names_in(raw[c])
        listed = len(names) == len(raw) or any(re.search(r"\D", n) for n in names)          # numbers only count as names in a list with one row for each
        if 2 < len(names) < 200_000 and listed and read_column(raw[c])[0] in ("label", "note", "number"):
            out.append(names)
    return out


# Parts of one table

def nothing_new(found):
    """Files with dates of which every line is also in another file with the same headings: a copy, or an older export that is still in the folder. As {name: the file that has it all}."""
    out, names = {}, sorted(found, key=lambda n: -len(found[n]))
    values = lambda t, c: set(pd.unique(t[c].astype(str)))
    for k, small in enumerate(names):
        b = found[small]
        if not len(b) or not any(read_column(b[c].head(TASTE))[0] == "when" for c in b):
            continue
        for large in [n for n in names[:k] if n not in out and set(found[n]) == set(b)]:
            a = found[large][list(b)]
            if all(values(b, c) <= values(a, c) for c in b) and len(pd.concat([a, b]).astype(str).drop_duplicates()) == len(a.astype(str).drop_duplicates()):
                out[small] = large
                break
    return out


def together(found):
    """One table for files that are parts of the same one, as {name: (table, names of its files)}. A date at the end of the name of a file is no part of the name."""
    base = {name: re.sub(STAMP, "", name) or name for name in found}
    groups = []
    for name, raw in found.items():
        same = next((g for g in groups if set(found[g[0]]) == set(raw) and (base[g[0]] == base[name] or parts_of_one(found[g[0]], raw) or places(base[g[0]], base[name]))), None)
        groups.append([name]) if same is None else same.append(name)
    out = {}
    for parts in groups:
        name = base[parts[0]] if len({base[p] for p in parts}) == 1 else parts[0]
        name = parts[0] if name in out or sum(base[g[0]] == name for g in groups) > 1 else name
        some = with_dates({p: found[p] for p in parts})
        if len({base[p] for p in parts}) > 1 and not all(parts_of_one(some[parts[0]], some[p]) for p in parts[1:]):
            some = {p: raw.assign(part=pd.Categorical([base[p]] * len(raw))) for p, raw in some.items()}
        out[name] = one_below_the_other(list(some.values())), parts
    return out


def places(a, b):
    """Do two names only differ in one word, such as sales_north and sales_south? Not if that word is a number, or a key figure as in sales_forecast."""
    a, b = (re.findall(r"[^ _.-]+", name) for name in (a, b))
    other = [(x, y) for x, y in zip(a, b) if x != y]
    return len(a) == len(b) > 1 and len(other) == 1 and not any(figure(w) or re.search(r"\d", w) for w in other[0])


def with_dates(parts):
    """A file for each week, with the date only in its name. That date becomes a column if the numbers in the files are not the same. A list stays a list."""
    if len(parts) < 2 or any(read_column(raw[c])[0] == "when" for raw in parts.values() for c in raw):
        return parts
    stamps = pd.Series({p: (in_heading(p.replace("_", "-")) or ("",))[0] for p in parts}, dtype=object)
    days = read_dates(stamps) if stamps.is_unique and (stamps != "").all() else None
    if days is None or days.isna().any():
        return parts
    rows = pd.concat([raw.astype(str) for raw in parts.values()], ignore_index=True)
    numbers = [c for c in rows if read_column(rows[c])[0] == "number"][:5]
    for some in [set(cs) for many in range(1, len(numbers) + 1) for cs in combinations(numbers, many)]:
        key = [c for c in rows if c not in some]                # every file says something about the same things once
        if key and rows.duplicated(key).mean() >= .3 and not any(raw.duplicated(key).any() for raw in parts.values()):
            if rows.drop_duplicates().duplicated(key).mean() < .2:
                return parts
            return {p: raw.assign(date=pd.Categorical([f"{days[p]:%Y-%m-%d}"] * len(raw))) for p, raw in parts.items()}
    return parts


def one_below_the_other(parts):
    """Parts of one table as one table. If two exports say something about the same thing on the same day, the last one counts."""
    if len(parts) == 1:
        return parts[0]
    all_ = pd.DataFrame({c: pd.api.types.union_categoricals([p[c].astype("category") for p in parts]) for c in parts[0]}).drop_duplicates(ignore_index=True)
    if len(all_) == sum(map(len, parts)):
        return all_
    looks = {c: read_column(all_[c])[0] for c in all_}
    key = [c for c, kind in looks.items() if kind in ("when", "label")]
    clean = not any(p.duplicated(key).any() for p in parts)     # otherwise the same day may well be there more than once
    return all_.drop_duplicates(key, keep="last", ignore_index=True) if key and clean else all_


def parts_of_one(a, b):
    """Are two files with the same headings parts of one table, such as one file for each year?

    Not if both say something about the same thing on the same day, such as what was ordered and what was sold.
    Nor if they are about different things, such as a list of items and a list of stores.
    """
    first, second = ({c: read_column(x[c]) for c in a} for x in (a, b))
    both = lambda *kinds: [c for c in a if first[c][0] in kinds and second[c][0] in kinds]
    when, named = both("when"), both("label", "note")
    if any(first[c][1].max() < second[c][1].min() or second[c][1].max() < first[c][1].min() for c in when):
        return True
    if when:
        x, y = (pd.DataFrame({c: v for c, (_, v) in columns.items()}) for columns in (first, second))
        key, codes = when + both("label"), sorted((c for c in both("number") if whole(x[c])), key=lambda c: x[c].nunique())
        while x.duplicated(key).any() and codes:                # codes that are numbers are not known as such yet
            key.append(codes.pop(0))
        named = both("label")                                   # next to a date, a label that never comes back is a note
        if not x.duplicated(key).any() and not y.duplicated(key).any():
            named = key[len(when):]
            if pd.concat([x[key].astype(str), y[key].astype(str)]).duplicated().any():
                return False
    return not named or any(names_in(a[c]) & names_in(b[c]) for c in named)


# Orders and their lines

def orders(tables, share=alone):
    """Pairs of files, one with a line for each order and one with a line for each item of it, and the columns that have the number of the order. No other file knows those numbers,
    otherwise they could be items or stores."""
    def look(column):
        n, c = column
        kind = read_column(tables[n][c])[0]
        return kind, {tidy(v) for v in names} if kind != "when" and len(names := names_in(tables[n][c])) >= ORDERS else None
    columns = [(n, c) for n, raw in tables.items() for c in raw]
    seen = dict(zip(columns, share("columns", columns, look)))
    when, codes = {n: [c for c in raw if seen[n, c][0] == "when"] for n, raw in tables.items()}, {column: names for column, (_, names) in seen.items() if names is not None}
    out = []
    for heads, lines in [(a, b) for a in tables for b in tables if a != b and when[a]]:
        if any(lines in pair[:2] or heads == pair[1] for pair in out) or (pair := orders_in(heads, lines, tables, when[lines], codes)) is None:
            continue
        mine = codes[lines, pair[1]]
        if not any(len(mine & other) > .5 * len(mine) for (n, _), other in codes.items() if n not in (heads, lines)):
            out.append((heads, lines, *pair))
    return out


def orders_in(heads, lines, tables, dates, codes):
    """The column with the number of the order in both files, or None if they are something else."""
    for a in [c for c in tables[heads] if (heads, c) in codes and tables[heads][c].is_unique]:
        for b in [c for c in tables[lines] if (lines, c) in codes]:
            there = codes[lines, b]
            if len(there & codes[heads, a]) < .95 * len(there) or np.mean([v.isdigit() for v in there]) > .5 and len(max(there, key=len)) < 4:
                continue
            raw = tables[lines]
            mine = raw[b].astype(object).map({v: tidy(v) for v in names_in(raw[b])})
            if not mine.is_unique and all(raw[c].groupby(mine).nunique().mean() <= FEW for c in dates):              # an item is sold on many days, but an order has only one
                return a, b
    return None


def with_heads(lines, heads, a, b):
    """The lines with what the other file says about their order. Its numbers stay where they are, because they would count once for every line."""
    take = [c for c in heads if c != a and read_column(heads[c])[0] not in ("number", "ignore")]
    at = pd.Series(np.arange(len(heads)), heads[a].astype(str).map(tidy)).reindex(lines[b].astype(str).map(tidy)).to_numpy()
    out = lines.drop(columns=b)
    for c in take:
        text = heads[c].astype("category")
        out[c if c not in lines else f"{c} of the order"] = pd.Categorical.from_codes(np.append(text.cat.codes.to_numpy(), -1)[np.nan_to_num(at, nan=-1).astype(int)], text.cat.categories)
    return out, take
