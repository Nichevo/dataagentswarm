"""Opens a file, also if it is not quite a table. If that is too hard, it says so in a question for a person, and everything else can go on.

    raw, did = open_table("stock.csv")          `did` says what had to be worked out, such as "the table starts on line 4"

Most files open the usual way. If one does not, or if it looks odd, a few things are tried: another sign between the columns, a title above the table, letters of an old
program, and a few broken lines. `TooHard` means that a person has to look, and its text is the question.
"""
import csv
import io
import re
from collections import Counter
from pathlib import Path

import pandas as pd

LINES = 400                                     # that are looked at to see how a file is put together
BROKEN = .02                                    # share of the lines that may have another length. They are left out
SIGNS = {",": "commas", ";": "semicolons", "\t": "tabs", "|": "upright lines"}


class TooHard(Exception):
    """A file that nobody but a person can do something about."""


def usual(file, **how):
    """Text is held as codes, with a list of what each code stands for."""
    return pd.read_csv(file, dtype="category", keep_default_na=False, **how)


def odd(raw):
    """Does it look as if it was opened the wrong way?"""
    names = [str(c) for c in raw]
    without = sum(n.startswith("Unnamed: ") or not n.strip() for n in names)
    return without > len(names) / 3 or len(names) == 1 and any(s in names[0] for s in list(SIGNS)[1:]) or raw.index.nlevels > 1 or not isinstance(raw.index, pd.RangeIndex)


def open_table(file):
    file = Path(file)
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
            return raw, []
    except Exception:                           # whatever is wrong, the slow way finds out
        pass
    return slowly(file, "utf-16" if wide else None)


def slowly(file, code):
    did = []
    if code is None:
        try:
            Path(file).read_text("utf-8-sig")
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
        if sizes:
            size, often = sizes.most_common(1)[0]
            if best is None or often * (size > 1) > best[0]:
                best = often, sign, size, rows
    if best is None:
        rows = [line for line in lines if line.strip()]
        if len(rows) < 2:
            raise TooHard(f"{file.name} has only one line. Is something missing?")
        return pd.DataFrame({rows[0]: pd.Series(rows[1:], dtype="category")}), did       # a list with one column is a table too
    _, sign, size, rows = best
    full = lambda r: len(r) == size and sum(bool(v.strip()) for v in r) >= max(2, size - 1)
    top = next((i for i, r in enumerate(rows) if full(r) and not any(re.fullmatch(r"\s*-?[\d.,]+\s*", v) for v in r)), next((i for i, r in enumerate(rows) if full(r)), 0))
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
    raw = pd.DataFrame(good, columns=names)
    return raw.astype("category"), did
