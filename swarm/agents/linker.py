"""Linker: finds which columns in different files hold the same things, also if the codes are written differently.

Reads   arranged, and the text of every file
Writes  things, rewritten, and the text of a file again if its codes are written in another way now
Cares   that no link is lost, and that no false one is made

    as it is             the same codes, but for capitals, spaces and zeros in front
    two in one           "S01-1001" is split into a store and an item, if one of them is known from another file
    written differently  "SKU-1001", "1001 blue 500 ml" and "10-01" next to 1001. A few ways to tidy up are tried, and the simplest one that fits is used
    a translation list   a file with two codes for each thing says that the codes of one file stand for those of another

Only the values count. A heading is used in one case: small whole numbers, such as 1 to 20, which could be stores, weeks or pieces, and single letters. They prove nothing by themselves.
"""
import re
from dataclasses import dataclass, field
from heapq import nsmallest

import numpy as np
import pandas as pd

from ..tools.cells import names_in, read_dates, read_numbers, tidy
from ..tools.folder import load, save
from ..tools.rows import one_line_each

MOST, SAME, FITS, FEW = .98, .8, .6, 3          # share that a rule must hold for, share of two lists that is the same, share that must fit after tidying up, and how many
TASTE = 500                                     # codes to look at, to see how they are written
MANY = 5000                                     # references. Comparing so many takes long, and they only lead back to their own row
EMPTY_WORDS = {"id", "nr", "no", "code", "number", "num", "key", "name", "the", "of", "ref"}


@dataclass
class Column:
    """A column that may hold codes or labels."""
    file: str
    name: str
    values: dict                                # as in the file: tidied up
    small: bool = False                         # small whole numbers or single letters, which prove nothing by themselves
    digits: bool = False                        # nothing but whole numbers, so it could also be an amount
    key: bool = False                           # it helps to tell the rows apart
    in_list: bool = False                       # the file has no dates, so it is a list of things
    once: bool = False                          # thousands of references, a new one on every row

    @property
    def codes(self):
        """The different codes in it."""
        if self.__dict__.get("of") is not self.values:          # they can be written in another way by now
            self.of, self.those = self.values, set(self.values.values())
        return self.those


@dataclass
class Group:
    """Columns that hold the same things, written in the same way."""
    columns: list
    keys: set = field(default_factory=set)

    files = property(lambda self: {c.file for c in self.columns})

    def spelled(self):
        """How each code is written in the files."""
        return {t: v for c in self.columns for v, t in c.values.items()}


def work(run):
    files = {name: load(run.folder / "text", name)[0] for name in run.files()}
    linker = Linker(files, run)
    for step in (linker.two_in_one, linker.written_differently, linker.translated, linker.small_numbers_apart):
        step()
    for name in linker.changed:
        save(run.folder / "text", name, linker.files[name].astype("category"))
    rows, taken = [], set()
    for g in linker.groups:
        names = sorted((c.name for c in g.columns), key=lambda n: (-sum(o.name == n for o in g.columns), len(n)))
        family = names[0] if names[0] not in taken else f"{names[0]} of {g.columns[0].file}"
        taken.add(family)
        rows += [(c.file, c.name, family) for c in g.columns if len(g.columns) > 1 or not c.digits]
    run.write("things", rows)
    run.write("rewritten", linker.said)


# What each column holds

def codes_in(names, name, file):
    """The column with these names as a `Column`, or None if it holds dates, amounts or nothing."""
    values = {v: t for v in names if (t := tidy(v))}
    different = set(values.values())
    if len(different) < 2:
        return None
    some = pd.Series(nsmallest(TASTE, different), dtype=object)
    if read_dates(pd.Series(nsmallest(TASTE, values), dtype=object), name=name) is not None:
        return None
    digits = [t for t in different if t.isdigit()]
    if len(digits) >= MOST * len(different):
        return Column(file, name, values, np.mean([len(t) >= 3 for t in digits]) < .9, True)
    if read_numbers(some).notna().mean() >= MOST:
        again = some.str.extract(r"^\d+[.,](\d+)$")[0]          # numbers with decimals, unless 100.1 is a way to write 1001
        return Column(file, name, values, digits=True) if again.notna().all() and again.str.len().nunique() == 1 else None
    return Column(file, name, values, small=max(map(len, different)) == 1)


def tells_apart(raw, when, others, c):
    """Do the rows need this column, or would they be different without it?"""
    others = [n for n in others if n != c.name]
    if len(raw) < 2 or raw.duplicated(when + others + [c.name]).any() or when + others and one_line_each(raw, when + others):       # a line or two that are there twice by mistake do not make an amount a code
        return False
    return not (c.digits and when) or len(raw[others + [c.name]].drop_duplicates()) <= len(raw) / 5        # codes come back on every date. With an amount among them, the rows do not


