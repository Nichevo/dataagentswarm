"""Opener: opens whatever is in the folder and in the folders inside it.

Reads   your files, and nothing else
Writes  opened, first, and the text of every file in the folder `text`
Cares   that no file stops the run. What it cannot open becomes a question

Most files open the usual way. If one does not, a few things are tried: another sign between the columns, a title above the table, two lines of
headings, the letters of an old program, and a few broken lines. Every sheet of an Excel file counts as a file, and so does every
file in a zip or gz file.
"""
import csv
import io
import re
from collections import Counter
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from ..tools.cells import emptied, read_dates
from ..tools.folder import save
from ..tools.periods import in_heading
from ..tools.unpacked import unpack
from ..yours import patiently

LINES = 400                                     # that are looked at to see how a file is put together
FIRST = 6                                       # lines that are kept to show what the file looked like
BROKEN = .02                                    # share of the lines that may have another length. They are left out
SIGNS = {",": "commas", ";": "semicolons", "\t": "tabs", "|": "upright lines"}
LONG = 5                                        # lines in one cell. More than that is no remark, but a quote that was never closed
TEXT, EXCEL = (".csv", ".tsv", ".txt"), (".xlsx", ".xlsm", ".xlsb", ".xls")
PACKED, OTHER = (".zip", ".gz", ".7z", ".rar"), (".dat", ".ods", ".numbers", ".json", ".xml", ".parquet", ".dbf", ".mdb", ".accdb", ".sav", ".sas7bdat", "")       # what may well hold a table too
HEAVY = 20_000_000                              # bytes in all files together. Then this takes so long that others should help
FEW = 5                                         # files that are passed over, and that are named
DEEP, MANY = 4, 5000                            # folders inside each other, and files. Whoever points at a whole disk does not wait for hours


class TooHard(Exception):
    """A file that nobody but a person can do something about."""


def work(run):
    files, rows, first = tables_in(Path(run.about("files")), Path(run.about("keep")), run.folder / "unpacked"), [], []
    passed = files.pop("", [])
    if not files:
        run.ask("Opener", "", "There are no CSV or Excel files in the folder. Is it the right one?")
    for file in passed:
        run.ask("Opener", "", f"{file.name} could not be unpacked, or there is no CSV, text or Excel file in it. Can you take the files out of it?" if file.suffix.lower() in PACKED else
                f"{file.name} was not opened, because the swarm only reads CSV, text and Excel files. Can you save it as one of those?")
    for mine, some, question in (found for one in run.share("files", files, lambda name: open_one(run, name, files[name]), sum(f.stat().st_size for f in files.values()) > HEAVY) for found in one):
        if some:
            rows.append((mine, *some[0]))
            first += [(mine, k, line) for k, line in enumerate(some[1], 1)]
        if question:
            run.ask("Opener", mine, question)
    run.write("opened", rows)
    run.write("first", first)


def open_one(run, name, file):
    """Puts the tables in one file in the folder. For each of them its name, what there is to say about it with its first lines, and a question for the person if there is one."""
    out = []
    try:
        some = patiently(open_excel if file.suffix.lower() in EXCEL else open_text, file)
        for sheet, (raw, did, lines) in some.items():
            mine = plain_name(f"{name} {sheet}") if len(some) > 1 else name
            raw, empty = emptied(raw)
            save(run.folder / "text", mine, raw)
            out.append((mine, ((len(raw), raw.shape[1], "; ".join(did + empty), file.name + (f", sheet {sheet}" if len(some) > 1 else "")), lines), ""))
            out += [(mine, None, f"In {file.name}, {what}. {'Is that all right?' if 'left out' in what else 'Can you add them?'}") for what in did if "left out" in what or "no headings" in what]
    except TooHard as question:
        out.append((name, None, str(question)))
    except PermissionError:
        out.append((name, None, f"{file.name} was open in another program and could not be read, so this run went on without it. Can you close it before the next one?"))
    except Exception:
        out.append((name, None, f"Something in {file.name} is too much for the swarm. Can you have a look at it?"))
    return out


def tables_in(top, keep, room):
    """The files that could hold a table, by name. If two of them have the same name, the folders that they are in become a part of it. What is in a zip or gz file is taken out, into `room`."""
    found, other, folders = [], [], [(top, 0)]
    while folders and len(found) < MANY:
        folder, deep = folders.pop(0)
        for f in sorted(folder.iterdir(), key=lambda f: f.name):
            if f.name.startswith((".", "~")) or f == keep:
                continue
            if f.is_dir():
                folders += [(f, deep + 1)] if deep < DEEP else []
            elif f.suffix.lower() in TEXT + EXCEL:
                found.append(f)
            elif f.suffix.lower() in PACKED + OTHER:
                inside = unpack(f, room, TEXT + EXCEL) if f.suffix.lower() in (".zip", ".gz") else None
                found += inside or []
                other += [] if inside else [f]
    often = Counter(f.stem for f in found)
    names = {}
    for f in found[:MANY]:
        name = plain_name(f.stem if often[f.stem] == 1 else " ".join([f.stem, "-".join(f.relative_to(top).parts[:-1]) if top in f.parents else Path(f.parent.name).stem]))
        names[name if name not in names else f"{name} {f.suffix[1:]}"] = f
    return dict(sorted(names.items())) | ({"": other[:FEW]} if other else {})              # under no name: files that are passed over, and that a person should know about


