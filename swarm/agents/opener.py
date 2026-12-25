"""Opener: opens whatever is in the folder, and turns it into plain tables with one row for each fact.

Reads   your files, and nothing else
Writes  opened, and the text of every file in the folder `text`
Cares   that no file stops the run. What it cannot open becomes a question

Most files open the usual way. If one does not, a few things are tried: another sign between the columns, a title above the table, the letters of an
old program, and a few broken lines. Then files that belong together, such as one for each year, become one table, and a wide table, with dates
or items as headings, becomes a long one.
"""
import csv
import io
import re
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from ..tools.cells import different, names_in, read_column, read_dates, read_numbers, same_things, whole
from ..tools.folder import save
from ..yours import patiently

LINES = 400                                     # that are looked at to see how a file is put together
BROKEN = .02                                    # share of the lines that may have another length. They are left out
SIGNS = {",": "commas", ";": "semicolons", "\t": "tabs", "|": "upright lines"}
TEXT, EXCEL = (".csv", ".tsv", ".txt"), (".xlsx", ".xlsm", ".xls")
WIDE = 4                                        # headings that are dates, before it is a wide table
STAMP = r"[ _-]*((19|20)\d\d([-_. ]?\d\d?([-_. ]?\d\d?)?)?|\(\d+\))$"     # a date or (2) at the end of the name of a file


class TooHard(Exception):
    """A file that nobody but a person can do something about."""


def work(run):
    everything = sorted((f for f in Path(run.about("files")).iterdir() if f.is_file()), key=lambda f: f.stem)
    files, found, did = [f for f in everything if f.suffix.lower() in TEXT], {}, {}
    for file in [f for f in everything if f.suffix.lower() in EXCEL and not f.name.startswith("~")]:
        run.ask("Opener", file.stem, f"{file.name} is an Excel file, and the swarm only reads CSV files. Can you save it as CSV?")
    if not files and not run.questions().size:
        run.ask("Opener", "", "There are no CSV files in the folder. Is it the right one?")
    for file in files:
        try:
            found[file.stem], did[file.stem] = patiently(open_table, file)
        except TooHard as question:
            run.ask("Opener", file.stem, str(question))
        except PermissionError:
            run.ask("Opener", file.stem, f"{file.name} was open in another program and could not be read, so this run went on without it. Can you close it before the next one?")
        except Exception:
            run.ask("Opener", file.stem, f"Something in {file.name} is too much for the swarm. Can you have a look at it?")
        for what in [d for d in did.get(file.stem, []) if "left out" in d]:
            run.ask("Opener", file.stem, f"In {file.name}, {what}. Is that all right?")
    tables = together(found)
    known = {name: things_in(raw) for name, (raw, _) in tables.items()}
    rows = []
    for name, (raw, parts) in tables.items():
        said = [what for part in parts for what in did[part]] + ([f"put together from {len(parts)} files"] if len(parts) > 1 else [])
        raw, double = once(raw)
        long, how = unfold(raw, [things for other, sets in known.items() if other != name for things in sets])
        save(run.folder / "text", name, long)
        rows.append((name, len(long), long.shape[1], "; ".join(dict.fromkeys(said + double + how))))
    run.write("opened", rows)


def once(raw):
    """Lines that are in there twice, by mistake. It takes a column in which nothing comes back otherwise, such as a reference, to know that."""
    left = raw.drop_duplicates(ignore_index=True)
    if len(left) == len(raw) or not any(left[c].is_unique for c in left):
        return raw, []
    return left, [f"{len(raw) - len(left):,} lines are in there twice, and count once"]


# One file

def usual(file):
    """Text is held as codes, with a list of what each code stands for."""
    return pd.read_csv(file, dtype="category", keep_default_na=False)


def odd(raw):
    """Does it look as if it was opened the wrong way?"""
    names = [str(c) for c in raw]
    without = sum(n.startswith("Unnamed: ") or not n.strip() for n in names)
    return without > len(names) / 3 or len(names) == 1 and any(s in names[0] for s in list(SIGNS)[1:]) or not isinstance(raw.index, pd.RangeIndex)


def open_table(file):
    """The table in a file, and what had to be worked out to open it."""
    with open(file, "rb") as f:
        start = f.read(100_000)
    if not start.strip():
        raise TooHard(f"{file.name} is empty. Is there another one?")
    if start[:4] == b"PK\3\4" or start[:4] == b"\xd0\xcf\x11\xe0":
        raise TooHard(f"{file.name} is an Excel file with another name. Can you open it in Excel and save it as CSV?")
    wide = start[:2] in (b"\xff\xfe", b"\xfe\xff")
    if not wide and sum(b < 9 or 13 < b < 32 for b in start) > .01 * len(start):
        raise TooHard(f"{file.name} is not a table, but something else, such as a picture or a program. What should it be?")
    try:
        raw = usual(file)
        if len(raw) and not odd(raw):
            return raw.rename(columns=lambda c: str(c).strip()), []
    except Exception:                           # whatever is wrong, the slow way finds out
        pass
    return slowly(file, "utf-16" if wide else None)


