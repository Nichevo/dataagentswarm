"""The Linker: which columns in different files hold the same things, also if the codes are written differently?

    files, said, links = link(files)        `files` maps a name to a DataFrame of raw values. `said` holds what was done, and what a person should settle

It comes before `read`, which only sees that two columns belong together if the codes are the same. Only the values count. A heading is used in one case: small whole numbers
such as 1 to 20, which could be stores, weeks or pieces, and say nothing by themselves.

    as it is            the same codes, but for capitals, spaces and zeros in front
    two in one          "S01-1001" is split into a store and an item, if one of them is known from another file
    written differently "SKU-1001", "1001 blue 500 ml" and "10-01" next to 1001. A few ways to tidy up are tried, and the simplest one that makes the codes fit is used
    a translation list  a file with two codes for each thing says that the codes of one file stand for those of another

If nothing needs to be done, the files come back untouched. The Join checker (joining.py) comes next.
"""
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from codes import FEW, FITS, MOST, Said, fit, in_parts, share, tidy, turned
from reading import CLOCK, TASTE, read_dates

SAME = .8                                       # share of two lists that must be the same as they are
EMPTY_WORDS = {"id", "nr", "no", "code", "number", "num", "key", "name", "the", "of", "ref"}


@dataclass
class Column:
    """A column that may hold codes or labels."""
    file: str
    name: str
    values: dict                                # as in the file: tidied up
    counting: bool                              # small whole numbers, which prove nothing by themselves
    digits: bool = False                        # nothing but whole numbers, so it could also be an amount
    key: bool = False                           # it helps to tell the rows apart
    in_list: bool = False                       # the file has no dates, so it is a list of things

    @property
    def example(self):
        return next(iter(self.values))


@dataclass
class Group:
    """Columns that hold the same things, written in the same way."""
    columns: list
    keys: set = field(default_factory=set)

    @property
    def files(self):
        return {c.file for c in self.columns}

    def spelled(self):
        """How each code is written in the files."""
        return {t: v for c in self.columns for v, t in c.values.items()}


def codes_in(raw, name, file):
    """The column as a `Column`, or None if it holds dates, amounts or nothing."""
    seen = pd.unique(raw.dropna())
    values = {v: t for v in seen if (t := tidy(v))}
    different = set(values.values())
    if len(different) < 2:
        return None
    digits = [t for t in different if t.isdigit()]
    if len(digits) < MOST * len(different):
        text = pd.Series(list(different)[:TASTE], dtype=object)
        if read_dates(text.str.replace(CLOCK, "", regex=True)) is not None:
            return None
        if pd.to_numeric(text.str.replace(r"[,%$€£¥]", "", regex=True), errors="coerce").notna().mean() >= MOST:
            again = text.str.extract(r"^\d+[.,](\d+)$")[0]                  # numbers with decimals, unless 100.1 is a way to write 1001
            return Column(file, name, values, False, True) if again.notna().all() and again.str.len().nunique() == 1 else None
        return Column(file, name, values, False)
    if read_dates(pd.Series([str(v) for v in seen[:TASTE]], dtype=object)) is not None:
        return None
    return Column(file, name, values, np.mean([len(t) >= 3 for t in digits]) < .9, True)


def looks(files):
    """All columns that may hold codes, by file, and which column holds the dates."""
    found, dates = {}, {}
    for file, raw in files.items():
        found[file] = [c for name in raw if (c := codes_in(raw[name], name, file)) is not None]
        dates[file] = [name for name in raw if len(seen := raw[name].dropna().astype(str).unique()) > 1 and read_dates(pd.Series(seen[:TASTE], dtype=object).str.replace(CLOCK, "", regex=True)) is not None]
        labels = [c.name for c in found[file] if not (c.digits if dates[file] else c.counting) and len(c.values) < len(raw) / 2]
        for c in found[file]:
            c.key, c.in_list = not c.counting and tells_apart(raw, dates[file][:1], labels, c), not dates[file]
    return found, dates


def tells_apart(raw, when, others, c):
    """Do the rows need this column, or would they be different without it?"""
    others = [n for n in others if n != c.name]
    if len(raw) < 2 or raw.duplicated(when + others + [c.name]).any() or when + others and not raw.duplicated(when + others).any():
        return False
    return not (c.digits and when) or len(raw[others + [c.name]].drop_duplicates()) <= len(raw) / 5        # codes come back on every date. With an amount among them, the rows do not