# One file

def usual(file):
    """Text is held as codes, with a list of what each code stands for."""
    return pd.read_csv(file, dtype="category", keep_default_na=False)


def odd(raw):
    """Does it look as if it was opened the wrong way?"""
    names = [str(c) for c in raw]
    without = sum(n.startswith("Unnamed: ") or not n.strip() or n.rpartition(".")[0] in names and n.rpartition(".")[2].isdigit() for n in names)        # 2024, 2024.1, 2024.2: a second line of headings is below them
    if len(names) == 1:                         # one column that holds a whole line, below a title
        some = pd.Series([names[0], *raw.iloc[:, 0].astype(str).head(LINES)])
        return any(some.str.contains(s, regex=False).mean() > .5 or s in names[0] for s in list(SIGNS)[1:])
    return without > len(names) / 3 or not isinstance(raw.index, pd.RangeIndex) or headless(raw.head(LINES))


def headless(raw):
    """Is the first line not a heading, but as good as all others? Then there is a date above the dates, or a number above numbers next to a name that comes back below it."""
    text = {c: raw[c].astype(str).str.strip() for c in raw}
    first = {c: str(c).strip() for c in raw}
    if any(re.search(r"\d", first[c]) and read_dates(pd.Series([first[c]])) is not None and (t := text[c][text[c] != ""].drop_duplicates()).size and read_dates(t) is not None for c in raw):
        return True
    back = [text[c] == first[c] for c in raw if first[c]]
    again = np.logical_or.reduce(back) & ~np.logical_and.reduce(back) if back else np.zeros(1, bool)                      # a line that repeats all headings is none of these
    return bool(again.sum() > 1 and any(re.fullmatch(r"-?\d+([.,]\d+)?", first[c]) and text[c].str.fullmatch(r"-?\d+([.,]\d+)?").mean() > .9 for c in raw))


def swallowed(raw, file):
    """Did a loose quote make one cell out of many lines?"""
    with open(file, "rb") as f:
        many = sum(part.count(b"\n") for part in iter(lambda: f.read(1 << 24), b""))
    return many > len(raw) + LONG and any(raw[c].cat.categories.str.count("\n").max() > LONG for c in raw)


def one_line(head):
    """A heading without spaces around it, also if it stands on two lines. The swarm writes “store|item” for two columns, so a heading cannot hold that line itself."""
    return " ".join(str(head).replace("|", "/").split())


def plain_name(name):
    """The name of a table. The swarm writes “sales.units” for a column of a file, so the name of the file cannot hold a dot itself."""
    return " ".join(name.replace("|", "/").replace(".", "_").split())


def cut(lines, sign):
    """The cells of each line. A quote that is never closed would make one cell out of all lines after it, so then every line is read by itself."""
    try:
        rows = list(csv.reader(io.StringIO("\n".join(lines)), delimiter=sign))
        if all(v.count("\n") <= LONG for r in rows for v in r if len(v) > LONG):
            return rows
    except csv.Error:
        pass
    return [next(csv.reader([line], delimiter=sign), []) for line in lines]


def open_text(file):
    """The table in a text file, what had to be worked out to open it, and its first lines, as {"": all three}."""
    with open(file, "rb") as f:
        start = f.read(100_000)
    if not start.strip():
        raise TooHard(f"{file.name} is empty. Is there another one?")
    if start[:4] == b"PK\3\4" or start[:4] == b"\xd0\xcf\x11\xe0":                             # Excel, with another name
        return open_excel(file)
    wide = start[:2] in (b"\xff\xfe", b"\xfe\xff")
    if not wide and sum(b < 9 or 13 < b < 32 for b in start) > .01 * len(start):
        raise TooHard(f"{file.name} is not a table, but something else, such as a picture or a program. What should it be?")
    first = start.decode("utf-16" if wide else "utf-8", errors="replace").splitlines()[:FIRST]
    try:
        raw = usual(file)
        if len(raw) and not odd(raw) and not swallowed(raw, file):
            return {"": (raw.rename(columns=one_line), [], first)}
    except Exception:                           # whatever is wrong, the slow way finds out
        pass
    return {"": (*slowly(file, "utf-16" if wide else None), first)}