def words(heading):
    return {w.casefold().rstrip("s") for w in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", str(heading))} - EMPTY_WORDS


# Do two lists of codes fit?

def share(a, b):
    """The part of the shorter list that is in the longer one, and how many that are."""
    both = len(a & b)
    return both / max(min(len(a), len(b)), 1), both


def same(a, b):
    """True, False, or None if a person should say."""
    x, y = a.codes, b.codes
    fits, both = share(x, y)
    if not (a.small or b.small):
        amount = any(c.digits and not c.key for c in (a, b)) and both < .5 * (len(x) + len(y) - both)
        return fits >= SAME and both >= min(FEW, len(x), len(y)) and not amount
    if not (a.small and b.small) or both < SAME * (len(x) + len(y) - both):
        return False                            # 1 to 20 is a part of 1 to 52, but that says nothing
    if words(a.name) & words(b.name):
        return a.key or b.key
    return None if a.key and b.key and both >= FEW else False


def ways(keys):
    """Ways to tidy up a list of codes, the simplest first: what it is called, and a function. All of them keep the codes apart."""
    some = sorted(keys)
    out, signs = [("as it is", lambda v: v)], lambda v: tidy(re.sub(r"[^0-9a-z]", "", v))
    if any(signs(v) != v for v in some):
        out.append(("without spaces and signs", signs))
    for name, turn in ("in front", lambda v: v), ("behind", lambda v: v[::-1]):
        a, b = min(map(turn, some)), max(map(turn, some))
        n = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        gone = re.sub(r"\d+$", "", a[:n])       # digits belong to the code
        if gone and all(len(v) > len(gone) for v in some):
            out.append((f"without “{turn(gone)}” {name}", lambda v, k=len(gone), front=name == "in front": tidy(v[k:] if front else v[:-k])))
    number = lambda v: tidy(max(re.findall(r"\d+", v), key=len, default=v))
    if np.mean([bool(re.search(r"\d{3}", v)) for v in some]) >= MOST and any(number(v) != v for v in some):
        out.append(("only the number", number))
    return [(name, f, codes) for name, f in out if len(codes := {f(v) for v in some}) >= MOST * len(some)]


def known_part(v, keys, end=False):
    """The longest known code that a value starts with, or ends with, if a space or a sign comes next to it."""
    places = [m.start() for m in re.finditer(r"[^0-9a-z]", v)]
    return next((tidy(part) for i in (places if end else places[::-1]) for part in [v[i + 1:] if end else v[:i]] if tidy(part) in keys), None)


def added(keys, known):
    """Ways to take off the few letters that somebody put in front of all known codes, or behind them, such as "SKU-"."""
    short = min(keys, key=len)
    for end in False, True:
        for k in sorted((k for k in known if k != short and (short.startswith(k) if end else short.endswith(k))), key=len, reverse=True):
            more = short[len(k):] if end else short[:-len(k)]
            if all((v.endswith if end else v.startswith)(more) and len(v) > len(more) for v in keys):
                yield f"without “{more}” {'behind' if end else 'in front'}", lambda v, n=len(more), end=end: v[:-n] if end else v[n:]
                break


def fit(a, b):
    """The simplest way to write two lists of codes that makes them fit, as (score, name and function for one, the same for the other). None if nothing does."""
    best, one, two = None, a[0][2], b[0][2]

    def judge(cost, x, y, how):
        nonlocal best
        fits, both = share(x, y)
        score = fits + .1 * both / max(len(x) + len(y) - both, 1) - .03 * cost
        apart = len(x) >= MOST * len(one) and len(y) >= MOST * len(two)                                 # otherwise different things would become the same
        if apart and both >= FEW and fits >= FITS and not all(v.isdigit() and len(v) < 3 for v in x & y) and (best is None or score > best[0]):
            best = score, *how
    for i, (n, f, x) in enumerate(a):
        for j, (m, g, y) in enumerate(b):
            if not (i and j) or n == m or n[-5:] == m[-5:] and max(map(len, x & y), default=0) > 2:     # “SKU-” in front of one, and “ART” in front of the other
                judge(i + j, x, y, ((n, f), (m, g)))
    plain = "as it is", lambda v: v
    for how in added(one, two):
        judge(1, {how[1](v) for v in one}, two, (how, plain))
    for how in added(two, one):
        judge(1, one, {how[1](v) for v in two}, (plain, how))
    for name, end in ("only the start", False), ("only the end", True):                                 # as in "1001 blue", also after something else is taken off: "SKU-1001 blue"
        for mine, other, first in (a, two, True), (b, one, False):
            for i, (n, f, _) in enumerate(mine) if np.mean([bool(re.search(r"\w[^0-9a-z]+\w", v)) for v in sorted(mine[0][2])[:TASTE]]) >= .9 else []:
                part = lambda v, f=f, keys=other, end=end: known_part(f(v), keys, end) or f(v)
                how, cut = (name if i == 0 else f"{n}, and {name}", part), {part(v) for v in mine[0][2]}
                judge(3 + i, *((cut, other) if first else (other, cut)), (how, plain) if first else (plain, how))
    return best


def in_parts(keys, groups):
    """Do codes such as S01-1001 hold two things, of which at least one is known? Gives the group of the start and of the end, and a function that takes a code apart."""
    found = []
    for end in False, True:
        fits = []
        for g in groups:
            parts = [known_part(v, g.keys, end) for v in keys]
            some = {p for p in parts if p}
            if np.mean([p is not None for p in parts]) >= .9 and len(some) >= min(FEW, len(g.keys)) and 1 < len(some) < .9 * len(keys):
                fits.append((len(some), g))
        found.append(max(fits, key=lambda x: x[0])[1] if fits else None)
    start, end = found
    if start is end:                            # both are None, or it is the same thing twice
        return None

    def apart(v):
        a, b = known_part(v, start.keys) if start else None, known_part(v, end.keys, True) if end else None
        a = a if start else re.sub(r"[^0-9a-z]+$", "", v[:-len(b)]) if b else None
        b = b if end else re.sub(r"^[^0-9a-z]+", "", v[len(a):]) if a else None
        return a or None, b or None
    rest = {apart(v)[start is not None] for v in keys} if start is None or end is None else {1, 2}
    return (start, end, apart) if 1 < len(rest) < .9 * len(keys) else None


class Linker:
    """The files as they are now, and the groups of columns that belong together. Each step puts more columns together."""

    def __init__(self, files, run):
        self.files, self.said, self.changed, found, self.dates = files, [], set(), {}, {}

        def look(column):
            file, n = column
            names = names_in(files[file][n])
            return codes_in(names, n, file), len(names) > 1 and read_dates(pd.Series(nsmallest(TASTE, names), dtype=object), name=n) is not None
        columns = [(file, n) for file, raw in files.items() for n in raw]
        looks = dict(zip(columns, run.share("columns", columns, look)))
        for file, raw in files.items():
            found[file] = [c for n in raw if (c := looks[file, n][0]) is not None]
            self.dates[file] = [n for n in raw if looks[file, n][1]]
            labels = [c.name for c in found[file] if not (c.digits if self.dates[file] else c.small) and len(c.values) < len(raw) / 2]
            for c in found[file]:
                c.once = bool(self.dates[file]) and len(c.values) > max(MANY, .9 * len(raw))
                c.key, c.in_list = not c.small and tells_apart(raw, self.dates[file][:1], labels, c), not self.dates[file]
        self.groups = self.grouped([c for cs in found.values() for c in cs if not c.small], run)
        small = []                              # what tells the rows apart is known by now, so an amount does not get a turn
        for file, raw in files.items():
            known = {c.name for g in self.groups for c in g.columns if c.file == file and (len(g.columns) > 1 or not c.digits)}
            for c in [c for c in found[file] if c.small]:
                c.key = bool(tells_apart(raw, self.dates[file][:1], [n for n in known if raw[n].nunique() < len(raw) / 2 or not self.dates[file]], c))
                small += [c] if c.key or not self.dates[file] or not c.digits or words(c.name) else []
        self.groups += self.grouped(small, run)

    @staticmethod
    def grouped(columns, run):
        """Columns with the same codes, put together. If the codes do not prove it, a person is asked."""
        groups = [Group([c], set(c.values.values())) for c in columns]
        for i, a in enumerate(columns):
            for b in columns[:i]:
                g, h = (next(g for g in groups if any(c is x for c in g.columns)) for x in (a, b))
                if g is h or a.file == b.file or (answer := same(a, b)) is False:
                    continue
                if answer is None:
                    what = "small numbers" if a.digits else "letters"
                    question = f"Is “{a.name}” in {a.file} the same as “{b.name}” in {b.file}? Both hold the same {len(a.values)} {what}, which proves nothing. They are kept apart until you say so."
                    if run.answer(question) not in ("yes", "y"):
                        run.ask("Linker", f"{a.file}.{a.name}", question)
                        continue
                groups.remove(g)
                h.columns += g.columns
                h.keys |= g.keys
        return groups

    def write(self, c, spell, says):
        """Puts other codes in a column. `spell` turns the tidy code into the new one."""
        old = min(c.values)
        self.files[c.file] = self.files[c.file].assign(**{c.name: self.files[c.file][c.name].astype(object).map({v: spell(t) for v, t in c.values.items()})})
        self.said.append((c.file, c.name, f"“{old}” is “{spell(c.values[old])}”, {says}"))
        c.values = {spell(t): tidy(spell(t)) for t in c.values.values()}
        self.changed.add(c.file)

    def codes(self):
        """The groups that are not amounts, not small numbers, and not thousands of references that never come back."""
        return [g for g in self.groups if not any(c.small for c in g.columns) and not all(c.once for c in g.columns) and any(c.key or not c.digits for c in g.columns)]

    def two_in_one(self):
        for g in [g for g in self.groups if not g.columns[0].digits and not all(c.once for c in g.columns)]:
            others = [h for h in self.codes() if h is not g]
            if any(share(g.keys, h.keys)[0] >= FITS for h in others if len(h.keys) >= FEW) or (parts := in_parts(g.keys, [h for h in others if len(h.keys) < len(g.keys)])) is None:
                continue
            *ends, apart = parts
            if len(known := [end for end in ends if end]) == 1 and known[0].files & g.files:
                continue                        # an item such as B1_23, next to a column that says that its brand is B1. Nothing new would come out
            for c in g.columns:
                raw, cut = self.files[c.file], {v: apart(t) for v, t in c.values.items()}
                for k, end in enumerate(ends):
                    write_as, name = end.spelled() if end else {}, f"{c.name} ({k + 1})"
                    values = {v: write_as.get(p[k], p[k]) for v, p in cut.items()}
                    raw = raw.assign(**{name: raw[c.name].astype(object).map(values)})
                    example, new = next(iter(values.items())), Column(c.file, name, {v: tidy(v) for v in set(values.values()) if v is not None}, in_list=c.in_list)
                    self.said.append((c.file, name, f"“{example[1]}” in “{example[0]}” is " + (f"{end.columns[0].name} in {end.columns[0].file}" if end else "something that no other file has")))
                    end.columns.append(new) if end else self.groups.append(Group([new], set(new.values.values())))
                self.files[c.file] = raw.drop(columns=c.name)
                self.changed.add(c.file)
            self.groups.remove(g)

    def written_differently(self):
        """Time and again, the two groups that fit best become one, until nothing fits any more."""
        known, fits = {}, {}

        def best(*both):
            at = tuple((id(g), len(g.keys)) for g in both)
            for name, g in zip(at, both):
                known[name] = known.get(name) or ways(g.keys)
            if at not in fits:
                fits[at] = fit(known[at[0]], known[at[1]])
            return fits[at]
        while True:
            some = sorted(self.codes(), key=lambda g: (-len(g.columns), np.mean([len(k) for k in g.keys])))       # the plainest way to write a code comes first
            tried = [(how, g, h) for i, g in enumerate(some) for h in some[i + 1:] if not h.files <= g.files and (how := best(g, h)) is not None]
            if not tried:
                return
            (_, (_, one), (name, two)), g, h = max(tried, key=lambda x: x[0][0])
            write_as, other = {one(t): v for t, v in g.spelled().items()}, g.columns[0]
            if any(two(t) not in g.keys or two(t) != t for t in h.keys if two(t) in write_as):
                for c in h.columns:
                    self.write(c, lambda t: write_as.get(two(t), two(t)), f"as in {other.file}" + (f". The codes were read {name}" if name != "as it is" else ""))
            g.columns += h.columns
            g.keys |= {tidy(v) for c in h.columns for v in c.values}
            self.groups.remove(h)

    def translated(self):
        """A list with two codes for each thing says that the codes of one group stand for those of another."""
        for file, raw in list(self.files.items()):
            at = {c.name: g for g in self.groups for c in g.columns if c.file == file and c.in_list and not c.small}
            both = [n for n in at if raw[n].nunique() >= max(MOST * len(raw), 5)]
            for a, b in ((a, b) for a in both for b in both):
                g, h = at[a], at[b]
                if g is h or g not in self.groups or h not in self.groups or len(h.columns) < 2 or len(g.columns) < max(2, len(h.columns)) or h.files & g.files != {file}:
                    continue
                stands_for = {tidy(y): str(x) for x, y in zip(raw[a], raw[b])}
                for c in [c for c in h.columns if c.file != file]:
                    self.write(c, lambda t: stands_for.get(t, t), f"says {file}")
                    g.columns.append(c)
                self.groups.remove(h)

    def small_numbers_apart(self):
        """The small whole numbers that belong together get a word in front, so that nobody takes them for something else that also runs from 1 to 20."""
        small = [g for g in self.groups if all(c.small for c in g.columns)]
        for g in small:
            rivals = [h for h in small if h is not g and share(g.keys, h.keys)[0] >= SAME]
            matters = any(c.key and (not c.in_list or self.files[c.file][c.name].duplicated().any()) for c in g.columns)
            if rivals and (len(g.columns) > 1 or matters):
                word = g.columns[0].name if len(g.columns) == 1 else min((w for c in g.columns for w in words(c.name)), key=len, default="code")
                for c in g.columns:
                    self.write(c, lambda t: f"{word} {t}", "because other columns hold the same " + ("small numbers" if c.digits else "letters"))