def small_numbers(files, found, dates, groups):
    """Columns with small numbers that could be codes. What tells the rows apart is known by now, so an amount does not get a turn."""
    out = {}
    for file, raw in files.items():
        known = {c.name for g in groups for c in g.columns if c.file == file and (len(g.columns) > 1 or not c.digits)}
        for c in found[file]:
            if c.counting:
                c.key = bool(tells_apart(raw, dates[file][:1], [n for n in known if len(raw[n].unique()) < len(raw) / 2 or not dates[file]], c))
        out[file] = [c for c in found[file] if c.counting and (c.key or not dates[file] or words(c.name))]
    return out


def words(heading):
    return {w.casefold().rstrip("s") for w in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", str(heading))} - EMPTY_WORDS


def alike(a, b):
    return bool(words(a.name) & words(b.name))


def are_codes(group):
    """Not amounts, and not small numbers."""
    return not any(c.counting for c in group.columns) and any(c.key or not c.digits for c in group.columns)


def same(a, b):
    """True, False, or None if a person should say."""
    x, y = set(a.values.values()), set(b.values.values())
    fits, both = share(x, y)
    if not (a.counting or b.counting):
        amount = any(c.digits and not c.key for c in (a, b)) and both < .5 * len(x | y)
        return fits >= SAME and both >= min(FEW, len(x), len(y)) and not amount
    if not (a.counting and b.counting) or both < SAME * len(x | y):
        return False                            # 1 to 20 is a part of 1 to 52, but that says nothing
    if alike(a, b):
        return a.key or b.key
    return None if a.key and b.key and both >= FEW else False


def grouped(found):
    """Columns with the same codes, put together, and the pairs that a person should settle."""
    columns = [c for cs in found.values() for c in cs]
    parent, doubts = list(range(len(columns))), []

    def top_of(i):
        while parent[i] != i:
            i = parent[i]
        return i

    for i, a in enumerate(columns):
        for j in range(i):
            if a.file != columns[j].file and (answer := same(a, columns[j])) is not False:
                if answer:
                    parent[top_of(i)] = top_of(j)
                else:
                    doubts.append((columns[j], a))
    groups = {}
    for i, c in enumerate(columns):
        g = groups.setdefault(top_of(i), Group([]))
        g.columns.append(c)
        g.keys |= set(c.values.values())
    return list(groups.values()), doubts


def link(files):
    found, dates = looks(files)
    groups, _ = grouped({f: [c for c in cs if not c.counting] for f, cs in found.items()})
    small, doubts = grouped(small_numbers(files, found, dates, groups))
    linker = Linker(dict(files), groups + small)
    linker.two_in_one()
    linker.written_differently()
    linker.translated()
    linker.small_numbers_apart()
    linker.ask(doubts)
    return linker.files, linker.said, linker.groups


class Linker:
    """The files as they are now, and the groups of columns that belong together. Each step puts more columns together."""

    def __init__(self, files, groups):
        self.files, self.groups, self.said = files, groups, []

    def write(self, c, spell, what, says, also=()):
        """Puts other codes in a column. `spell` turns the tidy code into the new one, and `says` makes a sentence of an old and a new one."""
        old, column = c.example, self.files[c.file][c.name]
        self.files[c.file] = self.files[c.file].assign(**{c.name: column.map({v: spell(t) for v, t in c.values.items()})})
        c.values = {spell(t): tidy(spell(t)) for t in c.values.values()}
        self.said.append(Said(what, c.file, c.name, says(old, c.example), also))

    def two_in_one(self):
        for g in [g for g in self.groups if not g.columns[0].digits]:
            others = [h for h in self.groups if h is not g and are_codes(h)]
            if any(share(g.keys, h.keys)[0] >= FITS for h in others if len(h.keys) >= FEW) or (parts := in_parts(g.keys, [h for h in others if len(h.keys) < len(g.keys)])) is None:
                continue
            *ends, apart = parts
            for c in g.columns:
                self.split(c, ends, {v: apart(t) for v, t in c.values.items()})
            self.groups.remove(g)

    def split(self, c, ends, parts):
        """Puts the two things that a column holds in columns of their own. `ends` are the groups they belong to, or None for something that is new."""
        for k, g in enumerate(ends):
            write_as, name = {t: str(v) for t, v in g.spelled().items()} if g else {}, f"{c.name} ({k + 1})"
            values = {v: write_as.get(p[k], p[k]) for v, p in parts.items()}
            self.files[c.file] = self.files[c.file].assign(**{name: self.files[c.file][c.name].map(values)})
            says, other = f"“{values[c.example]}” in “{c.example}” is", g.columns[0] if g else None
            self.said.append(Said("split", c.file, c.name, *((f"{says} {other.name} in {other.file}", (other.file, other.name)) if g else (f"{says} something that no other file has",))))
            if g:
                g.columns.append(Column(c.file, name, {v: tidy(v) for v in set(values.values()) if v is not None}, False, in_list=c.in_list))
        self.files[c.file] = self.files[c.file].drop(columns=c.name)

    def written_differently(self):
        """Time and again, the two groups that fit best become one, until nothing fits any more."""
        ways, fits = {}, {}

        def best(*both):
            at = tuple((id(g), len(g.keys)) for g in both)
            for name, g in zip(at, both):
                if name not in ways:
                    ways[name] = turned(g.keys)
            if at not in fits:
                fits[at] = fit(ways[at[0]], ways[at[1]])
            return fits[at]

        while True:
            some = sorted((g for g in self.groups if are_codes(g)), key=lambda g: (-len(g.columns), np.mean([len(k) for k in g.keys])))       # the plainest way to write a code comes first
            tried = [(how, g, h) for i, g in enumerate(some) for h in some[i + 1:] if not h.files <= g.files and (how := best(g, h)) is not None]
            if not tried:
                return
            (_, (_, one), (name, two)), g, h = max(tried, key=lambda x: x[0][0])
            write_as, other = {one(t): str(v) for t, v in g.spelled().items()}, g.columns[0]
            read = f". The codes were read {name}" if name != "as it is" else ""
            if any(two(t) not in g.keys or two(t) != t for t in h.keys if two(t) in write_as):
                for c in h.columns:
                    self.write(c, lambda t: write_as.get(two(t), two(t)), "rule", lambda old, new: f"“{old}” is “{new}” in {other.file}{read}", (other.file, other.name))
            g.columns += h.columns
            g.keys |= {tidy(v) for c in h.columns for v in c.values}
            self.groups.remove(h)

    def translated(self):
        """A list with two codes for each thing says that the codes of one group stand for those of another."""
        for file, raw in list(self.files.items()):
            at = {c.name: g for g in self.groups for c in g.columns if c.file == file and c.in_list and not c.counting}
            both = [n for n in at if raw[n].nunique() >= max(MOST * len(raw), 5)]
            for a, b in ((a, b) for a in both for b in both):
                g, h = at[a], at[b]
                if g is h or g not in self.groups or h not in self.groups or len(h.columns) < 2 or len(g.columns) < max(2, len(h.columns)) or h.files & g.files != {file}:
                    continue
                stands_for = {tidy(y): str(x) for x, y in zip(raw[a], raw[b])}
                for c in [c for c in h.columns if c.file != file]:
                    self.write(c, lambda t: stands_for.get(t, t), "translated", lambda old, new: f"“{old}” is “{new}”, says {file}", (file, a))
                    g.columns.append(c)
                self.groups.remove(h)

    def small_numbers_apart(self):
        """The small whole numbers that belong together get a word in front, so that nobody takes them for something else that also runs from 1 to 20."""
        counting = [g for g in self.groups if all(c.counting for c in g.columns)]
        for g in counting:
            rivals = [h for h in counting if h is not g and share(g.keys, h.keys)[0] >= SAME]
            matters = any(c.key and (not c.in_list or self.files[c.file][c.name].duplicated().any()) for c in g.columns)
            if rivals and (len(g.columns) > 1 or matters):
                word = g.columns[0].name if len(g.columns) == 1 else min((w for c in g.columns for w in words(c.name)), key=len, default="code")
                for c in g.columns:
                    self.write(c, lambda t: f"{word} {t}", "rule", lambda old, new: f"“{old}” is written as “{new}”, because other columns hold the same small numbers")

    def ask(self, doubts):
        alone = [g.columns[0] for g in self.groups if len(g.columns) == 1]
        for a, b in doubts:
            if a in alone and b in alone:       # one that has found its place needs no question
                self.said.append(Said("ask", b.file, b.name, f"Is {b.name} in {b.file} the same as {a.name} in {a.file}? Both hold the same {len(a.values)} small numbers, "
                                      "which proves nothing. They are kept apart until you say so", (a.file, a.name)))