def slowly(file, code):
    did = []
    if code is None:
        try:
            file.read_text("utf-8-sig")
            code = "utf-8-sig"
        except UnicodeDecodeError:
            code = "cp1252"
            did.append("the letters are those of an old Windows program")
    with open(file, encoding=code, errors="replace", newline="") as f:
        lines = f.read().splitlines()
    best = None
    for sign in SIGNS:
        rows = list(csv.reader(io.StringIO("\n".join(lines[:LINES])), delimiter=sign))
        sizes = Counter(len(r) for r in rows if len(r) > 1)
        if sizes and (best is None or sizes.most_common(1)[0][1] > best[0]):
            best = sizes.most_common(1)[0][1], sign, sizes.most_common(1)[0][0], rows
    if best is None:
        rows = [line for line in lines if line.strip()]
        if len(rows) < 2:
            raise TooHard(f"{file.name} has only one line. Is something missing?")
        return pd.DataFrame({rows[0]: pd.Series(rows[1:], dtype="category")}), did       # a list with one column is a table too
    _, sign, size, rows = best
    full = lambda r: len(r) == size and sum(bool(v.strip()) for v in r) >= max(2, size - 1)
    headed = lambda r: full(r) and not any(re.fullmatch(r"\s*-?[\d.,]+\s*", v) for v in r)
    top = next((i for i, r in enumerate(rows) if headed(r)), next((i for i, r in enumerate(rows) if full(r)), 0))
    if top:
        did.append(f"the table starts on line {top + 1}, below a title")
    if sign != ",":
        did.append(f"there are {SIGNS[sign]} between the columns")
    everything = list(csv.reader(io.StringIO("\n".join(lines[top:])), delimiter=sign))
    heads, body = everything[0], [r for r in everything[1:] if any(v.strip() for v in r)]
    good = [r for r in body if len(r) == len(heads)]
    if not body:
        raise TooHard(f"{file.name} has headings, but nothing below them. Is there another one?")
    if len(good) < (1 - BROKEN) * len(body):
        raise TooHard(f"In {file.name}, {len(body) - len(good)} of {len(body)} lines have more or fewer columns than the headings. Can you save it again?")
    if len(good) < len(body):
        did.append(f"{len(body) - len(good)} broken lines were left out")
    names, seen = [], Counter()
    for k, name in enumerate(heads):
        name = name.strip() or f"column {k + 1}"
        seen[name] += 1
        names.append(name if seen[name] == 1 else f"{name}.{seen[name] - 1}")
    return pd.DataFrame(good, columns=names).astype("category"), did


# Files that belong together

def together(found):
    """One table for files that are parts of the same one, as {name: (table, names of its files)}. A date at the end of the name of a file is no part of the name."""
    base = {name: re.sub(STAMP, "", name) or name for name in found}
    groups = []
    for name, raw in found.items():
        same = next((g for g in groups if set(found[g[0]]) == set(raw) and (base[g[0]] == base[name] or parts_of_one(found[g[0]], raw))), None)
        groups.append([name]) if same is None else same.append(name)
    out = {}
    for parts in groups:
        name = base[parts[0]] if len({base[p] for p in parts}) == 1 else parts[0]
        name = parts[0] if name in out or sum(base[g[0]] == name for g in groups) > 1 else name
        out[name] = one_below_the_other([found[p] for p in parts]), parts
    return out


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


# Wide tables

def things_in(raw):
    """The things that a file is about, for each of its columns that could name some."""
    out = []
    for c in raw if raw.shape[1] < 100 else ():
        names = names_in(raw[c])
        listed = len(names) == len(raw) or any(re.search(r"\D", n) for n in names)          # numbers only count as names in a list with one row for each
        if 2 < len(names) < 200_000 and listed and read_column(raw[c])[0] in ("label", "note", "number"):
            out.append(names)
    return out


def unfold(raw, known):
    """A table with dates or things as headings becomes one with a row for each. Returns what was done, too."""
    heads = pd.Series(raw.columns, index=raw.columns).astype(str)
    dates = read_dates(heads, share=min(WIDE / len(heads), 1)) if len(heads) >= WIDE else None
    values, name = {}, "date"
    if dates is not None and dates.notna().sum() >= WIDE:
        values = {c: f"{day:%Y-%m-%d}" for c, day in dates.dropna().items()}
    else:
        for things in known:
            named = {c: heads[c] for c in heads.index if heads[c] in things}
            if len(named) >= 3 and len(named) >= .5 * len(heads):
                values, name = named, "thing"
                break
    numbers = {c: numbers_in(raw[c]) for c in values}
    if not values or any(x is None for x in numbers.values()):
        return raw, []
    side = [c for c in raw if c not in values and says_something(raw[c], known)]
    fresh = lambda want: want if want not in side else fresh(want + " ")
    again = lambda c: pd.Categorical.from_codes(np.tile(raw[c].astype("category").cat.codes, len(values)), raw[c].astype("category").cat.categories)
    long = {c: again(c) for c in side}
    long[fresh(name)] = pd.Categorical.from_codes(np.repeat(np.arange(len(values)), len(raw)), list(values.values())) if len(set(values.values())) == len(values) else np.repeat(list(values.values()), len(raw))
    long[fresh("value")] = np.concatenate(list(numbers.values()))
    out = pd.DataFrame(long)
    return out[out[fresh("value")].notna()].reset_index(drop=True), [f"a wide table, with {'dates' if name == 'date' else 'things'} as headings"]


def says_something(column, known):
    """Is it more than a row number, a note, or nothing at all?"""
    kind, values = read_column(column)
    if kind == "number" and whole(values) and values.is_unique and values.min() <= 1:
        return False
    names = names_in(column)
    return kind in ("when", "label", "number") or kind == "note" and (np.mean([len(n) for n in names]) <= 20 or any(same_things(names, things) for things in known))


def numbers_in(column):
    """The numbers in a column of text. None if it holds anything else."""
    place, names = different(column)
    text = pd.Series(names, dtype=object)
    filled = (text != "").to_numpy() & (np.bincount(place[place >= 0], minlength=len(text)) > 0)
    found = read_numbers(text[filled]).reindex(text.index).to_numpy(float) if filled.any() else np.full(len(text), np.nan)
    return None if filled.any() and np.isnan(found[filled]).mean() > .02 else np.append(found, np.nan)[place]