def open_excel(file):
    """The table on every sheet that holds one."""
    try:
        from python_calamine import CalamineWorkbook
    except Exception:
        raise TooHard(f"{file.name} is an Excel file, and the library that opens those cannot be used here. Can you save it as CSV, or run “conda env update --prune” once?")
    out = {}
    try:
        with open(file, "rb") as f:
            book = CalamineWorkbook.from_filelike(f)
            sheets = {s.name: book.get_sheet_by_name(s.name).to_python() for s in book.sheets_metadata if str(s.visible).endswith("Visible") and str(s.typ).endswith("WorkSheet")}
    except PermissionError:
        raise
    except Exception:
        raise TooHard(f"{file.name} is an Excel file that does not open. Is it damaged, or does it have a password?")
    for name, cells in sheets.items():
        rows = [[written(v) for v in r] for r in cells]
        rows = [r for r in rows if any(r)]
        often = Counter(k for r in rows for k, v in enumerate(r) if v)
        keep = [k for k in sorted(often) if often[k] >= max(2, BROKEN * len(rows))]             # one cell next to a table is a note
        rows = [[r[k] for k in keep] for r in rows]
        try:
            raw, did = as_table(rows, f"sheet {name} of {file.name}", len(keep), [])
            out[name] = raw, did, [" | ".join(r) for r in rows[:FIRST]]
        except TooHard as why:
            last = why
    if not out:
        raise last if sheets else TooHard(f"{file.name} has no sheet with a table. Is it the right file?")
    return out


def written(value):
    """A cell of Excel as text."""
    if isinstance(value, datetime):
        return f"{value:%Y-%m-%d}" + (f" {value:%H:%M:%S}" if value.time() != datetime.min.time() else "")
    if isinstance(value, date):
        return f"{value:%Y-%m-%d}"
    return repr(int(value) if value == int(value) else value) if isinstance(value, float) and abs(value) < 1e15 else str(value).strip()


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
        rows = cut(lines[:LINES], sign)
        sizes = Counter(len(r) for r in rows if len(r) > 1)
        if sizes and (best is None or sizes.most_common(1)[0][1] > best[0]):
            best = sizes.most_common(1)[0][1], sign, sizes.most_common(1)[0][0], rows
    if best is None:
        rows = [line for line in lines if line.strip()]
        if len(rows) < 2:
            raise TooHard(f"{file.name} has only one line. Is something missing?")
        return pd.DataFrame({rows[0]: pd.Series(rows[1:], dtype="category")}), did       # a list with one column is a table too
    _, sign, size, _ = best
    if sign != ",":
        did.append(f"there are {SIGNS[sign]} between the columns")
    rows, ended = cut(lines, sign), lambda rows, size: np.mean([len(r) < size or not r[size - 1].strip() for r in rows])
    while size > 1 and ended(rows, size) == 1:                                                  # a sign behind the last column, on all lines or on all but the headings
        size -= 1
        rows = [r[:size] for r in rows]
    return as_table(rows, file.name, size, did)


def as_table(everything, name, size, did):
    """Finds the headings among lines of cells, and makes a table of what is below them. Most lines have this many cells."""
    rows = everything[:LINES]
    full = lambda r: len(r) == size and sum(bool(v.strip()) for v in r) >= max(2, size - 1)
    headed = lambda r: full(r) and not any(re.fullmatch(r"\s*-?[\d.,]+\s*", v) for v in r)
    top = next((i for i, r in enumerate(rows) if headed(r)), next((i for i, r in enumerate(rows) if full(r)), 0))
    if not rows or size < 1:
        raise TooHard(f"There is no table in {name}. Is something missing?")
    heads, body = everything[top], [r for r in everything[top + 1:] if any(v.strip() for v in r)]
    if both := two_lines(rows[top - 1], heads) if top else None:
        heads = both
        did.append("two lines of headings became one")
    elif top:
        did.append(f"the table starts on line {top + 1}, below a title")
    good = [r for r in body if len(r) == len(heads)]
    if not body:
        raise TooHard(f"{name} has headings, but nothing below them. Is there another one?")
    if len(body) - len(good) > max(1, BROKEN * len(body)):
        raise TooHard(f"In {name}, {len(body) - len(good)} of {len(body)} lines have more or fewer columns than the headings. Can you save it again?")
    if len(good) < len(body):
        did.append("1 broken line was left out" if len(good) == len(body) - 1 else f"{len(body) - len(good)} broken lines were left out")
    names, seen = [], Counter()
    for k, head in enumerate(heads):
        head = one_line(head) or f"column {k + 1}"
        seen[head] += 1
        names.append(head if seen[head] == 1 else f"{head}.{seen[head] - 1}")
    raw = pd.DataFrame(good, columns=names)
    if headless(raw.head(LINES)):
        did.append("there are no headings, so the columns got a number")
        raw = pd.DataFrame([heads, *good], columns=[f"column {k + 1}" for k in range(len(heads))])
    return raw.astype("category"), did


def two_lines(above, heads):
    """Headings on two lines, such as a year with its months below it, or a month with sales and stock below it. None if the line above is something else, such as a title."""
    filled = [v.strip() for v in above]
    if len(filled) != len(heads) or not any(filled[1:]):
        return None
    last, both = "", []
    for a, b in zip(filled, heads):
        last = a or last
        both.append(f"{last} {b.strip()}".strip())
    dates = lambda names: sum(in_heading(n) is not None for n in names)
    return both if dates(both) > max(dates(heads), 2) or len(set(heads)) < len(heads) and len(set(both)) == len(both) else None
